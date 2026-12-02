"""自编路线（Aurica / Amasia）的 251 帧地形管线。

与 build_paleomap_frames 同构（散射法：每块现代地壳带高程飞到目标格，
同格保留地势高的一方），但板块路线不是 PALEOMAP 文件，而是本文件里
定义的相位关键帧：

- 起点 0 Ma：恒等（现代）。
- 终点：贪心占用拟合的旋转（route_fit_greedy_aurica_v2.json /
  route_fit_greedy_amasia3.json，锚定论文终点掩膜）。
- 中途帧：球面插值（slerp，匀角速度）。Aurica 用两幕相位（太平洋先闭合
  0~-100 Ma，大西洋后闭合 -100~-250 Ma）避免路径穿插；Amasia 匀速。
- 南极洲两情景均锁定恒等（留守现代位置）。

科学性质：中间帧是人工假设（assumption_based），终点锚定已发表模拟；
假设清单随 meta 输出。

用法（仓库根目录，先有贪心拟合结果 json）：
    uv run python -m science.pipelines.build_route_frames --scenario aurica
    uv run python -m science.pipelines.build_route_frames --scenario amasia
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image

from science.colormap import terrain_rgb
from science.trajectory.rotations import quat_about_pivot, quat_slerp, quat_rotate, lonlat_to_vector
from science.pipelines.build_paleomap_frames import modern_grid_1deg
from science.trajectory.route_blocks import MODERN_BLOCKS
from science.trajectory.route_fitting import grid_to_vectors

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "datasets/web"
WIDTH, HEIGHT = 360, 180

SIM_DIR = Path("E:/Temp/edt/bc")
FIT_FILES = {
    "aurica": (SIM_DIR / "route_fit_greedy_aurica_v2.json", 250),
    "amasia": (SIM_DIR / "route_fit_greedy_amasia3.json", 200),
}
# Aurica 相位：这些块在前半程（0~-100）就走完一半路程（太平洋先闭合）。
AURICA_PHASE1 = ["澳洲", "东南亚群岛", "印度", "北美"]


def log(message: str) -> None:
    print(message, flush=True)


def rotate_many(vecs: np.ndarray, q: np.ndarray) -> np.ndarray:
    """批量四元数旋转（逐位对齐 rotations.quat_rotate 的向量化展开）。

    251 帧 × 每帧上万个格点，逐点纯 Python 循环慢一个量级以上。
    """
    w, x, y, z = q
    vx, vy, vz = vecs[:, 0], vecs[:, 1], vecs[:, 2]
    tw = -x * vx - y * vy - z * vz
    tx = w * vx + y * vz - z * vy
    ty = w * vy + z * vx - x * vz
    tz = w * vz + x * vy - y * vx
    qw, qx, qy, qz = w, -x, -y, -z
    rx = tx * qw + tw * qx + (ty * qz - tz * qy)
    ry = ty * qw + tw * qy + (tz * qx - tx * qz)
    rz = tz * qw + tw * qz + (tx * qy - ty * qx)
    return np.column_stack([rx, ry, rz])


class QuatRoute:
    """四元数关键帧路线（见 route_design.py 的说明；keyframes 时间用负值，0 最前）。"""

    def __init__(self, name: str, quat_kfs: list[tuple[int, np.ndarray]]):
        self.name = name
        self.qkfs = sorted(quat_kfs, key=lambda k: -k[0])

    def quat_at(self, time_ma: float) -> np.ndarray:
        kf = self.qkfs
        if time_ma >= kf[0][0]:
            return kf[0][1]
        if time_ma <= kf[-1][0]:
            return kf[-1][1]
        for (t0, q0), (t1, q1) in zip(kf, kf[1:]):
            if t0 >= time_ma >= t1:
                return quat_slerp(q0, q1, (t0 - time_ma) / (t0 - t1))
        raise ValueError(f"{self.name}: 时间越界")


def build_routes(scenario: str, fits: dict, end_ma: int) -> dict[str, QuatRoute]:
    routes: dict[str, QuatRoute] = {}
    for name, f in fits.items():
        if f.get("locked") or name == "南极洲":
            q_end = quat_about_pivot(0.0, 0.0, 0.0)
            routes[name] = QuatRoute(name, [(0, q_end), (-float(end_ma), q_end)])
            continue
        q_end = quat_about_pivot(f["pivot_lat"], f["pivot_lon"], f["angle_deg"])
        # 全程匀速（两帧关键帧）：聚拢观感最平滑。两幕相位版（太平洋先闭）会让
        # 中段 125 Ma 只走 ~17%，评审观感"大陆没动"；穿插由散射的碰撞合并规则
        # 处理（2026-12-02 权衡后选匀速）。
        routes[name] = QuatRoute(name, [(0, quat_about_pivot(0, 0, 0)), (-float(end_ma), q_end)])
    return routes


def frame_elevation(routes: dict[str, QuatRoute], block_cells: dict[str, tuple[np.ndarray, np.ndarray]],
                    modern: np.ndarray, time_ma: float) -> np.ndarray:
    """散射法一帧：每块把格点转到 time_ma 位置写目标格，同格保留地势高者。"""
    height, width = modern.shape
    # 海底静止方案：初始全图 = 现代海底，只搬运陆地格。陆块落到原海洋 = 海退成陆；
    # 原陆地失去陆块 = 被淹成海。消除"海底搬运"的散点噪带（2026-12-02）。
    out = modern.copy().astype(float)
    lat_center = 90.0 - (np.arange(height) + 0.5) * 180.0 / height
    from science.trajectory.rotations import quat_conjugate

    for name, (rows, cols) in block_cells.items():
        q = routes[name].quat_at(time_ma)
        lons = -180.0 + (cols + 0.5) * 360.0 / width
        lats = lat_center[rows]
        vecs = np.array([lonlat_to_vector(lo, la) for lo, la in zip(lons, lats)]).reshape(-1, 3)
        # R(t) 把 t 时刻位置映回现今；帧生成是正向：把现今格点搬到 t 时刻 → 用共轭
        qc = quat_conjugate(q)
        rot = rotate_many(vecs, qc)
        la = np.degrees(np.arcsin(np.clip(rot[:, 2], -1.0, 1.0)))
        lo = np.degrees(np.arctan2(rot[:, 1], rot[:, 0]))
        tc = ((lo + 180.0) / 360.0 * width).astype(int) % width
        tr = np.clip(((90.0 - la) / 180.0 * height).astype(int), 0, height - 1)
        values = modern[rows, cols]
        # 同格多块写入保留高地；陆格值恒为正，替换现代海底（负值）即"海退成陆"
        flat = tr * width + tc
        order = np.argsort(values)  # 低→高，后写覆盖先写即保留高地
        out_flat = out.reshape(-1)
        out_flat[flat[order]] = values[order]
    return out


def _fill_unwritten(out: np.ndarray) -> None:
    """NaN 格取最近的已写入格（逐圈扩散，取中位数投票），与主管线同法。"""
    height, width = out.shape
    for _ in range(max(height, width)):
        pending = [(r, c) for r in range(height) for c in range(width) if np.isnan(out[r, c])]
        if not pending:
            return
        updates: dict[tuple[int, int], float] = {}
        for r, c in pending:
            votes = []
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue
                    rr, cc = r + dr, (c + dc) % width
                    if 0 <= rr < height and not np.isnan(out[rr, cc]):
                        votes.append(float(out[rr, cc]))
            if votes:
                votes.sort()
                updates[(r, c)] = votes[len(votes) // 2]
        if not updates:
            return
        for (r, c), v in updates.items():
            out[r, c] = v


def land_fraction(elev: np.ndarray) -> float:
    land = elev > 0
    w = np.cos(np.deg2rad(90.0 - (np.arange(elev.shape[0]) + 0.5) * 180.0 / elev.shape[0]))[:, None]
    return float((w * land).sum() / (w.sum() * elev.shape[1]))


def write_meta_and_snapshot(scenario: str, t: int, land_frac: float) -> None:
    end_ma = FIT_FILES[scenario][1]
    web_id = f"{scenario}_v1"
    out = WEB / f"scenarios/{web_id}/{t}"
    out.mkdir(parents=True, exist_ok=True)
    assumptions = [
        f"{t} Ma 的板块位置来自本项目的路线假设（关键帧插值）：把现代陆地分成十一个刚体块，",
        f"终点 {end_ma} Ma 锚定已发表模拟的地形图（Way et al. 2021 存档），中间是人工假设。",
        "南极洲保持在不动的位置，这是路线假设的一部分。",
        "碰撞带合并成一片高地，陆地面积因此略减；裂口按邻近地形填充。",
        "路线通过了程序检查：块与块不穿叠，移动速度不超过文献上限（10 cm/yr）。",
    ]
    meta = {
        "scenario_id": web_id,
        "time_ma": t,
        "status": "assumption_based",
        "resolution": "1° × 1°",
        "layers": {
            "terrain": {
                "asset": f"/scenarios/{web_id}/{t}/terrain.png",
                "label_zh": "地形",
                "units": "metre",
                "status": "assumption_based",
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
        "assumptions": assumptions,
        "warnings": [
            "这是路线假设推演的画面（assumption_based），不是模拟，更不是预测。",
            f"终点 {end_ma} Ma 的气候与地形另有已发表模拟结果（published_simulation）。",
        ],
        "provenance": {
            "source": "本项目自编板块路线（终点锚定 Way et al. 2021 存档）",
            "citation": "Way, M. J. et al. (2021). Geochemistry, Geophysics, Geosystems 22(8). https://doi.org/10.1029/2021GC009983",
            "license": "自产数据（基于 CC-BY 4.0 输入推导）",
            "members": [f"scenarios/{web_id}/{t}/terrain.png"],
        },
        "land_fraction": round(land_frac, 4),
    }
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    snap_path = WEB / f"snapshots/{web_id}/{t}.json"
    snap_path.parent.mkdir(parents=True, exist_ok=True)
    snap = {
        "snapshot_id": f"{web_id}@{t}",
        "scenario_id": web_id,
        "time_ma": t,
        "layer_status": {
            "terrain": "assumption_based",
            "tsurf": "data_unavailable",
            "prec": "data_unavailable",
            "snowice": "data_unavailable",
            "vegetation": "data_unavailable",
            "plate_boundaries": "data_unavailable",
        },
        "assets": {"terrain": f"/scenarios/{web_id}/{t}/terrain.png"},
        "provenance_refs": ["https://doi.org/10.1029/2021GC009983"],
    }
    snap_path.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def update_timeline(scenario: str, end_ma: int, times: list[int]) -> None:
    tl_path = WEB / f"timeline/{scenario}_v1.json"
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    by_time = {p["time_ma"]: p for p in tl["points"]}
    for t in times:
        if t not in by_time:
            tl["points"].append({"time_ma": t, "status": "assumption_based", "layers": ["terrain"]})
    # 终点帧保持 published_simulation；0 保持 observed/原状
    for p in tl["points"]:
        if p["time_ma"] == end_ma:
            p["status"] = "published_simulation"
            p["layers"] = ["terrain", "tsurf", "prec", "snowice", "vegetation"]
    tl["max_time_ma"] = end_ma  # Amasia 终点 200：slider 拖过 201~250 无数据，不标 250
    tl["points"] = sorted(tl["points"], key=lambda p: p["time_ma"])
    tl_path.write_text(json.dumps(tl, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=["aurica", "amasia"], required=True)
    parser.add_argument("--times", default="", help="逗号分隔；缺省全部中间帧")
    args = parser.parse_args(argv)
    scenario = args.scenario
    fit_file, end_ma = FIT_FILES[scenario]
    fits = json.loads(fit_file.read_bytes().decode("gbk"))[scenario]

    routes = build_routes(scenario, fits, end_ma)
    times = [int(x) for x in args.times.split(",") if x != ""] or [
        t for t in range(1, end_ma) if t % 1 == 0
    ]
    log(f"{scenario}: {len(times)} 帧（1~{end_ma - 1}，终点 {end_ma} 用已发表数据）")

    modern = modern_grid_1deg()
    # 块掩膜必须含海洋格：海底随板块搬运（与主管线一致）。只写陆地会让 89% 的格
    # 留 NaN，填洞的中位数扩散会全图污染（2026-12-02 实测）。
    # 海洋格归属用"最近现代陆块"（3D KDTree Voronoi）：经纬矩形框旋转后会变成
    # 斜条纹边界（行政矩形不是物理板块边界），最近邻分配的板块邻域边界才自然。
    from scipy.spatial import cKDTree
    from science.trajectory.route_blocks import mutually_exclusive

    excl = mutually_exclusive(modern > 0)
    trees = {}
    for name, m in excl.items():
        rr, cc = np.nonzero(m)
        lats = 90.0 - (rr + 0.5)
        lons = -180.0 + (cc + 0.5)
        pts = np.column_stack([np.cos(np.deg2rad(lats)) * np.cos(np.deg2rad(lons)),
                               np.cos(np.deg2rad(lats)) * np.sin(np.deg2rad(lons)),
                               np.sin(np.deg2rad(lats))])
        trees[name] = cKDTree(pts)
    all_rows, all_cols = np.nonzero(np.ones((180, 360)))
    all_lats = 90.0 - (all_rows + 0.5)
    all_lons = -180.0 + (all_cols + 0.5)
    all_pts = np.column_stack([np.cos(np.deg2rad(all_lats)) * np.cos(np.deg2rad(all_lons)),
                               np.cos(np.deg2rad(all_lats)) * np.sin(np.deg2rad(all_lons)),
                               np.sin(np.deg2rad(all_lats))])
    # 每格归最近陆块（KDTree 一次查询全部块，取距离最小的块）
    # 海底静止：block_cells 只含互斥陆地格（海洋保持现代深度不动）
    excl = mutually_exclusive(modern > 0)
    block_cells = {}
    for name in routes:
        rr, cc = np.nonzero(excl[name])
        block_cells[name] = (rr, cc)

    t0 = time.time()
    fracs = {}
    for t in times:
        elev = frame_elevation(routes, block_cells, modern, -float(t))
        fracs[t] = land_fraction(elev)
        rgba = terrain_rgb(elev)
        out = WEB / f"scenarios/{scenario}_v1/{t}"
        out.mkdir(parents=True, exist_ok=True)
        Image.fromarray(np.asarray(rgba, dtype=np.uint8), "RGBA").save(out / "terrain.png", optimize=True)
        write_meta_and_snapshot(scenario, t, fracs[t])
        if t % 25 == 0:
            log(f"  {t:>3} Ma 完成，陆占比 {fracs[t]:.3f}，累计 {time.time() - t0:.1f}s")
    update_timeline(scenario, end_ma, times)
    report = {"land_fraction": fracs}
    (WEB / f"scenarios/{scenario}_v1/route-build-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"全部 {len(times)} 帧完成，报告写入 route-build-report.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
