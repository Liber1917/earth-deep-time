"""自编路线终点的联合调整：十一块大陆一起微调，让并集和论文的超大陆轮廓最重合。

贪心拟合是逐块进行的（每块找最近的可放位置），块与块之间会留缝，也可能挤到一起。
这里把所有可动块的旋转参数放在一起，用差分进化最大化"陆地并集与目标轮廓的重合度"
（按纬度加权的交并比）。在贪心解附近搜索，南极洲保持不动。

用法（仓库根目录；结果写到 SIM_DIR，供 build_route_frames 读取）：
    uv run python -m science.trajectory.route_refine --scenario aurica
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import xarray as xr
from scipy.optimize import differential_evolution

from science.pipelines.build_paleomap_frames import modern_grid_1deg
from science.trajectory.route_blocks import MODERN_BLOCKS
from science.trajectory.route_fitting import grid_to_vectors, rotate_batch, vectors_to_cells

REPO = Path(__file__).resolve().parents[2]
SIM_DIR = Path("E:/Temp/edt/bc")
GREEDY = {
    "aurica": (SIM_DIR / "route_fit_greedy_aurica_v2.json", "Z72X46N_aurica_250f.nc"),
    "amasia": (SIM_DIR / "route_fit_greedy_amasia3.json", "Z72X46N_amasia_200f2.nc"),
}
INPUT_FILES = SIM_DIR / "The_climates_of_Earths_next_supercontinent/INPUT_FILES"
HEIGHT, WIDTH = 180, 360
W = np.repeat(np.cos(np.deg2rad(90.0 - (np.arange(HEIGHT) + 0.5)))[:, None], WIDTH, axis=1).ravel()


def target_mask(zfile: Path) -> np.ndarray:
    """论文终点掩膜（4°×5°）→ 1° 网格的展平布尔数组。"""
    ds = xr.open_dataset(zfile)
    land = ds["fgrnd"].values > 0.5
    src_lat = ds["lat"].values.astype(float)
    src_lon = ds["lon"].values.astype(float)
    ds.close()
    lat_t = 90.0 - (np.arange(HEIGHT) + 0.5)
    lon_t = -180.0 + (np.arange(WIDTH) + 0.5)
    li = np.abs(lat_t[:, None] - src_lat[None, :]).argmin(axis=1)
    dlon = (lon_t[:, None] - src_lon[None, :] + 180.0) % 360.0 - 180.0
    oi = np.abs(dlon).argmin(axis=1)
    return land[li][::-1][:, oi].ravel()


def main(argv: list[str] | None = None) -> int:
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=list(GREEDY), required=True)
    parser.add_argument("--maxiter", type=int, default=150)
    args = parser.parse_args(argv)
    greedy_file, zfile = GREEDY[args.scenario]
    greedy = json.loads(greedy_file.read_bytes().decode("gbk"))[args.scenario]

    modern = modern_grid_1deg() > 0
    movable = [n for n in greedy if not greedy[n].get("locked") and n != "南极洲"]
    # 互斥化，避免分块经纬框交叠的格点被重复搬运（按字典顺序，先到先得）
    taken = np.zeros((HEIGHT, WIDTH), dtype=bool)
    vecs: dict[str, np.ndarray] = {}
    for name, make in MODERN_BLOCKS.items():
        m = make(modern) & ~taken
        taken |= m
        vecs[name] = grid_to_vectors(m)
    target = target_mask(INPUT_FILES / zfile)
    target_area = float((W * target).sum())

    fixed_cells = np.zeros(HEIGHT * WIDTH, dtype=bool)
    r, c = vectors_to_cells(rotate_batch(vecs["南极洲"], 0.0, 0.0, 0.0))
    fixed_cells[r * WIDTH + c] = True

    x0 = np.array([[greedy[n][k] for k in ("pivot_lat", "pivot_lon", "angle_deg")] for n in movable]).ravel()
    span = np.array([40.0, 40.0, 60.0] * len(movable))
    lo = np.maximum(x0 - span, [-90.0, -1e9, -1e9] * len(movable))
    hi = np.minimum(x0 + span, [90.0, 1e9, 1e9] * len(movable))

    def union(flat: np.ndarray) -> np.ndarray:
        u = fixed_cells.copy()
        for k, name in enumerate(movable):
            pla, plo, ang = flat[3 * k : 3 * k + 3]
            rows, cols = vectors_to_cells(rotate_batch(vecs[name], pla, (plo + 180.0) % 360.0 - 180.0, ang))
            u[rows * WIDTH + cols] = True
        return u

    def neg_iou(flat: np.ndarray) -> float:
        u = union(flat)
        inter = float((W * (u & target)).sum())
        return -inter / max(float((W * (u | target)).sum()), 1e-9)

    iou0 = -neg_iou(x0)
    print(f"{args.scenario}: 贪心解的重合度 {iou0:.3f}；可动块 {len(movable)} 个，{x0.size} 个参数", flush=True)
    t0 = time.monotonic()
    result = differential_evolution(
        neg_iou, bounds=list(zip(lo, hi)), x0=x0, seed=7, maxiter=args.maxiter,
        popsize=12, tol=1e-7, polish=False, updating="immediate", init="sobol",
    )
    iou1 = -float(result.fun)
    u = union(result.x)
    covered = float((W * (u & target)).sum()) / target_area
    inside = float((W * (u & target)).sum()) / max(float((W * u).sum()), 1e-9)
    print(f"联合调整后：重合度 {iou1:.3f}（原 {iou0:.3f}），轮廓被盖住 {covered:.0%}，陆地在轮廓内 {inside:.0%}，"
          f"用时 {(time.monotonic() - t0) / 60:.1f} 分钟，评估 {result.nfev} 次", flush=True)

    out = dict(greedy)
    for k, name in enumerate(movable):
        pla, plo, ang = result.x[3 * k : 3 * k + 3]
        out[name] = {"pivot_lat": float(pla), "pivot_lon": float((plo + 180.0) % 360.0 - 180.0),
                     "angle_deg": float(ang), "refined": True}
    out_file = SIM_DIR / f"route_fit_refined_{args.scenario}.json"
    out_file.write_text(json.dumps({args.scenario: out}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"结果已存 {out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
