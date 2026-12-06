"""自编路线的终点拟合（v3，2026-12-06）：在上一版的基础上修，欧亚并成一块，拟合里加重叠代价。

v2（2026-12-05）把现代陆地按十一个经纬度框分开，欧洲和亚洲各是一块，逐块贪心再联合调整，
目标只有一项：各块的并集和论文里超大陆轮廓的交并比。用户看 250 Ma 的主图，发现"亚欧大陆
被切了一刀"：两块各转各的，中间裂开一个几百公里宽的海湾。另外交并比只看并集，块与块叠在
一起多少都看不出来，北美洲和亚洲有一部分是叠着的。

v3 的做法：
- 分块用 route_blocks.rigid_blocks：欧洲和亚洲并成"欧亚"一块，其余块和 v2 一样。
- 欧亚这块不重新找位置，沿用 v2 里亚洲的旋转（下面的 V2）。欧洲跟着亚洲走，地图整体
  还是 v2 的样子。整块从头重拟合试过：大陆转了 180 度，交并比掉到 0.66，不可取。
- 其余六块从 v2 的位置出发联合调整，目标是"交并比 − 0.5 × 重叠比例"。重叠比例是
  两块以上叠在一起的陆地面积除以论文陆地的面积。权重取 0.5：一块陆地叠在别的陆地下面，
  和落在轮廓外面，扣分一样多。
- 重叠清不掉。刚体块拼不出论文的轮廓，硬要完全不叠，交并比掉到 0.68 以下（试过权重 1.0）。
  叠着的地方按碰撞处理，出地形时保留地势高的一侧。

拟合的好坏只在论文自己的网格上评（把我们的陆地占比聚合成论文的格子再比），不在放大后的
1° 图上评。论文文件的纬度从南到北排，按"每个 1° 行离哪个论文行最近"直接索引，不做翻转
（2026-12-05 的事故：多做了一次南北翻转，Amasia 整个被照到了南半球）。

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
from science.trajectory.route_blocks import rigid_blocks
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
AREA = np.broadcast_to(W1[:, None], (HEIGHT, WIDTH)).ravel()  # 1° 格的面积权重（拍平）
LOCKED = "南极洲"
MERGED = "欧亚"
OVERLAP_WEIGHT = 0.5
MAXITER = 400

# 出发点：v2 的拟合结果（route_fit_v2_<情景>.json，2026-12-05），数值原样抄在这里，拟合不用依赖那个文件。
# 欧亚用其中亚洲的旋转，其余六块从这里出发。每项是 (极点纬度, 极点经度, 角度)，把现代位置转到终点。
V2 = {
    "aurica": {
        "亚洲": (-49.347116643850896, 86.84410687914772, 86.4831545963663),
        "北美": (4.444449360682835, -97.85632176165262, -62.88366147688508),
        "非洲": (-53.02835936077074, 36.73118601136298, -26.28250690972528),
        "南美": (-13.790608895481437, 166.84798202890437, -90.67197451060214),
        "澳洲": (29.731305878394725, -123.25651913335795, -92.5586711940915),
        "格陵兰": (50.791705472531454, -134.93992846456817, -85.10186795027049),
        "东南亚群岛": (69.10781604364851, -15.975579680657916, -119.25113443899356),
    },
    "amasia": {
        "亚洲": (49.46863522076798, 136.08505605215487, -40.47907840443302),
        "北美": (-55.1037819235761, 65.61107933759942, -13.649313089820769),
        "非洲": (15.069244491223554, -73.84362377631973, 21.775422056007997),
        "南美": (21.86180184275898, -121.87958709393735, 120.82515989135626),
        "澳洲": (-28.132931090509985, -103.03463213590415, -90.33475215012768),
        "格陵兰": (77.54247246916516, -90.83655179644381, 122.83044558244131),
        "东南亚群岛": (-20.67777245287231, -12.820341173026634, 94.99807994480653),
    },
}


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


def land_cover(land_cells: dict[str, np.ndarray], params: dict[str, tuple[float, float, float]]) -> np.ndarray:
    """各块按旋转搬到终点后叠在一起的层数（拍平）：0 是海，1 是一块陆地，2 以上是有两块以上叠着。

    每块先各自去重再相加。一块里两个格子落到同一格（块往赤道挪时会这样）不算叠：
    出地形是回查法，一块内部不会有这种重复。
    """
    total = np.zeros(HEIGHT * WIDTH, dtype=np.int16)
    for name, vecs in land_cells.items():
        pla, plo, ang = params[name]
        rows, cols = vectors_to_cells(rotate_batch(vecs, pla, (plo + 180.0) % 360.0 - 180.0, ang))
        one = np.zeros(HEIGHT * WIDTH, dtype=np.int16)
        one[rows * WIDTH + cols] = 1
        total += one
    return total


def stacked_fraction(cover: np.ndarray, paper_area: float) -> float:
    """两块以上叠在一起的陆地面积，除以论文陆地的面积。"""
    return float((AREA * np.maximum(cover - 1, 0)).sum()) / paper_area


def evaluate(params: dict, land_cells: dict, paper: dict, grid, paper_area: float) -> dict:
    """交并比那三项，加重叠比例。"""
    cover = land_cover(land_cells, params)
    return {**score(cover > 0, paper, grid), "overlap": stacked_fraction(cover, paper_area)}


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
    paper_area = float((AREA * theirs_flat.ravel()).sum())
    blocks = rigid_blocks(modern_grid_1deg() > 0)
    land_cells = {name: grid_to_vectors(mask) for name, mask in blocks.items()}

    fixed = {LOCKED: (0.0, 0.0, 0.0), MERGED: V2[scenario]["亚洲"]}
    movable = sorted((n for n in blocks if n not in fixed), key=lambda n: -int(blocks[n].sum()))
    x0 = np.array([V2[scenario][name] for name in movable]).ravel()
    span = np.array([40.0, 40.0, 60.0] * len(movable))
    bounds = list(zip(np.maximum(x0 - span, [-90.0, -1e9, -1e9] * len(movable)),
                      np.minimum(x0 + span, [90.0, 1e9, 1e9] * len(movable))))

    def unpack(flat: np.ndarray) -> dict:
        out = dict(fixed)
        for k, name in enumerate(movable):
            out[name] = tuple(float(v) for v in flat[3 * k: 3 * k + 3])
        return out

    def loss(flat: np.ndarray) -> float:
        r = evaluate(unpack(flat), land_cells, paper, grid, paper_area)
        return -(r["iou"] - OVERLAP_WEIGHT * r["overlap"])

    start = evaluate(unpack(x0), land_cells, paper, grid, paper_area)
    print(f"{scenario}: 出发点（欧亚并回去，其余六块在 v2 的位置）{start}", flush=True)
    result = differential_evolution(loss, bounds=bounds, x0=x0, seed=7, maxiter=MAXITER, popsize=12,
                                    tol=1e-7, polish=False, updating="immediate", init="sobol")
    params = unpack(result.x)
    for name in movable:  # 经度写成正负 180 度以内
        pla, plo, ang = params[name]
        params[name] = (float(pla), float((plo + 180.0) % 360.0 - 180.0), float(ang))
    final = evaluate(params, land_cells, paper, grid, paper_area)
    print(f"{scenario}: 调整后 {final}（出发点的交并比 {start['iou']:.3f}），"
          f"用时 {(time.monotonic() - t0) / 60:.1f} 分钟，评估 {result.nfev} 次", flush=True)

    out_file = SIM_DIR / f"route_fit_v3_{scenario}.json"
    out_file.write_text(json.dumps({scenario: params}, ensure_ascii=False, indent=1), encoding="utf-8")
    (SIM_DIR / f"route_fit_v3_{scenario}.meta.json").write_text(
        json.dumps({"start": start, "final": final,
                    "method": "route_fit.py v3（欧亚并成一块、沿用 v2 里亚洲的旋转，其余六块从 v2 出发联合调整，"
                              "目标是交并比减去 0.5 倍的重叠比例）"},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"结果已存 {out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
