"""把算完的本地模拟气候放到网页上：温度、降水、雪冰（含逐月贴图）和植被。

哪些帧能放：作业清单里所有已经算完的片，不分路线。没算完的帧跳过，网页上那一帧的气候图层保持"无数据"。
- PALEOMAP 路线：E:/Temp/edt/bc/climate_bc/jobs.json（climate_25 这类名字），网页情景 paleomap_v1。
  2026-12-06 按 ADR-015 只算完了 6 片（25、50、75、125、150、250），都放上网；其余时刻不再算。
- 自编路线：E:/Temp/edt/bc/route_climate_bc/jobs.json（route_aurica_25 这类名字），网页情景 aurica_v1。
  用户 2026-12-06 04:20 说只要靠近 250 Ma 的数据：Aurica 只算 175、200、225 三片，更早的几片不算了，
  清单里还在、但没有输出，自然跳过。Amasia 路线按 ADR-015 不做气候，同理跳过。
- 终点片（名字以 _end 结尾）跳过：那一帧默认显示论文的已发表模拟，本地模拟的版本属于"本地模拟"版本。

每一帧写四层（状态都是 internal_simulation），并更新 meta、snapshot、timeline：
tsurf、prec、snowice（各带 12 张逐月贴图）、vegetation。气候分区和由气候推出来的面板数据
（年较差、较现代差值、纬向剖线）在别的脚本里：build_koppen_layer.py、build_panel_derived.py。
这三个脚本用同一个 climate_slices()，看的帧一致。

用法（仓库根目录）：uv run python -m science.pipelines.publish_climate
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from science.climate_reconciliation.run_notes import METHOD_NOTE, RUNS_DIR, balance_note, check_land_mask, read_months
from science.colormap import PRECIPITATION_MM_DAY, SURFACE_AIR_TEMPERATURE_C, ColorRamp

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "datasets/web"

# 作业清单：PALEOMAP 路线的，和自编路线的。清单里的 bcdir 一个是 Windows 路径、一个是 WSL 路径，
# check_land_mask 两种都认。
JOB_FILES = {
    "paleomap_v1": Path("E:/Temp/edt/bc/climate_bc/jobs.json"),
    "routes": Path("E:/Temp/edt/bc/route_climate_bc/jobs.json"),
}
# 中间帧地形的真实状态：PALEOMAP 路线是按已发表的板块路线推演的，自编路线是假设数据。
TERRAIN_STATUS = {"paleomap_v1": "scenario_based"}

SNOWICE_RAMP = ColorRamp(((0.0, (245, 248, 255)), (100.0, (245, 248, 255))))
RAMPS = {"tsurf": SURFACE_AIR_TEMPERATURE_C, "prec": PRECIPITATION_MM_DAY, "snowice": SNOWICE_RAMP}
LEGENDS = {k: v.legend() for k, v in RAMPS.items()}
UNITS = {"tsurf": "C", "prec": "mm/day", "snowice": "%"}
LABELS = {"tsurf": "地表气温", "prec": "降水", "snowice": "雪冰覆盖"}
CLIMATE_LAYERS = ("tsurf", "prec", "snowice", "vegetation")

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

# 2026-12-06 对账重写（docs/science/climate-reconciliation-report.md）：在论文的 Aurica 地形上和论文的模拟比，
# 年平均：全球气温差 0.6 度，降水总量差不多；2000 米以上的高原山地偏暖 10 度上下，降水的逐格分布对不上。
# 以前写的是"本地模拟较论文（ROCKE-3D）系统性偏冷约 2.7 °C"，那个数出自作废的对账（ADR-012），不能再写。
CLIMATE_NOTE = (
    "本地模式和论文里的模拟不是同一个模式，温度、降水会有系统性的差别。"
    "在论文的 Aurica 地形上比过（年平均）：全球平均气温差 0.6 度，降水总量差不多；"
    "2000 米以上的高原和山地偏暖 10 度上下，降水一块干一块湿的分布和论文对不上。"
    "细节见 docs/science/climate-reconciliation-report.md。"
)
VEG_NOTE = (
    "生物群系是由本地模拟的年均温和年降水按 Whittaker（1975）图解的阈值近似推导的示意，"
    "不是植被重建，也不代表真实物种分布。"
)
# 每帧说明里由这个脚本负责的几类。重出一帧时先按开头把旧的清掉（措辞改过好几版），再写当前的。
OWNED_NOTE_PREFIXES = (
    "气候是本地轻量模式", "本地模拟较论文", "本地模式和论文里的模拟",
    "太阳常数按 Gough 公式内插", "平衡情况：", "生物群系是由本地模拟的年均温",
)


def log(message: str) -> None:
    print(message, flush=True)


def climate_slices(job_files: dict[str, Path] | None = None) -> list[tuple[str, int, str, dict]]:
    """所有可能有本地气候的帧：(网页情景 id, 时间, 作业名, 作业清单里的那一项)。

    没算完的帧也在里面，调用方看模拟输出在不在。终点片不在里面。
    job_files 平时用默认的两份作业清单；测试里可以换成临时文件。
    """
    out: list[tuple[str, int, str, dict]] = []
    for group, job_file in (JOB_FILES if job_files is None else job_files).items():
        if not job_file.exists():
            continue
        for job in json.loads(job_file.read_text(encoding="utf-8")):
            name = job["name"]
            if name.endswith("_end"):
                continue
            # climate_25 → paleomap_v1；route_aurica_25 → aurica_v1
            web_id = "paleomap_v1" if group == "paleomap_v1" else name.split("_")[1] + "_v1"
            out.append((web_id, int(job["time_ma"]), name, job))
    return out


def read_fields(nc_path: Path) -> dict:
    """读一片输出。逐月场排成日历顺序（下标 0 是 1 月）：模式文件里第 1 个月其实是 3 月，
    2026-12-05 之前直接按文件顺序贴成"1 月"，季节动画错了两个月。"""
    import netCDF4

    ds = netCDF4.Dataset(nc_path)
    tas_m = read_months(ds, "tas") - 273.15
    pr_m = read_months(ds, "pr")
    sic_m = read_months(ds, "sic")
    snd_m = read_months(ds, "snd")
    lsm = read_months(ds, "lsm")
    lat = np.asarray(ds.variables["lat"][:], dtype=float)
    ds.close()
    if lsm.ndim == 3:
        lsm = lsm[0]
    frozen_m = ((sic_m > 0.15) | (snd_m > 0)).astype(float) * 100.0
    return {
        "tas_m": tas_m, "pr_m": pr_m * 86400.0 * 1000.0, "frozen_m": frozen_m,
        "land": lsm > 0.5, "lat": lat,
    }


def to_web(field: np.ndarray) -> np.ndarray:
    """T21 的 32×64 → 网页贴图 160×320（每格重复成 5×5 个像素）。"""
    return np.repeat(np.repeat(field, 180 // field.shape[0], axis=0), 360 // field.shape[1], axis=1)


def global_mean(field: np.ndarray, lat: np.ndarray) -> float:
    """面积加权的全球平均，在模式自己的网格上算：权重是各纬度的余弦，铺满每一列。

    不要在贴图上算：贴图把 32 行拉满到南北 90 度，行所在的实际纬度和贴图的纬度对不上，
    极地那些行的权重会被算小，全球平均偏高。2026-12-06 实测差 0.4 度（10.67 度算成 11.07 度）。
    和 qa_runs 用同一个算法，网页上写的数才和检查打印的数对得上。
    """
    w = np.cos(np.deg2rad(np.asarray(lat, dtype=float)))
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
    from science.pipelines.build_vegetation import whittaker

    grid = whittaker(mat, map_mm, land)
    colors = np.array([b[2] for b in BIOMES], dtype=np.uint8)
    rgba = np.zeros(grid.shape + (4,), dtype=np.uint8)
    rgba[..., 0:3] = colors[grid - 1]
    rgba[..., 3] = np.where(grid > 0, 255, 0)
    Image.fromarray(rgba, "RGBA").save(out_dir / "vegetation.png", optimize=True)


def update_meta_snapshot_timeline(web_id: str, t: int, gms: dict, flux: float, nc: Path) -> None:
    """把四层气候写进这一帧的 meta、snapshot 和情景的 timeline。其它图层原样保留。"""
    meta_path = WEB / f"scenarios/{web_id}/{t}/meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    veg_legend = [{"value": i + 1, "color": list(color), "name_zh": zh} for i, (_key, zh, color) in enumerate(BIOMES)]
    for name in ("tsurf", "prec", "snowice"):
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
    assumptions = [a for a in meta.get("assumptions", []) if not a.startswith(OWNED_NOTE_PREFIXES)]
    for note in [
        METHOD_NOTE + "不是论文的模拟结果。",
        f"太阳常数按 Gough 公式内插：{t} Ma 用 {flux:.1f} W/m²。CO2 285.2 ppmv，日长 24.5 小时。",
        CLIMATE_NOTE,
        balance_note(nc),
        VEG_NOTE,
    ]:
        if note and note not in assumptions:
            assumptions.append(note)
    meta["assumptions"] = assumptions
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    snap_path = WEB / f"snapshots/{web_id}/{t}.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    for name in CLIMATE_LAYERS:
        snap["layer_status"][name] = "internal_simulation"
        snap.setdefault("assets", {})[name] = f"/scenarios/{web_id}/climate/{t}/{name}.png"
    snap_path.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    tl_path = WEB / f"timeline/{web_id}.json"
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    for p in tl["points"]:
        if p["time_ma"] == t:
            for name in CLIMATE_LAYERS:
                if name not in p["layers"]:
                    p["layers"].append(name)
            # point.status 还是这一帧的主状态；每层的真实状态写在 layer_status 里，
            # 不写的话泳道图上气候点的悬停会错标（ui-dev 2026-11-30 上报）。
            ls = p.setdefault("layer_status", {})
            ls.setdefault("terrain", TERRAIN_STATUS.get(web_id, "assumption_based"))
            for name in CLIMATE_LAYERS:
                ls[name] = "internal_simulation"
    tl_path.write_text(json.dumps(tl, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    done = []
    for web_id, t, name, job in climate_slices():
        nc = RUNS_DIR / name / "output" / f"recon_{name}.nc"
        meta_path = WEB / f"scenarios/{web_id}/{t}/meta.json"
        if not nc.exists() or not meta_path.exists():
            log(f"[跳过] {name}：模拟输出或网页上这一帧的 meta.json 还没有")
            continue
        land_cells = check_land_mask(nc, job)  # 输出的海陆掩膜和这片该用的地形文件逐格对不上就停
        log(f"{name}：模拟里的陆地格 {land_cells} 个，和这片该用的地形文件对得上")
        fields = read_fields(nc)
        out_dir = WEB / f"scenarios/{web_id}/climate/{t}"
        out_dir.mkdir(parents=True, exist_ok=True)
        gms = {}
        for key, layer in (("tas_m", "tsurf"), ("pr_m", "prec"), ("frozen_m", "snowice")):
            annual = fields[key].mean(axis=0)
            write_layer(out_dir, layer, to_web(annual))
            gms[f"gm_{layer}"] = round(global_mean(annual, fields["lat"]), 4)
            for m in range(12):
                write_layer(out_dir, f"{layer}_m{m + 1:02d}", to_web(fields[key][m]))
        # 植被（年均温和年降水）
        map_mm = fields["pr_m"].mean(axis=0) * 360.0  # 模式日历每月 30 天
        write_vegetation(out_dir, fields["tas_m"].mean(axis=0), map_mm, fields["land"])
        update_meta_snapshot_timeline(web_id, t, gms, float(job["flux"]), nc)
        done.append(f"{web_id}@{t}")
        log(f"{name}: 均温 {gms['gm_tsurf']:.1f}°C，降水 {gms['gm_prec']:.2f} mm/d，雪冰 {gms['gm_snowice']:.1f}%")
    log(f"放上网页的帧（{len(done)}）：{'、'.join(done) if done else '没有'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
