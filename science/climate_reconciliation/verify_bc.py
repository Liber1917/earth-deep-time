"""边界条件逐片核对：每一片的 .sra 文件，拿它的源地形用另一种写法重算一遍，逐格比。

查三样：
- 掩膜：等于"每个源格整个算进含它格心的那一格、权重 cos(纬度)"的结果。这是和
  make_bc.convert_fields 定义相同的算法，但在这里独立写了一遍，逐格必须完全相同。
- 陆地高程：等于这一格里陆地格的平均高程（米），不被海洋占比稀释。
- 最南一行：和源地形一致（以前永远是海）。

2026-12-05 的纬度错位和山地稀释就是这样查出来的。那时还没有这个脚本，是先发现
"边界条件和网页地形对不上"（逐格一致只有 0.87），再一行一行找出来的。
收尾脚本里的 check_land_mask 只查"输出对地形文件"；这个脚本查"地形文件对源地形"。

用法（仓库根目录，约两分钟，要 ETOPO 和 GPlates 原始数据）：
    uv run python -m science.climate_reconciliation.verify_bc
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from science.climate_reconciliation.make_bc import T21_LAT_DEFAULT
from science.climate_reconciliation.run_notes import bc_land_mask_path, read_sra_mask
from science.pipelines.build_paleomap_frames import modern_grid_1deg
from science.pipelines.build_route_frames import FIT_FILES, block_owner_table, build_routes, frame_elevation, load_fits, seas_for

BC = Path("E:/Temp/edt/bc")
JOB_FILES = [
    BC / "climate_bc/jobs.json",
    BC / "route_climate_bc/jobs.json",
    BC / "modern_bc/jobs.json",
    BC / "paper_bc/jobs.json",
]
G = 9.80665
_EDGES = np.concatenate([[90.0], (T21_LAT_DEFAULT[:-1] + T21_LAT_DEFAULT[1:]) / 2.0, [-90.0]])


def expected(land: np.ndarray, elevation: np.ndarray, src_lat: np.ndarray, src_lon: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """独立写法：(掩膜, 陆地平均高程[米])，形状 (32, 64)。land 是陆地分数，elevation 是高程（米）。"""
    row = np.array([int(np.flatnonzero((a <= _EDGES[:-1]) & (a > _EDGES[1:]))[0]) for a in src_lat])
    col = np.floor((src_lon + 180.0) / 5.625).astype(int) % 64
    weight = np.cos(np.deg2rad(src_lat))[:, None] * np.ones((1, len(src_lon)))
    index = (row[:, None], col[None, :])
    area = np.zeros((32, 64))
    land_area = np.zeros((32, 64))
    land_height = np.zeros((32, 64))
    np.add.at(area, index, weight)
    np.add.at(land_area, index, weight * land)
    np.add.at(land_height, index, weight * land * elevation)
    with np.errstate(invalid="ignore", divide="ignore"):
        mask = land_area / area > 0.5
        mean = np.where(land_area > 0, land_height / land_area, 0.0)
    return mask, np.maximum(mean, 0.0)


def sources() -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]:
    """每片作业的源地形：名字 → (陆地分数, 高程, 源纬度, 源经度)。和各个 prepare 脚本用同一个函数。"""
    out: dict = {}
    src_lat = 90.0 - (np.arange(180) + 0.5)
    src_lon = -180.0 + (np.arange(360) + 0.5)
    modern = modern_grid_1deg()

    # PALEOMAP 的十个时间点
    import zipfile

    from science.pipelines.build_paleomap_frames import _fill_land_aware
    from science.trajectory.frames import frame_elevation as paleomap_frame
    from science.trajectory.plates import PlateLookupGrid, PlatePolygons, load_rotation_model, load_terrane_polygons

    REPO = Path(__file__).resolve().parents[2]
    z = zipfile.ZipFile(REPO / "datasets/raw/gplates_2.5_geodata/gplates_2.5.0_geodata.zip")
    polygons = load_terrane_polygons(z)
    model = load_rotation_model(z)
    raw = PlateLookupGrid.build(PlatePolygons(polygons), width=360, height=180, fill=False).grid
    lookup = PlateLookupGrid(360, 180, _fill_land_aware(raw, modern, 360, 180))
    for t in range(25, 251, 25):
        elev = paleomap_frame(model, lookup, modern, -float(t))
        out[f"climate_{t}"] = ((elev > 0).astype(float), np.maximum(elev, 0.0), src_lat, src_lon)

    # 两条路线
    owner_code, owner_table = block_owner_table(modern)
    for scen, (fit_file, end_ma) in FIT_FILES.items():
        routes = build_routes(scen, load_fits(fit_file)[scen], end_ma)
        for t in list(range(25, end_ma, 25)) + [end_ma]:
            name = f"route_{scen}_{t}" + ("_end" if t == end_ma else "")
            elev = frame_elevation(routes, owner_code, owner_table, modern, -float(t), seas_for(scen, -float(t)))
            out[name] = ((elev > 0).astype(float), np.maximum(elev, 0.0), src_lat, src_lon)

    out["modern_ctrl"] = ((modern > 0).astype(float), np.maximum(modern, 0.0), src_lat, src_lon)

    # 论文自己地形的两个终点（46×72 网格）
    import xarray as xr

    from science.climate_reconciliation.make_bc import EXPERIMENTS, INPUT

    for name in ("aurica_250f", "amasia_200f"):
        if not INPUT.exists():
            continue
        with xr.open_dataset(INPUT / EXPERIMENTS[name]) as ds:
            land = np.nan_to_num(np.asarray(ds["fgrnd"].values, dtype=float))
            elev = np.where(land > 0, np.nan_to_num(np.asarray(ds["zatmo"].values, dtype=float)), 0.0)
            out[name] = (land, np.maximum(elev, 0.0), np.asarray(ds["lat"].values, dtype=float),
                         np.asarray(ds["lon"].values, dtype=float))
    return out


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    jobs: dict[str, dict] = {}
    for f in JOB_FILES:
        if f.exists():
            for job in json.loads(f.read_text(encoding="utf-8")):
                jobs.setdefault(job["name"], job)
    src = sources()
    print(f"{'片':24s} {'掩膜逐格':>8s} {'高程最大差(米)':>12s} {'最北一行陆地格':>12s} {'最南一行陆地格':>12s}  问题")
    bad = 0
    for name, job in sorted(jobs.items()):
        if name not in src:
            print(f"{name:24s} 没有源地形，跳过")
            continue
        mask_path = bc_land_mask_path(job)
        if not mask_path.exists():
            print(f"{name:24s} 没有 {mask_path}")
            bad += 1
            continue
        want_mask, want_height = expected(*src[name])
        mask = read_sra_mask(mask_path)
        topo_file = mask_path.with_name(mask_path.name.replace("0172", "0129"))
        lines = topo_file.read_text(encoding="ascii").splitlines()
        height = np.array([float(token) for line in lines[1:] for token in line.split()]).reshape(32, 64) / G
        problems = []
        same = float((mask == want_mask).mean())
        if same < 1.0:
            problems.append("掩膜和独立写法不完全相同")
        diff = float(np.abs(height[mask] - want_height[mask]).max()) if mask.any() else 0.0
        if diff > 0.01:
            problems.append("陆地高程不等于陆地平均高程")
        if mask[31].sum() != want_mask[31].sum() or mask[0].sum() != want_mask[0].sum():
            problems.append("极点两行和源地形对不上")
        bad += bool(problems)
        print(f"{name:24s} {same:>8.3f} {diff:>12.4f} {int(mask[0].sum()):>12d} {int(mask[31].sum()):>12d}  {'；'.join(problems)}")
    print(f"\n共核对 {len(jobs)} 片，{bad} 片有问题")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
