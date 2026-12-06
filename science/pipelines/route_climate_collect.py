"""Aurica 路线中间气候的 collect：模拟输出 → 网页资产。

与 build_intermediate_climate.collect 同构，但目标是 aurica_v1 的中间帧
（路线工程的地形帧），气候四层（tsurf/prec/snowice/vegetation）
标 internal_simulation。逐月贴图一并输出（季节动画）。

2026-12-06 起（ADR-015，用户的决定）气候只给 Aurica 路线做：清单里 Amasia 的片在这里跳过，
不放上网页。

用法（仓库根目录，模拟输出已拷到本机路径）：
    uv run python -m science.pipelines.route_climate_collect
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from science.climate_reconciliation.run_notes import METHOD_NOTE, RUNS_DIR, balance_note, check_land_mask, read_months
REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "datasets/web"
SIM_DIR = RUNS_DIR
JOBS_FILE = Path("E:/Temp/edt/bc/route_climate_bc/jobs.json")

SCEN_OF = {"aurica": "aurica_v1", "amasia": "amasia_v1"}
CLIMATE_TIMES = list(range(25, 226, 25))  # 只有 Aurica 的 9 片（ADR-015）

# 以前写的是"本地模拟较论文（ROCKE-3D）系统性偏冷约 2.7 °C"。那个数出自作废的对账（ADR-012），
# 不能再写在页面上。对账重做之前只交代"有差别"，不写差多少。
CLIMATE_NOTE = (
    "本地模式和论文里的模拟不是同一个模式，温度、降水会有系统性的差别。"
    "对账（和论文的模拟逐项比）的结果见 docs/science/climate-reconciliation-report.md。"
)

from science.colormap import PRECIPITATION_MM_DAY, SURFACE_AIR_TEMPERATURE_C, ColorRamp

SNOWICE_RAMP = ColorRamp(((0.0, (245, 248, 255)), (100.0, (245, 248, 255))))
RAMPS = {"tsurf": SURFACE_AIR_TEMPERATURE_C, "prec": PRECIPITATION_MM_DAY, "snowice": SNOWICE_RAMP}
LEGENDS = {k: v.legend() for k, v in RAMPS.items()}
UNITS = {"tsurf": "C", "prec": "mm/day", "snowice": "%"}
LABELS = {"tsurf": "地表气温", "prec": "降水", "snowice": "雪冰覆盖"}
BIOMES = [
    ("ice", "极地冰原", (240, 249, 254)),
    ("tundra", "苔原", (178, 211, 194)),
    ("taiga", "北方针叶林", (96, 168, 118)),
    ("steppe", "干草原与寒漠", (214, 200, 138)),
    ("temperate_forest", "温带森林", (62, 138, 76)),
    ("woodland", "疏林与灌丛", (186, 162, 92)),
    ("subtropical_desert", "亚热带荒漠", (237, 201, 142)),
    ("seasonal_forest", "季风林", (110, 158, 90)),
    ("savanna", "稀树草原", (219, 209, 118)),
    ("rainforest", "热带雨林", (35, 119, 51)),
]
BIOME_IDS = {b[0]: i + 1 for i, b in enumerate(BIOMES)}
VEG_NOTE = (
    "生物群系是由本地模拟的年均温和年降水按 Whittaker（1975）图解的阈值近似推导的示意，"
    "不是植被重建，也不代表真实物种分布。"
)


def log(msg: str) -> None:
    print(msg, flush=True)


def read_fields(nc_path: Path):
    """读一片输出。逐月场排成日历顺序（下标 0 是 1 月）：模式文件里第 1 个月其实是 3 月，
    2026-12-05 之前直接按文件顺序贴成"1 月"，季节动画错了两个月。"""
    import netCDF4

    ds = netCDF4.Dataset(nc_path)
    tas_m = read_months(ds, "tas") - 273.15
    pr_m = read_months(ds, "pr")
    sic_m = read_months(ds, "sic")
    snd_m = read_months(ds, "snd")
    lsm = read_months(ds, "lsm")
    ds.close()
    if lsm.ndim == 3:
        lsm = lsm[0]
    frozen_m = ((sic_m > 0.15) | (snd_m > 0)).astype(float) * 100.0
    return {
        "tas_m": tas_m, "pr_m": pr_m * 86400.0 * 1000.0, "frozen_m": frozen_m,
        "land": lsm > 0.5,
    }


def to_web(field: np.ndarray) -> np.ndarray:
    return np.repeat(np.repeat(field, 180 // field.shape[0], axis=0), 360 // field.shape[1], axis=1)


def global_mean(field: np.ndarray) -> float:
    lat = 90.0 - (np.arange(field.shape[0]) + 0.5) * 180.0 / field.shape[0]
    w = np.cos(np.deg2rad(lat))
    return float((field * w[:, None]).sum() / (w.sum() * field.shape[1]))


def write_layer(out_dir: Path, name: str, field: np.ndarray) -> None:
    if name.startswith("snowice"):
        rgba = np.zeros(field.shape + (4,), dtype=np.uint8)
        rgba[..., 0:3] = 245, 248, 255
        rgba[..., 3] = np.clip(field, 0, 100) * 255 / 100
    else:
        rgba = RAMPS[name.split("_m")[0]](field)
    Image.fromarray(rgba, "RGBA").save(out_dir / f"{name}.png", optimize=True)


def write_vegetation(out_dir: Path, mat: np.ndarray, map_mm: np.ndarray, land: np.ndarray) -> None:
    from science.pipelines.build_vegetation import whittaker as wk

    grid = wk(mat, map_mm, land)
    colors = np.array([b[2] for b in BIOMES], dtype=np.uint8)
    rgba = np.zeros(grid.shape + (4,), dtype=np.uint8)
    rgba[..., 0:3] = colors[grid - 1]
    rgba[..., 3] = np.where(grid > 0, 255, 0)
    Image.fromarray(rgba, "RGBA").save(out_dir / "vegetation.png", optimize=True)


def update_meta_snapshot_timeline(web_id: str, t: int, gms: dict, flux: float, nc: Path) -> None:
    meta_path = WEB / f"scenarios/{web_id}/{t}/meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    veg_legend = [{"value": BIOME_IDS[b[0]], "color": list(b[2]), "name_zh": b[1]} for b in BIOMES]
    for name in ["tsurf", "prec", "snowice"]:
        meta["layers"][name] = {
            "asset": f"/scenarios/{web_id}/climate/{t}/{name}.png",
            "label_zh": LABELS[name],
            "units": UNITS[name],
            "status": "internal_simulation",
            "legend": LEGENDS[name],
            **({"legend_note": "白色越不透明，雪冰覆盖比例越高；透明表示没有雪冰。"} if name == "snowice" else {}),
            "global_mean": gms[f"gm_{name}"],
            "months": list(range(1, 13)),
        }
    meta["layers"]["vegetation"] = {
        "asset": f"/scenarios/{web_id}/climate/{t}/vegetation.png",
        "label_zh": "生物群系（示意）",
        "units": None,
        "status": "internal_simulation",
        "legend": veg_legend,
        "legend_note": "海洋为透明；分类阈值见 assumptions。",
        "global_mean": None,
    }
    # 先清掉以前版本写进去的同类说明（措辞改过），再写当前的
    assumptions = [a for a in meta.get("assumptions", []) if not a.startswith(("气候是本地轻量模式", "平衡情况："))]
    for note in [
        METHOD_NOTE,
        f"太阳常数按 Gough 公式内插：{t} Ma 用 {flux:.1f} W/m²。CO2 285.2 ppmv，日长 24.5 小时。",
        CLIMATE_NOTE,
        balance_note(nc),
        VEG_NOTE,
    ]:
        if note not in assumptions:
            assumptions.append(note)
    meta["assumptions"] = assumptions
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    snap_path = WEB / f"snapshots/{web_id}/{t}.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    for name in ["tsurf", "prec", "snowice", "vegetation"]:
        snap["layer_status"][name] = "internal_simulation"
        snap["assets"][name] = f"/scenarios/{web_id}/climate/{t}/{name}.png"
    snap_path.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    tl_path = WEB / f"timeline/{web_id}.json"
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    for p in tl["points"]:
        if p["time_ma"] == t:
            for name in ["tsurf", "prec", "snowice", "vegetation"]:
                if name not in p["layers"]:
                    p["layers"].append(name)
            ls = p.setdefault("layer_status", {})
            ls.setdefault("terrain", "assumption_based")
            for name in ["tsurf", "prec", "snowice", "vegetation"]:
                ls[name] = "internal_simulation"
    tl_path.write_text(json.dumps(tl, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main() -> int:
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    jobs = json.loads(JOBS_FILE.read_text(encoding="utf-8"))
    for job in jobs:
        name = job["name"]  # route_aurica_25 等
        scen = name.split("_")[1]
        t = int(name.split("_")[2])
        web_id = SCEN_OF[scen]
        if name.endswith("_end"):
            log(f"[跳过] {name}：终点帧另行处理（要把本地模拟和论文的已发表数据并排放）")
            continue
        if scen != "aurica":
            log(f"[跳过] {name}：ADR-015，{scen} 路线不做气候")
            continue
        nc = SIM_DIR / name / "output" / f"recon_{name}.nc"
        if not nc.exists():
            log(f"[跳过] {name}：没有 {nc}")
            continue
        land_cells = check_land_mask(nc, job)  # 对不上地形文件就直接停
        log(f"{name}：模拟里的陆地格 {land_cells} 个，和这片该用的地形文件对得上")
        fields = read_fields(nc)
        out_dir = WEB / f"scenarios/{web_id}/climate/{t}"
        out_dir.mkdir(parents=True, exist_ok=True)
        gms = {}
        for key, layer in [("tas_m", "tsurf"), ("pr_m", "prec"), ("frozen_m", "snowice")]:
            if layer == "tsurf":
                ann = fields["tas_m"].mean(axis=0)
            elif layer == "prec":
                ann = fields["pr_m"].mean(axis=0)
            else:
                ann = fields["frozen_m"].mean(axis=0)
            web_field = to_web(ann)
            write_layer(out_dir, layer, web_field)
            gms[f"gm_{layer}"] = round(global_mean(web_field), 4)
            for m in range(12):
                write_layer(out_dir, f"{layer}_m{m + 1:02d}", to_web(fields[key][m]))
        # 植被（年均 MAT/MAP）
        mat = fields["tas_m"].mean(axis=0)
        map_mm = fields["pr_m"].mean(axis=0) * 360.0
        write_vegetation(out_dir, mat, map_mm, fields["land"])
        update_meta_snapshot_timeline(web_id, t, gms, job["flux"], nc)
        log(f"{name}: 均温 {gms['gm_tsurf']:.1f}°C，降水 {gms['gm_prec']:.2f} mm/d，雪冰 {gms['gm_snowice']:.1f}%")
    log("route collect 全部完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
