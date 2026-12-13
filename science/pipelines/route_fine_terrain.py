"""自编路线的高分辨率地形：把现代高分辨率地形按路线搬到指定时刻，输出 0.1°（约 11 公里一格）。

和 build_route_frames.frame_elevation 是同一套规则（只有大陆跟着板块走，海底留在原地，
大陆搬走的地方给深海值），只是网格从 1° 换成 0.1°，底图用 ETOPO 2022 的 60 弧秒原始数据
按面积平均到 0.1°。块归属直接沿用 1° 的归属表（每个 0.1° 格归它所在的 1° 格那一块）。
最后一步也相同：被大陆围住、气候模式又看不见、又不是现代海的水面填成陆地
（science/trajectory/trapped_water.py，2026-12-12）。

用法（仓库根目录）：
    uv run python -m science.pipelines.route_fine_terrain --scenario aurica --time 250 --out E:/Temp/edt/bc/hero
输出 <out>/<scenario>_<time>Ma_terrain_0p1.npy（float32，1800 行 × 3600 列，行 0 最北，单位米）
和一张等距圆柱投影的预览 PNG。
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling

from science.colormap import terrain_rgb
from science.pipelines.build_paleomap_frames import REPO
from science.pipelines.build_paleomap_frames import modern_grid_1deg
from science.pipelines.build_route_frames import (
    DEEP_OCEAN_M,
    FIT_FILES,
    LOCKED,
    back_rotators,
    block_owner_table,
    build_routes,
    check_same_blocks,
    frame_elevation,
    load_fits,
    model_land_cells,
    rotate_many,
    seas_for,
)
from science.trajectory.trapped_water import fill_trapped_water

STEP = 0.1
NLAT, NLON = int(round(180 / STEP)), int(round(360 / STEP))


def etopo_0p1() -> np.ndarray:
    """ETOPO 2022 60 弧秒 → 0.1° 面积平均高程（米），行 0 最北。"""
    tif = next((REPO / "datasets/raw/etopo_2022_60s_surface").glob("*.tif"))
    with rasterio.open(tif) as ds:
        data = ds.read(1, out_shape=(NLAT, NLON), resampling=Resampling.average, masked=True)
    return np.ma.filled(data.astype(np.float32), 0.0)


def fine_frame(routes, owner_code: dict[str, int], owner_table_1deg: np.ndarray, z_fine: np.ndarray, time_ma: float,
               model_land: np.ndarray, extra: dict | None = None) -> np.ndarray:
    """0.1° 的一帧。返回值里陆地是高程（米），海洋是负值。

    model_land：气候模式（T21）里哪些格是陆地，由同一时刻 1° 网格的那一帧算出来
    （build_route_frames.model_land_cells）。最后一步"填掉模式看不见的被围水面"以它为准，
    1° 和 0.1° 两个网格才认得同一些格子；每个模式格里陆地的平均高程填前填后一样。
    extra：这个时刻按气候收支定下来的名单（build_route_frames.seas_for，ADR-018），和 1° 那一帧用同一份。
    """
    check_same_blocks(routes, owner_code)
    rr, cc = np.nonzero(np.ones((NLAT, NLON), dtype=bool))
    # 格心坐标必须按 0.1° 算。build_route_frames.cell_vectors 写死了 1°，直接拿来用会把
    # 位置放大十倍，整张图变成重复平铺（2026-12-05 预览时抓到）。
    lats = np.deg2rad(90.0 - (rr + 0.5) * STEP)
    lons = np.deg2rad(-180.0 + (cc + 0.5) * STEP)
    target = np.column_stack([np.cos(lats) * np.cos(lons), np.cos(lats) * np.sin(lons), np.sin(lats)])
    flat_z = z_fine.ravel()
    owner_fine = np.repeat(np.repeat(owner_table_1deg, 10, axis=0), 10, axis=1).ravel()
    best = np.full(rr.size, -np.inf, dtype=np.float32)
    land_value = np.full(rr.size, np.nan, dtype=np.float32)
    owner = np.zeros(rr.size, dtype=np.int16)  # 陆地格：是哪一块搬来的
    for name, route in routes.items():
        back = rotate_many(target, route.quat_at(time_ma))  # 把 t 时刻的位置转回现今
        la = np.degrees(np.arcsin(np.clip(back[:, 2], -1.0, 1.0)))
        lo = np.degrees(np.arctan2(back[:, 1], back[:, 0]))
        src_r = np.clip(((90.0 - la) / STEP).astype(np.int64), 0, NLAT - 1)
        src_c = ((lo + 180.0) / STEP).astype(np.int64) % NLON
        src = src_r * NLON + src_c
        value = flat_z[src]
        take = (owner_fine[src] == owner_code[name]) & (value > 0) & (value > best)
        best[take] = value[take]
        land_value[take] = value[take]
        owner[take] = owner_code[name]
    land_value = land_value.reshape(NLAT, NLON)
    out = np.where(np.isnan(land_value) & (z_fine < 0), z_fine, land_value).astype(np.float32)
    out[np.isnan(out)] = DEEP_OCEAN_M
    return fill_trapped_water(out, owner.reshape(NLAT, NLON), back_rotators(routes, owner_code, time_ma), z_fine,
                              owner_fine.reshape(NLAT, NLON), STEP, model_land,
                              locked_codes=(owner_code[LOCKED],), extra=extra).astype(np.float32)


def land_fraction(elev: np.ndarray) -> float:
    lat = 90.0 - (np.arange(elev.shape[0]) + 0.5) * 180.0 / elev.shape[0]
    w = np.cos(np.deg2rad(lat))[:, None]
    return float((w * (elev > 0)).sum() / (w.sum() * elev.shape[1]))


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=list(FIT_FILES), required=True)
    parser.add_argument("--time", type=float, required=True, help="单位 Ma；250 就是 Aurica 路线的终点")
    parser.add_argument("--out", default="E:/Temp/edt/bc/hero")
    args = parser.parse_args(argv)

    t0 = time.monotonic()
    fit_file, _end = FIT_FILES[args.scenario]
    routes = build_routes(args.scenario, load_fits(fit_file)[args.scenario], 250 if args.scenario == "aurica" else 200)
    modern = modern_grid_1deg()
    owner_code, owner_table_1deg = block_owner_table(modern)
    z_fine = etopo_0p1()
    modern_frac = land_fraction(z_fine)
    # 气候模式的边界条件是从 1° 网格的地形算的：先出 1° 的这一帧，问它模式里哪些格是陆地
    extra = seas_for(args.scenario, -args.time)
    coarse = frame_elevation(routes, owner_code, owner_table_1deg, modern, -args.time, extra)
    elev = fine_frame(routes, owner_code, owner_table_1deg, z_fine, -args.time, model_land_cells(coarse), extra)
    frac = land_fraction(elev)
    if frac > modern_frac + 0.03:
        raise SystemExit(f"{args.time} Ma 的陆占比 {frac:.3f} 高于现代的 {modern_frac:.3f}，刚体搬运不可能让陆地变多，停。")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{args.scenario}_{args.time:g}Ma_terrain_0p1"
    np.save(out_dir / f"{stem}.npy", elev.astype(np.float32))
    from PIL import Image

    Image.fromarray(np.asarray(terrain_rgb(elev), dtype=np.uint8), "RGBA").save(out_dir / f"{stem}.png", optimize=True)
    print(f"{stem}：网格 {NLON}×{NLAT}，现代陆占比 {modern_frac:.3f}，这一帧 {frac:.3f}，"
          f"用时 {time.monotonic() - t0:.0f}s，已存 {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
