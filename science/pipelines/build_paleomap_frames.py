"""生成 paleomap_v1 情景：0 到 250 Ma 每 1 Ma 一帧的大陆位置和地形。

数据来源（许可见 docs/data-audit-report.md 3.4，CC BY 4.0，署名+标注修改）：
- 板块路线：GPlates 2.5 GeoData 包内的 Scotese PALEOMAP_PlateModel.rot
- 现代地形：ETOPO 2022 60 秒网格重采样到 1°
- 多边形：PALEOMAP_TerranePolygons.gpmlz（板块归属查表）

方法（docs/science/evolution-trajectory-plan.md 第 4 步第 1 节）：
刚性搬运——每个网格格按所属板块的逆旋转求出它当时的位置，取现代高程。
假设与局限（随 meta 输出）：234 个板块的未来只有 -250 一个记录点，中间按
有限旋转球面插值（匀角速度）；两极无多边形覆盖（就近回填）；海底随板块刚性
搬运（无洋中脊扩张、无沉积）；无侵蚀；海平面不变。

用法（仓库根目录）：
    uv run python -m science.pipelines.build_paleomap_frames            # 全部 251 帧
    uv run python -m science.pipelines.build_paleomap_frames --times 0,50,100   # 冒烟
"""

from __future__ import annotations

import argparse
import collections
import json
import time
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image
from rasterio.enums import Resampling

from science.colormap import terrain_rgb
from science.trajectory.frames import frame_elevation, land_fraction, plate_centroids
from science.trajectory.plates import (
    PlateLookupGrid,
    PlatePolygons,
    load_rotation_model,
    load_terrane_polygons,
)
from science.trajectory.rotations import lonlat_to_vector, quat_conjugate, quat_rotate, vector_to_lonlat

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "datasets/web"
SCENARIO_ID = "paleomap_v1"
WIDTH, HEIGHT = 360, 180  # 1° 网格
SPEED_WARN_CM_YR = 10.0  # 载大陆板块持续速度报警线（调研记录第 1 节）
SPEED_MAX_CM_YR = 20.0  # 任何时刻不得超过

ASSUMPTIONS = [
    "大陆和海底随板块刚性搬运：形状不变，无变形、无侵蚀、无沉积。",
    "PALEOMAP 模型里 234 个板块在未来只有 -250 Ma 一个记录点，中间的位置按匀角速度插值补出（另约 22 个主要板块有 -20 到 -150 Ma 的记录点）。",
    "两极附近没有板块多边形覆盖，按最近的已覆盖格回填归属。",
    "海底深度按现代深度搬运，不考虑洋中脊扩张和深海平原沉降。",
    "海平面按现代海平面处理，不考虑冰川和构造升降。",
    "板块相互靠拢时地壳会发生水平缩短：碰撞带合并成一片高地，地图上的陆地面积因此略有减少（现实中的大陆碰撞也是这样，如喜马拉雅）。",
    "板块相互分离时裂口按新海底处理，取邻近地形填充。",
    "这是按已发表路线推演的画面，不是模拟，更不是预测。",
]
WARNINGS = [
    "这条路线是 Scotese 的 PALEOMAP 模型，是一种可能的未来，与 Aurica、Amasia 都不同。",
    "来源：Scotese, C.R., 2016, PALEOMAP PaleoAtlas for GPlates；数据包 GPlates 2.5 GeoData（CC BY 4.0）。本图有修改。",
]


def log(message: str) -> None:
    print(message, flush=True)


def modern_grid_1deg() -> np.ndarray:
    """ETOPO 60 秒网格重采样到 1°（面积平均），行 0 在最北。"""
    tif = next((REPO / "datasets/raw/etopo_2022_60s_surface").glob("*.tif"))
    with rasterio_open(tif) as ds:
        data = ds.read(1, out_shape=(HEIGHT, WIDTH), resampling=Resampling.average, masked=True)
    grid = np.ma.filled(data.astype("float64"), 0.0)
    return grid


def rasterio_open(tif: Path):
    import rasterio

    return rasterio.open(tif)


def write_meta(time_ma: int, land_frac: float) -> None:
    out = WEB / f"scenarios/{SCENARIO_ID}/{time_ma}"
    out.mkdir(parents=True, exist_ok=True)
    meta = {
        "scenario_id": SCENARIO_ID,
        "time_ma": time_ma,
        "status": "scenario_based",
        "resolution": "1° × 1°",
        "layers": {
            "terrain": {
                "asset": "terrain.png",
                "label_zh": "地形",
                "units": "metre",
                "status": "scenario_based",
                "legend": [
                    {"value": -8000, "color": [8, 29, 88]},
                    {"value": -3000, "color": [34, 94, 168]},
                    {"value": 0, "color": [199, 233, 180]},
                    {"value": 2000, "color": [119, 172, 110]},
                    {"value": 4000, "color": [90, 121, 89]},
                    {"value": 8848, "color": [245, 245, 245]},
                ],
                "global_mean": None,
            }
        },
        "assumptions": ASSUMPTIONS,
        "warnings": WARNINGS,
        "provenance": {
            "source": "Scotese PALEOMAP Global Plate Model（GPlates 2.5 GeoData 包，CC BY 4.0）",
            "citation": "Scotese, C.R., 2016. PALEOMAP PaleoAtlas for GPlates. PALEOMAP Project.",
            "license": "CC BY 4.0（GPlates 2.5 GeoData，EarthByte/Zenodo）。本图由上述数据加工，有修改。",
            "members": [f"scenarios/{SCENARIO_ID}/{time_ma}/terrain.png"],
        },
        "land_fraction": round(land_frac, 4),
    }
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def write_timeline_and_snapshots(times: list[int]) -> None:
    sc_dir = WEB / f"scenarios/{SCENARIO_ID}"
    timeline = {
        "scenario_id": SCENARIO_ID,
        "scenario_version": "1",
        "time_unit": "Ma_after_present",
        "max_time_ma": 250,
        "points": [{"time_ma": t, "status": "observed_baseline" if t == 0 else "scenario_based", "layers": ["terrain"]} for t in times],
    }
    (WEB / f"timeline/{SCENARIO_ID}.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for t in times:
        snap = {
            "snapshot_id": f"{SCENARIO_ID}@{t}",
            "scenario_id": SCENARIO_ID,
            "scenario_version": "1",
            "time_ma": t,
            "layer_status": {
                "terrain": "observed_baseline" if t == 0 else "scenario_based",
                "tsurf": "data_unavailable",
                "prec": "data_unavailable",
                "snowice": "data_unavailable",
                "plate_boundaries": "data_unavailable",
            },
            "assets": {"terrain": f"/scenarios/{SCENARIO_ID}/{t}/terrain.png"},
            "provenance_refs": [
                "https://doi.org/10.5281/zenodo.14194897",
                "http://www.earthbyte.org/paleomap-paleoatlas-for-gplates/",
            ],
        }
        (WEB / f"snapshots/{SCENARIO_ID}/{t}.json").parent.mkdir(parents=True, exist_ok=True)
        (WEB / f"snapshots/{SCENARIO_ID}/{t}.json").write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def speed_report(model, lookup, centroids: dict[int, tuple[float, float]]) -> list[dict]:
    """相邻两帧的角速度 → 各板块质心线速度，超线记录（遍历全部板块，不只载大陆的）。"""
    rows = []
    plates = sorted(centroids)
    for t in range(-250, 250):
        q1 = model.absolute(plates[0], float(t))
        worst = (None, 0.0)
        for plate in plates:
            # 相邻一百万年之间的角速度（弧度/百万年）
            from science.trajectory.rotations import angular_velocity_rad_per_myr

            omega = angular_velocity_rad_per_myr(model.absolute(plate, float(t + 1)), model.absolute(plate, float(t)), 1.0)
            lat, lon = centroids[plate]
            from science.trajectory.rotations import velocity_cm_per_yr

            speed = velocity_cm_per_yr(omega, lat, lon)
            if speed > worst[1]:
                worst = (plate, speed)
        if worst[1] > SPEED_MAX_CM_YR:
            rows.append({"time_ma": t, "plate": worst[0], "speed_cm_yr": round(worst[1], 2)})
    return rows


def _fill_land_aware(grid, modern, width, height):
    """未覆盖格回填：陆地格只接受"现代也是陆地"的邻居板块；海洋格接受任意已覆盖邻居。

    逐圈扩散 + 多数投票。极少数孤立格（周围全是海）最后放开限制兜底。
    """
    for _pass in range(max(height, width)):
        pending = [(r, c) for r in range(height) for c in range(width) if grid[r][c] is None]
        if not pending:
            break
        updates: dict[tuple[int, int], int] = {}
        fallback: dict[tuple[int, int], int] = {}
        for r, c in pending:
            land_here = modern[r, c] > 0
            votes = []
            any_votes = []
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue
                    rr, cc = r + dr, (c + dc) % width
                    if not (0 <= rr < height) or grid[rr][cc] is None:
                        continue
                    any_votes.append(grid[rr][cc])
                    if not land_here or modern[rr, cc] > 0:
                        votes.append(grid[rr][cc])
            if votes:
                updates[(r, c)] = collections.Counter(votes).most_common(1)[0][0]
            elif any_votes:
                fallback[(r, c)] = collections.Counter(any_votes).most_common(1)[0][0]
        if not updates:
            for (r, c), v in fallback.items():
                grid[r][c] = v
            break
        for (r, c), v in updates.items():
            grid[r][c] = v
    return grid


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--times", default="", help="逗号分隔的 Ma 列表；缺省全部 0..250")
    args = parser.parse_args(argv)
    times = [int(x) for x in args.times.split(",") if x != ""] or list(range(0, 251))

    t0 = time.time()
    log("1/5 读板块路线与多边形…")
    z = zipfile.ZipFile(REPO / "datasets/raw/gplates_2.5_geodata/gplates_2.5.0_geodata.zip")
    polys = load_terrane_polygons(z)
    model = load_rotation_model(z)
    log(f"  {time.time() - t0:.1f}s")

    log("2/5 现代地形 1° 网格（ETOPO 面积平均）…")
    modern = modern_grid_1deg()
    log(f"  {time.time() - t0:.1f}s，高程范围 [{modern.min():.0f}, {modern.max():.0f}] m")

    log("3/5 板块归属查表网格…")
    raw_grid = PlateLookupGrid.build(PlatePolygons(polys), width=WIDTH, height=HEIGHT, fill=False).grid
    # 未覆盖格回填：现代是陆地的格子只接受"现代也是陆地"的邻居板块。否则极区和
    # 群岛有覆盖缺口的岛屿会被分给洋板块，随洋板块漂走、沉进海里——2026-11-29
    # 用户实测发现"地形地块运动中消失"，根因即此。
    lookup = PlateLookupGrid(WIDTH, HEIGHT, _fill_land_aware(raw_grid, modern, WIDTH, HEIGHT))
    centroids = plate_centroids(lookup)
    log(f"  {time.time() - t0:.1f}s，覆盖 {lookup.covered_fraction():.3f}")

    log(f"4/5 生成 {len(times)} 帧…")
    fracs: dict[int, float] = {}
    for t in times:
        tm = -float(t)
        elev = frame_elevation(model, lookup, modern, tm)
        fracs[t] = land_fraction(elev)
        rgba = terrain_rgb(elev)
        out = WEB / f"scenarios/{SCENARIO_ID}/{t}"
        out.mkdir(parents=True, exist_ok=True)
        Image.fromarray(np.asarray(rgba, dtype=np.uint8), "RGBA").save(out / "terrain.png", optimize=True)
        write_meta(t, fracs[t])
        log(f"  {t:>3} Ma 完成，陆地占比 {fracs[t]:.3f}，累计 {time.time() - t0:.1f}s")

    log("5/5 时间轴与快照…")
    write_timeline_and_snapshots(sorted(times))

    log("速度检查（载大陆板块，阈值见调研记录）…")
    rows = speed_report(model, lookup, centroids)
    report = {"land_fraction": fracs, "speed_violations": rows}
    (WEB / f"scenarios/{SCENARIO_ID}/build-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"超速记录 {len(rows)} 条，报告写入 build-report.json")
    log(f"完成，总耗时 {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
