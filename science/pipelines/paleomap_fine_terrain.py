"""PALEOMAP 情景的高分辨率地形：把现代高分辨率地形按板块路线搬到指定时刻，输出 0.1°。

规则和自编路线的 route_fine_terrain.py 相同（回查法）：每个目标格按它所属板块的旋转
转回现代，落在那块板块的陆地上就取那里的高程；几块陆地落到同一格时保留地势高的一方；
没有大陆的地方是海底（目标位置现在是海的沿用现代海底，否则是深海）。

2026-12-05 试过和 1° 管线一样的散射法，在 0.1° 上不行：散射不保面积，大陆往高纬度搬的
时候一个源格填不满一个目标格，陆地上留下空洞被当成海，250 Ma 的陆占比只有 19%
（现代 29%，1° 散射版是 24.5%）。线上 1° 帧的极区噪点也是这个原因。
回查法要做到每个目标格，所以板块多的时候不能把整张图每个板块都转一遍；这里的做法是
先用散射找出每块板块落在哪些目标格附近（落点周围 RADIUS 格以内），只对这些格回查。

用法（仓库根目录）：
    uv run python -m science.pipelines.paleomap_fine_terrain --time 250 --out E:/Temp/edt/bc/hero
输出 <out>/paleomap_<time>Ma_terrain_0p1.npy（float32，1800 行 × 3600 列，行 0 最北，单位米）
和一张等距圆柱投影的预览 PNG。
"""

from __future__ import annotations

import argparse
import sys
import time
import zipfile
from pathlib import Path

import numpy as np

from science.colormap import terrain_rgb
from science.pipelines.build_paleomap_frames import REPO, _fill_land_aware, modern_grid_1deg
from science.pipelines.build_route_frames import DEEP_OCEAN_M, rotate_many
from science.pipelines.route_fine_terrain import NLAT, NLON, STEP, etopo_0p1, land_fraction
from science.trajectory.plates import PlateLookupGrid, PlatePolygons, load_rotation_model, load_terrane_polygons
from science.trajectory.rotations import quat_conjugate


def plate_table_1deg(modern_1deg: np.ndarray) -> tuple[list[int], np.ndarray]:
    """现代 1° 每一格归哪个板块（和 build_paleomap_frames 同样的查表与回填）。返回 (板块编号列表, 归属表，-1 表示没有)。"""
    z = zipfile.ZipFile(REPO / "datasets/raw/gplates_2.5_geodata/gplates_2.5.0_geodata.zip")
    polys = load_terrane_polygons(z)
    raw = PlateLookupGrid.build(PlatePolygons(polys), width=360, height=180, fill=False).grid
    filled = _fill_land_aware(raw, modern_1deg, 360, 180)
    plates = sorted({p for row in filled for p in row if p is not None})
    index_of = {p: i for i, p in enumerate(plates)}
    table = np.array([[index_of[p] if p is not None else -1 for p in row] for row in filled], dtype=np.int16)
    return plates, table


RADIUS = 3  # 散射落点周围多少格以内算这块板块可能覆盖到的目标格


def fine_frame(model, plates: list[int], table_1deg: np.ndarray, z_fine: np.ndarray, time_ma: float) -> np.ndarray:
    """0.1° 的一帧（回查法）。返回值里陆地是高程（米），海洋是负值。"""
    owner = np.repeat(np.repeat(table_1deg, 10, axis=0), 10, axis=1).ravel()
    flat_z = z_fine.ravel()
    rows, cols = np.divmod(np.arange(flat_z.size), NLON)
    lats = np.deg2rad(90.0 - (rows + 0.5) * STEP)
    lons = np.deg2rad(-180.0 + (cols + 0.5) * STEP)
    vecs = np.column_stack([np.cos(lats) * np.cos(lons), np.cos(lats) * np.sin(lons), np.sin(lats)])
    land = flat_z > 0
    best = np.zeros(flat_z.size, dtype=np.float32)  # 只记正值；没有大陆的格最后当成海
    offsets = np.arange(-RADIUS, RADIUS + 1)
    chunk = 200_000

    def target_cells(moved: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        la = np.degrees(np.arcsin(np.clip(moved[:, 2], -1.0, 1.0)))
        lo = np.degrees(np.arctan2(moved[:, 1], moved[:, 0]))
        return ((90.0 - la) / STEP).astype(np.int64), ((lo + 180.0) / STEP).astype(np.int64) % NLON

    for k, plate in enumerate(plates):
        idx = np.flatnonzero(land & (owner == k))
        if idx.size == 0:
            continue
        q = model.absolute(plate, time_ma)  # 把当时的位置转回现今
        for start in range(0, idx.size, chunk):
            part = idx[start : start + chunk]
            moved = rotate_many(vecs[part], quat_conjugate(q))  # 现今位置 → 当时位置，只用来圈出候选格
            tr, tc = target_cells(moved)
            cr = np.clip(tr[:, None] + offsets[None, :], 0, NLAT - 1).ravel()
            cc = (tc[:, None] + offsets[None, :]) % NLON
            cand = np.unique(cr * NLON + cc.ravel())
            back = rotate_many(vecs[cand], q)
            sr, sc = target_cells(back)
            src = sr * NLON + sc
            value = flat_z[src]
            take = (owner[src] == k) & (value > 0)
            np.maximum.at(best, cand[take], value[take])
    best = best.reshape(NLAT, NLON)
    ocean = np.where(z_fine < 0, z_fine, DEEP_OCEAN_M)  # 现在是陆、那帧没有大陆的地方是新海底
    return np.where(best > 0, best, ocean).astype(np.float32)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--time", type=float, required=True, help="单位 Ma，0 到 250")
    parser.add_argument("--out", default="E:/Temp/edt/bc/hero")
    args = parser.parse_args(argv)

    t0 = time.monotonic()
    modern_1deg = modern_grid_1deg()
    plates, table = plate_table_1deg(modern_1deg)
    z = zipfile.ZipFile(REPO / "datasets/raw/gplates_2.5_geodata/gplates_2.5.0_geodata.zip")
    model = load_rotation_model(z)
    z_fine = etopo_0p1()
    modern_frac = land_fraction(z_fine)
    elev = fine_frame(model, plates, table, z_fine, -args.time)
    frac = land_fraction(elev)
    if frac > modern_frac + 0.03:
        raise SystemExit(f"{args.time} Ma 的陆占比 {frac:.3f} 高于现代的 {modern_frac:.3f}，刚体搬运不可能让陆地变多，停。")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"paleomap_{args.time:g}Ma_terrain_0p1"
    np.save(out_dir / f"{stem}.npy", elev)
    from PIL import Image

    Image.fromarray(np.asarray(terrain_rgb(elev), dtype=np.uint8), "RGBA").save(out_dir / f"{stem}.png", optimize=True)
    print(f"{stem}：网格 {NLON}×{NLAT}，板块 {len(plates)} 个，现代陆占比 {modern_frac:.3f}，这一帧 {frac:.3f}，"
          f"用时 {time.monotonic() - t0:.0f}s，已存 {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
