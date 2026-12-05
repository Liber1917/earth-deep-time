"""自编路线的终点拟合（端到端）：逐块贪心 + 十一块联合调整。

目标：把现代陆地分成十一个刚体块，各块转到一个位置，让它们的并集尽量贴合论文里
超大陆的轮廓（Way et al. 2021 存档的陆海掩膜，4°×5°）。南极洲不动。

2026-12-05 的事故：这里以前的版本（route_refine.py 和更早的临时脚本）把论文掩膜
放大到 1° 网格时多做了一次南北翻转，等于对着上下颠倒的图拟合。Aurica 的轮廓南北
大致对称，错得不明显；Amasia 的轮廓在北半球，整个被照到了南半球。是验证队友用
独立实现比对时发现的（终点和论文轮廓的重合度只有 0.15）。现在的规则：
- 1° 网格行 0 是最北；论文文件的纬度是从南到北排的，按"每个 1° 行离哪个论文行最近"
  直接索引，不做任何翻转。
- 拟合的好坏只在论文自己的网格上评（把我们的陆地占比聚合成论文的格子再比），
  不在放大后的 1° 图上评。

用法（仓库根目录；结果写到 SIM_DIR，build_route_frames.py 从那里读）：
    uv run python -m science.trajectory.route_fit --scenario aurica
    uv run python -m science.trajectory.route_fit --scenario amasia
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import numpy as np
from scipy.optimize import differential_evolution

from science.pipelines.build_paleomap_frames import REPO, modern_grid_1deg
from science.trajectory.route_blocks import MODERN_BLOCKS, mutually_exclusive
from science.trajectory.route_fitting import grid_to_vectors, rotate_batch, vectors_to_cells

SIM_DIR = Path("E:/Temp/edt/bc")
WAY_ZIP = REPO / "datasets/raw/way_2021_osf_4yxnk/The_climates_of_Earths_next_supercontinent.zip"
PAPER = {
    "aurica": ("The_climates_of_Earths_next_supercontinent/INPUT_FILES/Z72X46N_aurica_250f.nc", 250),
    "amasia": ("The_climates_of_Earths_next_supercontinent/INPUT_FILES/Z72X46N_amasia_200f2.nc", 200),
}
HEIGHT, WIDTH = 180, 360
LAT1 = 89.5 - np.arange(HEIGHT)  # 行 0 最北
LON1 = np.arange(WIDTH) - 179.5
W1 = np.cos(np.deg2rad(LAT1))
LOCKED = "南极洲"


def load_paper(member: str) -> dict:
    """读论文终点的陆海掩膜（原生的 4°×5° 网格，纬度从南到北）。"""
    xarray = __import__("xarray")
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(WAY_ZIP) as z:
            z.extract(member, tmp)
        with xarray.open_dataset(Path(tmp) / member) as ds:
            return {
                "fraction": ds["fgrnd"].values.astype(float),
                "lat": ds["lat"].values.astype(float),
                "lon": ds["lon"].values.astype(float),
            }


def paper_grid(paper: dict):
    """论文每个格子在 1° 网格上对应的下标（拍平成一维）和每个论文格的面积权重。"""
    row = np.abs(LAT1[:, None] - paper["lat"][None, :]).argmin(axis=1)  # 每个 1° 行离哪个论文行最近
    dlon = (LON1[:, None] - paper["lon"][None, :] + 180.0) % 360.0 - 180.0
    col = np.abs(dlon).argmin(axis=1)
    index = (row[:, None] * len(paper["lon"]) + col[None, :]).ravel()
    dlat = float(np.median(np.diff(np.sort(paper["lat"]))))
    edges_hi = np.sin(np.deg2rad(np.clip(paper["lat"] + dlat / 2.0, -90.0, 90.0)))
    edges_lo = np.sin(np.deg2rad(np.clip(paper["lat"] - dlat / 2.0, -90.0, 90.0)))
    weights = ((edges_hi - edges_lo)[:, None] * np.ones((1, len(paper["lon"])))).ravel()
    return index, weights


def coarse_fraction(land_flat: np.ndarray, index: np.ndarray) -> np.ndarray:
    """1° 的陆地掩膜（拍平）→ 论文每个格子里的陆地占比（面积加权）。"""
    area = np.broadcast_to(W1[:, None], (HEIGHT, WIDTH)).ravel()  # 1° 格的面积权重
    total = np.bincount(index, weights=area)
    part = np.bincount(index, weights=area * land_flat)
    return part / np.maximum(total, 1e-12)


def score(land_flat: np.ndarray, paper: dict, grid) -> dict:
    """在论文自己的网格上比：交并比、论文陆地被盖住的比例、我们的陆地落在轮廓内的比例。"""
    index, weights = grid
    mine = coarse_fraction(land_flat.astype(float), index) > 0.5
    theirs = (paper["fraction"] > 0.5).ravel()
    inter = float((weights * (mine & theirs)).sum())
    return {
        "iou": inter / max(float((weights * (mine | theirs)).sum()), 1e-12),
        "covered": inter / max(float((weights * theirs).sum()), 1e-12),
        "inside": inter / max(float((weights * mine).sum()), 1e-12),
    }


def place(land_cells: dict[str, np.ndarray], params: dict[str, tuple[float, float, float]]) -> np.ndarray:
    """按各块的旋转把现代陆地格搬到终点，返回拍平的陆地掩膜（几块落到同一格就是同一格）。"""
    out = np.zeros(HEIGHT * WIDTH, dtype=bool)
    for name, vecs in land_cells.items():
        pla, plo, ang = params[name]
        rows, cols = vectors_to_cells(rotate_batch(vecs, pla, (plo + 180.0) % 360.0 - 180.0, ang))
        out[rows * WIDTH + cols] = True
    return out


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=list(PAPER), required=True)
    args = parser.parse_args(argv)
    scenario = args.scenario
    t0 = time.monotonic()

    paper = load_paper(PAPER[scenario][0])
    grid = paper_grid(paper)
    theirs_flat = (paper["fraction"] > 0.5).ravel()[grid[0]].reshape(HEIGHT, WIDTH)  # 放大到 1°，行 0 最北
    modern = modern_grid_1deg() > 0
    blocks = mutually_exclusive(modern)
    land_cells = {name: grid_to_vectors(mask) for name, mask in blocks.items()}
    fixed = np.zeros(HEIGHT * WIDTH, dtype=bool)
    rows, cols = vectors_to_cells(land_cells[LOCKED])
    fixed[rows * WIDTH + cols] = True
    movable = sorted((n for n in blocks if n != LOCKED), key=lambda n: -int(blocks[n].sum()))

    # 1) 逐块贪心：大的先放，每块在"还没被占的论文陆地"里找落点
    from science.trajectory.route_fitting import fit_block_greedy

    available = theirs_flat & ~fixed.reshape(HEIGHT, WIDTH)
    params = {LOCKED: (0.0, 0.0, 0.0)}
    for name in movable:
        fit = fit_block_greedy(blocks[name], available, lambda_disp=0.2, seed=42, maxiter=60, popsize=20)
        params[name] = (fit["pivot_lat"], fit["pivot_lon"], fit["angle_deg"])
        available &= ~fit["occupied"]
    greedy = score(place(land_cells, params), paper, grid)
    print(f"{scenario}: 贪心解 {greedy}", flush=True)

    # 2) 联合调整：十块一起微调，直接优化论文网格上的交并比
    x0 = np.array([params[name] for name in movable]).ravel()
    span = np.array([40.0, 40.0, 60.0] * len(movable))
    bounds = list(zip(np.maximum(x0 - span, [-90.0, -1e9, -1e9] * len(movable)),
                     np.minimum(x0 + span, [90.0, 1e9, 1e9] * len(movable))))

    def neg_iou(flat: np.ndarray) -> float:
        trial = dict(params)
        for k, name in enumerate(movable):
            trial[name] = tuple(float(v) for v in flat[3 * k : 3 * k + 3])
        return -score(place(land_cells, trial), paper, grid)["iou"]

    result = differential_evolution(neg_iou, bounds=bounds, x0=x0, seed=7, maxiter=120, popsize=12,
                                    tol=1e-7, polish=False, updating="immediate", init="sobol")
    for k, name in enumerate(movable):
        pla, plo, ang = result.x[3 * k : 3 * k + 3]
        params[name] = (float(pla), float((plo + 180.0) % 360.0 - 180.0), float(ang))
    final = score(place(land_cells, params), paper, grid)
    print(f"{scenario}: 联合调整后 {final}（贪心解的交并比 {greedy['iou']:.3f}），"
          f"用时 {(time.monotonic() - t0) / 60:.1f} 分钟，评估 {result.nfev} 次", flush=True)

    out_file = SIM_DIR / f"route_fit_v2_{scenario}.json"
    out_file.write_text(json.dumps({scenario: params}, ensure_ascii=False, indent=1), encoding="utf-8")
    (SIM_DIR / f"route_fit_v2_{scenario}.meta.json").write_text(
        json.dumps({"greedy": greedy, "final": final, "method": "route_fit.py（贪心 + 联合调整，论文网格上评）"},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"结果已存 {out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
