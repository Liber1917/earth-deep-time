"""自编路线（Aurica / Amasia）的 251 帧地形管线。

与 build_paleomap_frames 同构（散射法：每块现代地壳带高程飞到目标格，
同格保留地势高的一方），但板块路线不是 PALEOMAP 文件，而是本文件里
定义的相位关键帧：

- 起点 0 Ma：恒等（现代）。
- 终点：route_fit.py 拟合出来的旋转，对着论文终点的陆地掩膜。
- 中途帧：球面插值（slerp，匀角速度）。Aurica 用两幕相位（太平洋先闭合
  0~-100 Ma，大西洋后闭合 -100~-250 Ma）避免路径穿插；Amasia 匀速。
- 南极洲两情景均锁定恒等（留守现代位置）。
- 每一帧出完以后，把被大陆围住、气候模式又看不见、又不是现代海的水面填成陆地
  （science/trajectory/trapped_water.py，2026-12-12）。只为好看，气候模拟用的地形不变。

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
from science.trajectory.rotations import quat_about_pivot, quat_conjugate, quat_slerp
from science.trajectory.trapped_water import fill_trapped_water, model_cells
from science.pipelines.build_paleomap_frames import modern_grid_1deg

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "datasets/web"
WIDTH, HEIGHT = 360, 180
STEP_DEG = 1.0
LOCKED = "南极洲"  # 保持现今位置的那一块

SIM_DIR = Path("E:/Temp/edt/bc")
FIT_FILES = {
    # 终点拟合来自 route_fit.py v3（2026-12-06：欧洲和亚洲并成一块，拟合里加了重叠代价）。
    # 出地形实际出来的终点，在论文自己的 46×72 网格上和论文超大陆轮廓比，
    # 交并比是 0.73 和 0.79（v2 是 0.74 和 0.83）。
    # v2 把欧洲和亚洲各算一块，终点中间裂开一个海湾，已换掉。
    # 更早的 route_fit_refined_*.json 是对着一张南北翻转过的论文掩膜拟合的，
    # Amasia 整个被照到了南半球，已作废。
    "aurica": (SIM_DIR / "route_fit_v3_aurica.json", 250),
    "amasia": (SIM_DIR / "route_fit_v3_amasia.json", 200),
}

# 按气候收支定下来的名单（ADR-018）：每个时刻要填（哪怕只有一块陆地围着）和要留作水的水面，
# 记的是它们所在 1° 格中心的纬度、经度。
SEAS_FILES = {scenario: REPO / "scenarios" / scenario / "route_seas.json" for scenario in FIT_FILES}
_seas_cache: dict[str, dict] = {}


def seas_for(scenario: str, time_ma: float) -> dict | None:
    """某个时刻的名单：{"fill": [[纬度, 经度], ...], "keep": [...]}。这条路线没有名单、或这个时刻没有条目，返回 None。"""
    if scenario not in _seas_cache:
        path = SEAS_FILES[scenario]
        _seas_cache[scenario] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data = _seas_cache[scenario]
    key = str(int(round(-time_ma)))
    out = {name: data[name][key] for name in ("fill", "keep") if data.get(name, {}).get(key)}
    return out or None


def load_fits(path: Path) -> dict:
    """读拟合结果。早期文件是 Windows 默认编码（GBK），新文件是 UTF-8，两种都认。"""
    raw = path.read_bytes()
    for enc in ("utf-8", "gbk"):
        try:
            return json.loads(raw.decode(enc))
        except UnicodeDecodeError:
            continue
    raise ValueError(f"读不了 {path}：既不是 UTF-8 也不是 GBK")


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
    """每块的路线：从恒等到"把终点位置转回现今"的旋转，全程匀速。

    fits 里每块的值可以写成字典（pivot_lat、pivot_lon、angle_deg，可带 locked），
    也可以写成列表 [极点纬度, 极点经度, 角度]（route_fit.py 的写法）。
    """
    routes: dict[str, QuatRoute] = {}
    for name, f in fits.items():
        pivot = (f["pivot_lat"], f["pivot_lon"], f["angle_deg"]) if isinstance(f, dict) else f
        if (isinstance(f, dict) and f.get("locked")) or name == "南极洲":
            q_end = quat_about_pivot(0.0, 0.0, 0.0)
            routes[name] = QuatRoute(name, [(0, q_end), (-float(end_ma), q_end)])
            continue
        # 拟合求出的旋转（极点、角度）把"现代位置"转到"终点位置"。关键帧存的是反过来
        # 的那个（把终点位置转回现代），回查时直接用它转目标格。2026-12-05 之前存反了，
        # 大陆被转到了镜像位置，终点和论文轮廓的重合度只有 0.11。
        q_end = quat_conjugate(quat_about_pivot(float(pivot[0]), float(pivot[1]), float(pivot[2])))
        # 全程匀速（两帧关键帧）：聚拢观感最平滑。两幕相位版（太平洋先闭）会让
        # 中段 125 Ma 只走 ~17%，评审观感"大陆没动"；穿插由散射的碰撞合并规则
        # 处理（2026-12-02 权衡后选匀速）。
        routes[name] = QuatRoute(name, [(0, quat_about_pivot(0, 0, 0)), (-float(end_ma), q_end)])
    return routes


def check_same_blocks(routes: dict[str, QuatRoute], owner_code: dict[str, int]) -> None:
    """路线里的块和归属表里的块必须是同一套。

    少一块不会报错：那一块没有路线，回查时永远轮不到它，它的陆地从第一帧起原地消失，画面看着还正常。
    2026-12-06 分块换成 rigid_blocks（欧洲和亚洲并成一块）时加了这道检查。
    """
    if set(routes) != set(owner_code):
        raise ValueError(f"路线里的块 {sorted(routes)} 和归属表里的块 {sorted(owner_code)} 不是同一套")


def block_owner_table(modern: np.ndarray) -> tuple[dict[str, int], np.ndarray]:
    """现代地球上每一格归哪一块：陆地归它所在的刚体块，海洋归离它最近的陆块。

    返回（块名 → 编号，编号表）。编号表形状 (180, 360)。
    """
    from scipy.spatial import cKDTree

    from science.trajectory.route_blocks import rigid_blocks

    excl = rigid_blocks(modern > 0)
    owner_code = {name: k for k, name in enumerate(excl, start=1)}
    table = np.zeros((HEIGHT, WIDTH), dtype=np.int16)
    trees = []
    for name, k in owner_code.items():
        rr, cc = np.nonzero(excl[name])
        table[rr, cc] = k
        trees.append(cKDTree(cell_vectors(rr, cc)))
    rr, cc = np.nonzero(table == 0)
    pts = cell_vectors(rr, cc)
    nearest = np.column_stack([tree.query(pts, k=1)[0] for tree in trees]).argmin(axis=1)
    table[rr, cc] = nearest + 1
    return owner_code, table


def back_rotators(routes: dict[str, QuatRoute], owner_code: dict[str, int], time_ma: float) -> dict[int, object]:
    """每个块一个函数：把这一帧里的一些点（纬度数组、经度数组，单位度）按这块的旋转转回现今。

    给 trapped_water 判断"一片水面是不是现代的海"用。
    """
    def make(q: np.ndarray):
        def rotate(lat_deg: np.ndarray, lon_deg: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            p, r = np.deg2rad(lat_deg), np.deg2rad(lon_deg)
            back = rotate_many(np.column_stack([np.cos(p) * np.cos(r), np.cos(p) * np.sin(r), np.sin(p)]), q)
            return (np.degrees(np.arcsin(np.clip(back[:, 2], -1.0, 1.0))),
                    np.degrees(np.arctan2(back[:, 1], back[:, 0])))
        return rotate
    return {owner_code[name]: make(route.quat_at(time_ma)) for name, route in routes.items()}


def cell_vectors(rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
    """1° 格心 → 单位向量。"""
    lats = np.deg2rad(90.0 - (rows + 0.5))
    lons = np.deg2rad(-180.0 + (cols + 0.5))
    return np.column_stack([np.cos(lats) * np.cos(lons), np.cos(lats) * np.sin(lons), np.sin(lats)])


def frame_elevation(routes: dict[str, QuatRoute], owner_code: dict[str, int], owner_table: np.ndarray,
                    modern: np.ndarray, time_ma: float, extra: dict | None = None) -> np.ndarray:
    """回查法生成一帧地形：只有大陆跟着板块走，海底不跟着走。

    对每个目标格，用每一块的旋转把它转回现代：落在哪一块的陆地上，就把那块陆地
    的高程搬过来。多块陆地同时落到同一格（碰撞）保留地势高的一方。

    海洋分两种：目标位置上现在就是海的地方，沿用那儿的现代海底地形（大陆架、洋中脊
    留在原地，不跟着板块转）；现在是大陆、而这帧没有大陆的地方（大陆搬走后的原地）
    是"新海底"，给统一的深海值（见 _fill_gaps）。这样 0 Ma 和现代地图完全连续。

    最后一步（2026-12-12）：被大陆围住、气候模式又看不见、又不是现代海的水面填成陆地
    （trapped_water）。只动模式陆地格里的水，每个模式格陆地的平均高程不变，所以气候模拟
    读进去的地形和以前一样。0 Ma 一片都不填。

    extra：这个时刻按气候收支定下来的名单（seas_for，ADR-018）。不给就不按名单加减。
    名单只让模式看不见的水面多填或少填几片，气候模拟读进去的地形照样不变。

    2026-12-05 修过的三个错，都记在这里：
    - "海底静止"写法以现代地形为底、只把陆地写到新位置，忘了把原地清成海洋，
      中间帧里今天的大陆原封不动，陆占比从 29% 涨到 41%。
    - 关键帧存了拟合旋转的反方向，大陆被转到镜像位置。
    - 让海底跟着板块走，洋中脊和大陆架被拉成一条条浅色长条。
    """
    check_same_blocks(routes, owner_code)
    height, width = modern.shape
    rr, cc = np.nonzero(np.ones((height, width)))
    target_vecs = cell_vectors(rr, cc)
    flat_modern = modern.ravel()
    flat_owner = owner_table.ravel()
    best = np.full(rr.size, -np.inf)
    land_value = np.full(rr.size, np.nan)
    origin = np.zeros(rr.size, dtype=np.int16)  # 陆地格：是哪一块搬来的
    for name, route in routes.items():
        q = route.quat_at(time_ma)  # 把 t 时刻的位置转回现今
        back = rotate_many(target_vecs, q)
        la = np.degrees(np.arcsin(np.clip(back[:, 2], -1.0, 1.0)))
        lo = np.degrees(np.arctan2(back[:, 1], back[:, 0]))
        src_r = np.clip(((90.0 - la) * height / 180.0).astype(int), 0, height - 1)
        src_c = ((lo + 180.0) * width / 360.0).astype(int) % width
        src = src_r * width + src_c
        value = flat_modern[src]
        take = (flat_owner[src] == owner_code[name]) & (value > 0) & (value > best)
        best[take] = value[take]
        land_value[take] = value[take]
        origin[take] = owner_code[name]
    land_value = land_value.reshape(height, width)
    out = np.where(np.isnan(land_value) & (modern < 0), modern, land_value)
    _fill_gaps(out)
    return fill_trapped_water(out, origin.reshape(height, width), back_rotators(routes, owner_code, time_ma), modern,
                              owner_table, STEP_DEG, locked_codes=(owner_code[LOCKED],), extra=extra)


def model_land_cells(elev: np.ndarray) -> np.ndarray:
    """1° 网格的一帧 → 气候模式（T21）里哪些格是陆地（2048 个的一维数组）。

    和 make_bc.convert_fields 是同一个规则（一个模式格里陆地过半就是陆地格），气候模式的边界条件
    就是这样从 1° 网格算出来的。0.1° 的地形（route_fine_terrain）判断"模式看不见的水面"也用它。
    """
    return model_cells(elev, STEP_DEG)[1]


DEEP_OCEAN_M = -4000.0  # 四周都不是海洋的缝，最后给一个深海值


def _fill_gaps(out: np.ndarray) -> None:
    """大陆搬走后露出的"新海底"给一个统一的深海值。

    2026-12-05 试过两种"由邻居推出来"的填法，都出问题：
    - 用所有邻居的平均高度：邻居里有高原时平均值是正的，缝里长出假陆地，陆占比从 29% 涨到 32%。
    - 只用相邻海洋的平均深度、逐圈向外推：极点那一行海底偏浅，浅色一路往下灌，
      北极下方多出一大片浅蓝。
    统一给深海值最干净，也不会无中生有地造出陆地。
    """
    out[np.isnan(out)] = DEEP_OCEAN_M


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
        f"{t} Ma 的大陆位置来自本项目的路线（人工假设）：把现代陆地分成八个刚体块，各块匀速转向终点。",
        "连在一起的大陆算一块，一起移动（欧洲和亚洲是同一块）。",
        f"终点 {end_ma} Ma 的位置对照了已发表模拟的地形图（Way et al. 2021 存档），但只对上了大致轮廓，中间时刻完全是假设。",
        "每块都是刚体：内部不变形，海岸线就是今天大陆的海岸线。",
        "南极洲保持在不动的位置，这是路线假设的一部分。",
        "块与块相遇的地方按碰撞处理：重叠处保留地势高的一侧，陆地面积因此略减。",
        "被大陆围住、又小到气候模式一格都占不满的水面，填成了陆地。气候模拟用的地形没有变。",
        "只有大陆跟着板块走。海底留在原地不动；大陆搬走后空出来的地方按新海底处理，深度取统一的深海值。",
        "各块的移动速度不超过 10 cm/yr。",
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
    """把中间帧并进时间轴。终点那一帧（已发表模拟）保持第一阶段的写法不动。

    注意：tests/integration/test_web_assets.py 以前会在真实目录里重跑第一阶段管线，
    把这里写的时间轴覆盖掉（2026-12-05 已改成在临时目录里跑）。
    """
    tl_path = WEB / f"timeline/{scenario}_v1.json"
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    by_time = {p["time_ma"]: p for p in tl["points"]}
    for t in times:
        if t not in by_time:
            by_time[t] = {"time_ma": t, "status": "assumption_based", "layers": ["terrain"]}
        p = by_time[t]
        p["layers"] = ["terrain"]  # 中间帧目前只有地形；气候层重算完成后由收尾脚本补上
        p["layer_status"] = {"terrain": "assumption_based", "tsurf": "data_unavailable",
                             "prec": "data_unavailable", "snowice": "data_unavailable",
                             "vegetation": "data_unavailable"}
    tl["max_time_ma"] = end_ma  # Amasia 终点 200：slider 拖过 201~250 无数据，不标 250
    tl["points"] = sorted(by_time.values(), key=lambda p: p["time_ma"])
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
    fits = load_fits(fit_file)[scenario]

    routes = build_routes(scenario, fits, end_ma)
    times = [int(x) for x in args.times.split(",") if x != ""] or [
        t for t in range(1, end_ma) if t % 1 == 0
    ]
    log(f"{scenario}: {len(times)} 帧（1~{end_ma - 1}，终点 {end_ma} 用已发表数据）")

    modern = modern_grid_1deg()
    # 每一块在现代地球上的地盘（陆地 + 离它最近的海洋），回查时用来判断归属
    owner_code, owner_table = block_owner_table(modern)

    t0 = time.time()
    fracs = {}
    modern_frac = land_fraction(modern)
    log(f"  现代陆占比 {modern_frac:.3f}（刚体搬运只会让陆地变少或不变，变多就是管线出了错）")
    for t in times:
        elev = frame_elevation(routes, owner_code, owner_table, modern, -float(t), seas_for(scenario, -float(t)))
        fracs[t] = land_fraction(elev)
        if fracs[t] > modern_frac + 0.03:
            raise SystemExit(
                f"{t} Ma 的陆占比 {fracs[t]:.3f} 高于现代的 {modern_frac:.3f}，刚体搬运不可能让陆地变多，停。" )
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
