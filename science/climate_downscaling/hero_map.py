"""主图出图：高分辨率地形 + 柯本气候分区 → Natural Earth 投影的成图。

输入：
- 气候：一次 ExoPlaSim 输出（T21 的逐月气温、降水）。搬到 0.1° 网格有两种做法（--method）：
  "bilinear" 先把逐月气温、降水双线性插值到细网格，气温按高程差做递减率订正，再分柯本 30 类；
  "nearest" 每个细格直接取所在粗格的气候，分类后把台阶边界抹圆。
  补出来的细节是推算的，不是模式算的，气候区的实际分辨率还是粗格的约 600 公里。
- 地形：0.1° 的高程（route_fine_terrain.py 的输出），或者 --modern 用现今地形。

在今天的地球上和 Beck et al. (2018) 的真实分区图比过（现代地球对照，2026-12-06，
validate_modern_downscale.py，1° 格）：首字母相同，bilinear 67.7%，nearest（抹圆后）67.0% 到 67.1%，
不补细节 65.1%；前两位相同 43.3% 对 42.2% 到 42.3%；30 类全同三种做法差不多（33.8% 对 33.9%、32.1%）。
所以默认用 bilinear。比不补细节只多 2 到 3 个百分点，而且只在一项上明显。
2026-12-05 那次"先插值再分类重合度从 67% 掉到 40%"的结论作废（那次插值的经度错了 177 度）。

用法（仓库根目录；pyproj 用 uv run --with 临时带上，不写进依赖）：
    uv run --with pyproj python -m science.climate_downscaling.hero_map --nc <模拟输出.nc> \
        --terrain E:/Temp/edt/bc/hero/aurica_250Ma_terrain_0p1.npy --label "Aurica 250 Ma"
    uv run --with pyproj python -m science.climate_downscaling.hero_map --nc <现代对照.nc> --modern
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

from science.climate_downscaling.downscale import (
    bilinear_weights,
    coarse_cell_index,
    coarse_land_mean_elevation,
    downscale,
    fill_from_land,
    interp_coarse,
    smooth_class_map,
)
from science.climate_downscaling.koppen import NAME_OF, PALETTE, classify
from science.climate_reconciliation.run_notes import read_months, true_longitudes
from science.pipelines.route_fine_terrain import NLAT, NLON, STEP, etopo_0p1

EARTH_RADIUS_M = 6371000.0
OCEAN_DEEP = np.array([6, 26, 62], dtype=float)
OCEAN_SHALLOW = np.array([38, 96, 150], dtype=float)
NO_DATA = np.array([150, 150, 150], dtype=float)
OUT_OF_MAP = np.array([236, 232, 222], dtype=float)
LAT_F = 90.0 - (np.arange(NLAT) + 0.5) * STEP
LON_F = np.arange(NLON) * STEP - 180.0 + STEP / 2.0


def load_run(nc_path: Path):
    """一次 ExoPlaSim 输出 → (逐月气温 °C, 逐月降水 毫米/月, 纬度, 经度, 模式陆地掩膜)。

    月份排成日历顺序（下标 0 是 1 月），柯本分类按季节判别，这一步不能错；
    经度用各列真实的经度，不用文件里的 lon 坐标（见 run_notes.true_longitudes）。
    """
    import netCDF4

    ds = netCDF4.Dataset(nc_path)
    tas = read_months(ds, "tas") - 273.15
    pr = read_months(ds, "pr") * 1000.0 * 86400.0 * 30.0  # 米/秒 → 毫米/月（30 天）
    lsm = read_months(ds, "lsm")
    lat = np.asarray(ds.variables["lat"][:], dtype=float)
    ds.close()
    if lsm.ndim == 3:
        lsm = lsm[0]
    return tas, pr, lat, true_longitudes(lsm.shape[1]), lsm > 0.5


def interp_blocks(tas: np.ndarray, pr: np.ndarray, lat21: np.ndarray, lon21: np.ndarray,
                 z: np.ndarray, lapse: float, block: int = 300) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """把粗格的逐月气温、降水双线性插值到 0.1° 网格，气温按高程差做递减率订正。

    算法和 downscale.downscale_bilinear 相同，只是按纬度分块算：0.1° 全球网格一次算要占好几 GB。
    返回 (气温, 降水, 可用的细格)。细格是陆地、所在的粗格里有陆地（算得出平均高程）才可用。
    """
    nlat, nlon = len(lat21), len(lon21)
    row, col = coarse_cell_index(lat21, lon21, LAT_F, LON_F)
    mean, _count = coarse_land_mean_elevation(z, LAT_F, row, col, nlat, nlon)
    tas32 = tas.astype(np.float32)
    pr32 = pr.astype(np.float32)
    out_t = np.empty((12, NLAT, NLON), dtype=np.float32)
    out_p = np.empty((12, NLAT, NLON), dtype=np.float32)
    usable = np.empty((NLAT, NLON), dtype=bool)
    for start in range(0, NLAT, block):
        stop = min(NLAT, start + block)
        weights = bilinear_weights(lat21, lon21, LAT_F[start:stop], LON_F)
        t = interp_coarse(tas32, weights)
        p = interp_coarse(pr32, weights)
        mean_flat = mean.reshape(-1)[row[start:stop] * nlon + col[start:stop]]
        use = (z[start:stop] > 0) & np.isfinite(mean_flat)
        dz_km = (z[start:stop] - mean_flat) / 1000.0
        out_t[:, start:stop] = t - lapse * np.where(use, dz_km, 0.0)[None]
        out_p[:, start:stop] = p
        usable[start:stop] = use
    return out_t, out_p, usable


def koppen_0p1(tas: np.ndarray, pr: np.ndarray, lat21: np.ndarray, lon21: np.ndarray,
               land21: np.ndarray, z: np.ndarray, lapse: float, smooth: int = 21,
               aridity: str = "summer_high", method: str = "bilinear") -> np.ndarray:
    """T21 的逐月气候 → 0.1° 网格的柯本类别。返回类别编号，0 表示没有数据。

    method 是"bilinear"（默认）：逐月气温、降水双线性插值到细网格，气温按高程差做递减率订正，
    然后分类，边界是曲线。"nearest"：每个细格直接取所在粗格的气候，再分类，最后把台阶边界
    抹圆（smooth 是滤波窗口边长，单位 0.1° 格；0 或 1 表示不抹）。
    两种做法哪个好，以今天地球上的实测为准（见文件开头）；以前凭一次作废的实测选了 nearest。
    这些都不增加信息，气候区的实际分辨率还是粗格的约 600 公里。
    """
    # 让粗格的海洋格带上最近陆地格的气候（只改副本）：地形是陆、模式却算成海的窄边
    # 才有值可用，海岸线旁边不会出现一圈灰边。
    tas_filled = fill_from_land(tas, land21)
    pr_filled = fill_from_land(pr, land21)
    if method == "bilinear":
        t, p, usable = interp_blocks(tas_filled, pr_filled, lat21, lon21, z, lapse)
    else:
        row, col = coarse_cell_index(lat21, lon21, LAT_F, LON_F)
        mean, _count = coarse_land_mean_elevation(z, LAT_F, row, col, len(lat21), len(lon21))
        t, p, usable = downscale(tas_filled, pr_filled, row, col, np.ones_like(land21), z, mean,
                                 len(lat21), len(lon21), lapse, 0.0)
    codes, _names = classify(t, p, LAT_F, aridity)
    if method == "nearest":
        codes = smooth_class_map(codes, smooth)
    codes[~((z > 0) & usable)] = 0
    return codes


def lightness(z: np.ndarray, exaggeration: float = 12.0) -> np.ndarray:
    """山体阴影：地面法线和西北方向 45° 太阳的夹角余弦。平地约 0.71，朝向太阳的山坡更亮。
    为了看得见起伏，算坡度时把高程放大 exaggeration 倍，只影响明暗。"""
    lat = np.deg2rad(LAT_F)
    dx = EARTH_RADIUS_M * np.cos(lat)[:, None] * np.deg2rad(STEP)
    dy = EARTH_RADIUS_M * np.deg2rad(STEP)
    zz = np.maximum(z, 0.0) * exaggeration
    ddx = (np.roll(zz, -1, axis=1) - np.roll(zz, 1, axis=1)) / (2.0 * dx)
    ddy = (zz[:-2] - zz[2:]) / (2.0 * dy)  # 行 0 在北，向北为正
    ddx = ddx[1:-1]
    normal = np.stack([-ddx, -ddy, np.ones_like(ddx)], axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    sun = np.array([-0.5, 0.5, np.sqrt(0.5)])  # 西北方向、高度角 45°
    out = np.full(z.shape, np.dot(sun, sun))
    out[1:-1] = np.clip(normal @ sun, 0.0, 1.0)
    return out


def colorize(z: np.ndarray, codes: np.ndarray, shade: float) -> np.ndarray:
    """高程和类别 → 0.1° 网格上的 RGB（纬度数, 经度数, 3）。"""
    land = z > 0
    depth = np.clip(-z / 6000.0, 0.0, 1.0)[..., None]
    rgb = OCEAN_SHALLOW * (1.0 - depth) + OCEAN_DEEP * depth
    light = lightness(z)
    factor = 1.0 + 2.0 * shade * (light - np.sqrt(0.5)) / (1.0 - np.sqrt(0.5))
    land_rgb = PALETTE[codes][..., :3].astype(float)
    shaded = np.clip(land_rgb * factor[..., None], 0, 255)
    rgb = np.where(land[..., None], shaded, rgb)
    rgb = np.where((land & (codes == 0))[..., None], NO_DATA, rgb)
    return rgb


def natural_earth_edge(proj) -> tuple[np.ndarray, np.ndarray]:
    """Natural Earth 外轮廓：每个纬度上轮廓的半宽（x 方向），和这个纬度的 y。"""
    phi = np.linspace(-90.0, 90.0, 3601)
    edge_x = np.array([float(proj(180.0, float(p))[0]) for p in phi])
    edge_y = np.array([float(proj(0.0, float(p))[1]) for p in phi])
    return edge_x, edge_y


def to_natural_earth(rgb: np.ndarray, width: int) -> np.ndarray:
    """等距圆柱的 RGB → Natural Earth 投影的画布（地图外是底色）。"""
    import pyproj

    # PROJ 的这个投影用米做单位（按地球半径缩放），范围直接从正变换读：
    # 赤道上经度 180° 的 x，和极点的 y。
    proj = pyproj.Proj(proj="natearth")
    x_max = float(proj(180.0, 0.0)[0])
    y_max = float(proj(0.0, 90.0)[1])
    height = int(round(width * y_max / x_max))
    xx, yy = np.meshgrid(np.linspace(-x_max, x_max, width), np.linspace(y_max, -y_max, height))
    lon, lat = proj(xx, yy, inverse=True)
    # 反算在轮廓外不报错，而是把点折到极点那一行上（2026-12-13 发现）。以前靠"是不是 NaN"判断在不在地图里，
    # 永远为真，画布四角被涂上了极点那一行的颜色。现在按轮廓判断：纵坐标是 yy 的地方，轮廓的半宽有多大。
    edge_x, edge_y = natural_earth_edge(proj)
    half_pixel = (xx[0, 1] - xx[0, 0]) / 2.0
    inside = np.isfinite(lat) & np.isfinite(lon) & (np.abs(xx) <= np.interp(yy, edge_y, edge_x) + half_pixel)
    row = np.clip(((90.0 - np.nan_to_num(lat)) / STEP).astype(int), 0, NLAT - 1)
    col = ((np.nan_to_num(lon) + 180.0) / STEP).astype(int) % NLON
    canvas = rgb[row, col]
    canvas[~inside] = OUT_OF_MAP
    return canvas


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--nc", required=True)
    parser.add_argument("--terrain", default="", help="route_fine_terrain.py 输出的 .npy")
    parser.add_argument("--modern", action="store_true", help="用现今地形（验证出图流程用）")
    parser.add_argument("--label", default="", help="写在图左上角的说明")
    parser.add_argument("--name", default="hero_map", help="输出文件名（只用英文字母和数字）")
    parser.add_argument("--out", default="E:/Temp/edt/bc/hero")
    parser.add_argument("--width", type=int, default=4000)
    parser.add_argument("--lapse", type=float, default=6.5)
    parser.add_argument("--shade", type=float, default=0.3)
    parser.add_argument("--smooth", type=int, default=21,
                        help="--method nearest 时把台阶边界抹圆的窗口边长（0.1° 格）；0 表示不抹")
    parser.add_argument("--aridity", default="summer_high", choices=("winter_high", "summer_high", "thornthwaite"),
                        help="柯本干旱界线的写法（见 koppen.py）；默认是 Peel et al. 2007 原文的写法")
    parser.add_argument("--method", default="bilinear", choices=("bilinear", "nearest"),
                        help="粗气候怎么搬到细网格：双线性插值（默认），还是最近邻再抹圆边界")
    args = parser.parse_args(argv)
    if args.modern == bool(args.terrain):
        parser.error("--terrain 和 --modern 二选一")

    z = etopo_0p1() if args.modern else np.load(args.terrain).astype(np.float32)
    tas, pr, lat21, lon21, land21 = load_run(Path(args.nc))
    codes = koppen_0p1(tas, pr, lat21, lon21, land21, z, args.lapse, smooth=args.smooth, aridity=args.aridity,
                        method=args.method)
    land = (z > 0) & (codes > 0)
    weights = np.cos(np.deg2rad(LAT_F))[:, None] * np.ones((1, NLON))
    totals = np.bincount(codes.ravel(), weights=(weights * land).ravel(), minlength=31)
    order = [int(c) for c in np.argsort(-totals) if c > 0 and totals[c] > 0]
    print("陆地上的气候型（按面积）：", "、".join(f"{NAME_OF[c]} {totals[c] / totals[1:].sum():.1%}" for c in order))
    print(f"共 {len(order)} 种；灰色（有陆地没有气候数据）占 {(weights * ((z > 0) & (codes == 0))).sum() / (weights * (z > 0)).sum():.1%}")

    canvas = to_natural_earth(colorize(z, codes, args.shade), args.width)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = args.name
    from PIL import Image, ImageDraw, ImageFont

    image = Image.fromarray(canvas.astype(np.uint8), "RGB")
    if args.label:
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 48)
        except OSError:
            font = ImageFont.load_default()
        # 标题写在左上角的海面上，那里是深色的：字用浅色、带一圈深色描边才看得清
        # （2026-12-06 以前是深色的字压在深色的海上，几乎看不见，用户看候选图时发现的）。
        ImageDraw.Draw(image).text((60, 36), args.label, fill=(245, 245, 245), font=font,
                                   stroke_width=3, stroke_fill=(8, 18, 40))
    image.save(out_dir / f"{stem}.png", optimize=True)
    np.save(out_dir / f"{stem}_koppen_0p1.npy", codes.astype(np.uint8))
    print(f"已存 {out_dir / (stem + '.png')}（{image.size[0]}×{image.size[1]}）和同名 _koppen_0p1.npy")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
