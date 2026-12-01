"""生成 Natural Earth 投影的标准答案，给前端的单元测试用。

标准答案由 PROJ 算出（随 rasterio 安装），和前端自己的实现不共享任何代码。
在仓库根目录运行：

    uv run python apps/web/scripts/natural_earth_fixture.py

用的是球面公式（+R=1），和网页里的公式一致。PROJ 对 WGS84 默认用椭球公式，
两者在 4096 像素宽的贴图上最多差不到 1 个像素，对显示没有影响。

PROJ 的逆变换对轮廓之外的点不报错，只是把经度绕回正负 180 度以内。
所以"在不在轮廓里"要另外判断：把逆变换的结果正变换回去，看能不能回到原点。
"""

import datetime
import json
import math
from pathlib import Path

import rasterio
from rasterio.warp import transform

OUT = Path(__file__).resolve().parents[1] / "src" / "logic" / "__fixtures__" / "naturalEarth.proj.json"
SRC = "+proj=latlong +R=1"
DST = "+proj=natearth +R=1"

# 正变换的取样点：两极、赤道、本初子午线、日期变更线，再加一批一般位置。
LONS = [-180, -179.5, -150, -120, -90, -60, -45, -30, -10, -1, 0, 1, 10, 30, 45, 60, 90, 120, 150, 179.5, 180]
LATS = [-90, -89.9, -85, -66.5, -60, -45, -30, -23.5, -10, -1, 0, 1, 10, 23.5, 30, 45, 60, 66.5, 85, 89.9, 90]

# 逆变换的取样点：轮廓里外都有。Natural Earth 的范围是 x ±2.7354、y ±1.4224。
INV_X = [round(-2.875 + 0.25 * i, 4) for i in range(24)]  # -2.875 … 2.875
INV_Y = [round(-1.575 + 0.15 * i, 4) for i in range(21)]  # -1.575 … 1.575


def main() -> None:
    points = [(lon, lat) for lon in LONS for lat in LATS]
    xs, ys = transform(SRC, DST, [p[0] for p in points], [p[1] for p in points])
    forward = [[lon, lat, x, y] for (lon, lat), x, y in zip(points, xs, ys)]
    x_max = max(xs)
    y_max = max(ys)

    inv_points = [(x, y) for x in INV_X for y in INV_Y]
    lons, lats = transform(DST, SRC, [p[0] for p in inv_points], [p[1] for p in inv_points])
    inverse = []
    for (x, y), lon, lat in zip(inv_points, lons, lats):
        # 轮廓外的点 PROJ 会给出无效纬度（甚至触发报错），这些点直接记为轮廓外。
        # 贴回原点的核对只在纬度有效时做。
        inside = False
        if -90.0 <= lat <= 90.0:
            try:
                back_x, back_y = transform(SRC, DST, [lon], [lat])
                inside = abs(back_x[0] - x) < 1e-6 and abs(back_y[0] - y) < 1e-6
            except Exception:
                inside = False
        if not (math.isfinite(lon) and math.isfinite(lat)):
            lon, lat = 0.0, 0.0
        inverse.append([x, y, lon, lat, inside])

    data = {
        "source": f"PROJ {rasterio.__proj_version__}（随 rasterio {rasterio.__version__} 安装），{DST}，球面公式",
        "generated": datetime.date.today().isoformat(),
        "generator": "apps/web/scripts/natural_earth_fixture.py",
        "x_max": x_max,
        "y_max": y_max,
        "forward": forward,
        "inverse": inverse,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    inside_count = sum(1 for row in inverse if row[4])
    print(f"写入 {OUT.relative_to(Path.cwd())}：正变换 {len(forward)} 点，逆变换 {len(inverse)} 点（轮廓内 {inside_count} 点）")
    print(f"x 范围 ±{x_max:.13f}，y 范围 ±{y_max:.13f}")


if __name__ == "__main__":
    main()
