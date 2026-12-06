"""中间气候生产：给 paleomap_v1 的 25~250 Ma（每 25 Ma）算本地模拟气候。

对账试验（docs/science/climate-reconciliation-report.md）通过后，按 ADR-009
的流程，把 paleomap_v1 每个时间点的大陆位置喂给 ExoPlaSim，产出 tsurf/prec/
snowice 三个气候图层，状态标 internal_simulation（用户已批准带偏冷注记上线）。

三个阶段：

**2026-12-06（ADR-015，用户的决定）：PALEOMAP 路线不再做本地模拟的气候。** `--prepare` 还在用
（生成边界条件，核对脚本 verify_bc 要对这 10 片）；`--collect` 停用了，运行会直接停：
已经算完的几片留在 runs_final，不放上网页。下面第 3 步的流程留作记录。

1. prepare（Windows 仓库 venv）：
       uv run python -m science.climate_reconciliation.build_intermediate_climate --prepare
   重算 paleomap 高程（复用 build_paleomap_frames 的板块搬运管线），转 T21 sra，
   写作业清单 jobs.json 到输出目录。

2. 跑模型（WSL Ubuntu-22.04，用户 exo）：
       ~/exoplasim-test/venv/bin/python science/climate_reconciliation/run_climate_jobs.py \
           --jobs <jobs.json> --outroot ~/climate_runs
   每个时间点：二氧化碳从高值逐步降到 285 ppmv，最后 30 年平衡、取末 10 年平均。

3. collect（Windows 仓库 venv）：
       uv run python -m science.climate_reconciliation.build_intermediate_climate --collect \
           --sim-dir E:/Temp/edt/bc/climate_runs
   把 ExoPlaSim 输出转成网页贴图（360×180，最近邻放大），更新 paleomap_v1 的
   meta/snapshot/timeline。

边界条件：CO2 285.2 ppmv（与对账一致）、日长 24.5 h、太阳常数按 Gough 公式
S(t)=1360.67/(1-0.4·t/4700)（t 单位 Ma；250 Ma ≈ 1390 W/m²，与论文 1391~1396
的量级一致）。
"""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

from science.climate_reconciliation.make_bc import (
    T21_LAT_DEFAULT,
    convert_fields,
    write_sra,
)

from science.climate_reconciliation.run_notes import METHOD_NOTE, RUNS_DIR, balance_note, check_land_mask, read_months
REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "datasets/web"
SCENARIO_ID = "paleomap_v1"
CLIMATE_TIMES = list(range(25, 251, 25))  # 25..250 共 10 点（0 Ma 是观测的现代，不模拟）

CO2_PPMV = 285.2
ROTATION_DAYS = 24.5 / 24.0
DEFAULT_PREPARE_OUT = Path("E:/Temp/edt/bc/climate_bc")
DEFAULT_SIM_DIR = RUNS_DIR

CLIMATE_NOTE = (
    "本地模拟较论文（ROCKE-3D）系统性偏冷约 2.7 °C（本地模型没有甲烷/氧化亚氮温室，"
    "海洋只有混合层）；情景之间的相对差异与论文一致（Amasia 比现代暖的幅度复现到 0.1 °C 内）。"
    "对账细节见 docs/science/climate-reconciliation-report.md。"
)


def solar_constant(time_ma: float) -> float:
    """Gough (1981) 太阳光度演化的线性近似。"""
    return 1360.67 / (1.0 - 0.4 * time_ma / 4700.0)


# ---------- prepare ----------


def prepare(outdir: Path) -> None:
    """重算 paleomap 高程并生成每时间点的 sra + jobs.json。"""
    from science.trajectory.frames import frame_elevation
    from science.trajectory.plates import (
        PlateLookupGrid,
        PlatePolygons,
        load_rotation_model,
        load_terrane_polygons,
    )
    from science.pipelines.build_paleomap_frames import (
        _fill_land_aware,
        modern_grid_1deg,
    )

    outdir.mkdir(parents=True, exist_ok=True)

    print("加载板块路线与多边形…", flush=True)
    z = zipfile.ZipFile(REPO / "datasets/raw/gplates_2.5_geodata/gplates_2.5.0_geodata.zip")
    polys = load_terrane_polygons(z)
    model = load_rotation_model(z)
    print("现代地形 1° 网格…", flush=True)
    modern = modern_grid_1deg()
    raw_grid = PlateLookupGrid.build(PlatePolygons(polys), width=360, height=180, fill=False).grid
    lookup = PlateLookupGrid(360, 180, _fill_land_aware(raw_grid, modern, 360, 180))
    src_lat = 90.0 - (np.arange(180) + 0.5)  # 行 0 最北
    src_lon = -180.0 + (np.arange(360) + 0.5)

    jobs = []
    for t in CLIMATE_TIMES:
        elev = frame_elevation(model, lookup, modern, -float(t))
        land = (elev > 0).astype(float)
        elev_pos = np.maximum(elev, 0.0)
        land_frac, topo = convert_fields(land, elev_pos, src_lat, src_lon, T21_LAT_DEFAULT)
        d = outdir / f"{t}"
        d.mkdir(parents=True, exist_ok=True)
        write_sra(d / f"climate_{t}_surf_0172.sra", 172, land_frac)
        write_sra(d / f"climate_{t}_surf_0129.sra", 129, topo)
        land_pct = float((np.cos(np.deg2rad(src_lat))[:, None] * land).sum() / (np.cos(np.deg2rad(src_lat)).sum() * 360) * 100)
        jobs.append({
            "name": f"climate_{t}",
            "time_ma": t,
            "flux": round(solar_constant(t), 2),
            "land_pct": round(land_pct, 1),
            "bcdir": str(d).replace("\\", "/"),
        })
        print(f"{t:>3} Ma：陆占比 {land_pct:.1f}%，太阳常数 {jobs[-1]['flux']:.1f} W/m²", flush=True)

    (outdir / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"作业清单已写 {outdir / 'jobs.json'}（{len(jobs)} 个时间点）")


# ---------- collect ----------


def read_sim_output(nc_path: Path) -> dict:
    """读 ExoPlaSim 输出，返回网页需要的三个场（年平均）。"""
    import netCDF4

    ds = netCDF4.Dataset(nc_path)
    # 逐月场排成日历顺序（下标 0 是 1 月）：模式文件里第 1 个月其实是 3 月，
    # 2026-12-05 之前直接按文件顺序贴成"1 月"，季节动画错了两个月。
    tas_m = read_months(ds, "tas")  # (12,32,64) K，月气候态
    pr_m = read_months(ds, "pr")  # m/s
    sic_m = read_months(ds, "sic")
    snd_m = read_months(ds, "snd")
    lat = np.asarray(ds.variables["lat"][:], dtype=float)
    ds.close()

    frozen_m = ((sic_m > 0.15) | (snd_m > 0)).astype(float) * 100.0  # (12,32,64)
    frozen = frozen_m.mean(axis=0)  # 年平均 (32,64)
    return {
        "tsurf": tas_m.mean(axis=0) - 273.15,  # C，年平均
        "prec": pr_m.mean(axis=0) * 86400.0 * 1000.0,  # mm/day
        "snowice": frozen,  # %
        "lat": lat,
        # 逐月（0=1 月…11=12 月，PlaSim 360 天日历每月 30 天）
        "tsurf_monthly": tas_m - 273.15,
        "prec_monthly": pr_m * 86400.0 * 1000.0,
        "snowice_monthly": frozen_m,
    }


def to_web_grid(field: np.ndarray) -> np.ndarray:
    """T21 32×64 → 网页贴图 360×180（最近邻；180/32 和 360/64 都是 5.625，均匀）。"""
    return np.repeat(np.repeat(field, 180 // 32, axis=0), 360 // 64, axis=1)


from science.colormap import (
    PRECIPITATION_MM_DAY,
    SURFACE_AIR_TEMPERATURE_C,
    ColorRamp,
)

# 雪冰：白色不透明度=覆盖比例（0 全透明），与论文 snowicefr 语义对齐。
SNOWICE_RAMP = ColorRamp(((0.0, (245, 248, 255)), (100.0, (245, 248, 255))))

RAMPS = {
    "tsurf": SURFACE_AIR_TEMPERATURE_C,
    "prec": PRECIPITATION_MM_DAY,
    "snowice": SNOWICE_RAMP,
}
LEGENDS = {k: v.legend() for k, v in RAMPS.items()}
UNITS = {"tsurf": "C", "prec": "mm/day", "snowice": "%"}
LABELS = {"tsurf": "地表气温", "prec": "降水", "snowice": "雪冰覆盖"}


def global_mean(field: np.ndarray) -> float:
    """面积加权全球平均（注意分母要乘列数——这是本管线第三次踩的坑）。"""
    lat = 90.0 - (np.arange(field.shape[0]) + 0.5) * 180.0 / field.shape[0]
    w = np.cos(np.deg2rad(lat))
    return float((field * w[:, None]).sum() / (w.sum() * field.shape[1]))


def write_layer_png(out_dir: Path, name: str, field: np.ndarray) -> None:
    """把场按色带铺成贴图。snowice 的覆盖比例直接编进 alpha 通道。

    name 形如 tsurf / tsurf_m07：色带按去掉 _mNN 后缀的图层名取。
    """
    base = name.split("_m")[0]
    if base == "snowice":
        rgba = np.zeros(field.shape + (4,), dtype=np.uint8)
        rgba[..., 0:3] = 245, 248, 255
        rgba[..., 3] = np.clip(field, 0, 100) * 255 / 100
    else:
        rgba = RAMPS[base](field)
    Image.fromarray(rgba, "RGBA").save(out_dir / f"{name}.png", optimize=True)


def update_meta_and_timeline(job: dict, nc: Path) -> None:
    """把气候图层并进 paleomap_v1 对应帧的 meta/snapshot，并更新 timeline。"""
    t = job["time_ma"]

    # 1. 帧级 meta.json：layers 增加三个气候图层
    meta_path = WEB / f"scenarios/{SCENARIO_ID}/{t}/meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    for name in ["tsurf", "prec", "snowice"]:
        meta["layers"][name] = {
            # 站内逻辑路径（与 snapshot.assets 一致）。此前写成相对路径
            # "climate/<t>/x.png"，按 meta 目录解析会指向不存在的位置
            #（2026-12-01 ui-dev 上报）。
            "asset": f"/scenarios/{SCENARIO_ID}/climate/{t}/{name}.png",
            "label_zh": LABELS[name],
            "units": UNITS[name],
            "status": "internal_simulation",
            "legend": LEGENDS[name],
            **({"legend_note": "白色越不透明，雪冰覆盖比例越高；透明表示没有雪冰。"} if name == "snowice" else {}),
            "global_mean": job[f"gm_{name}"],
            # 季节循环：逐月贴图 climate/<t>/<name>_m01..m12.png（1~12 月），
            # ann 是年平均（asset 字段）。PlaSim 360 天日历每月 30 天。
            "months": list(range(1, 13)),
        }
    # 先清掉以前版本写进去的同类说明（措辞改过），再写当前的
    assumptions = [a for a in meta.get("assumptions", []) if not a.startswith(("气候是本地轻量模式", "平衡情况："))]
    extra = [
        METHOD_NOTE + "不是论文的模拟结果。",
        f"太阳常数按 Gough 公式内插：{t} Ma 用 {job['flux']:.1f} W/m²。CO2 285.2 ppmv，日长 24.5 小时，与论文一致。",
        CLIMATE_NOTE,
        balance_note(nc),
    ]
    for line in extra:
        if line not in assumptions:
            assumptions.append(line)
    meta["assumptions"] = assumptions
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # 2. snapshot.json：layer_status 与 assets 增加气候
    snap_path = WEB / f"snapshots/{SCENARIO_ID}/{t}.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    for name in ["tsurf", "prec", "snowice"]:
        snap["layer_status"][name] = "internal_simulation"
        snap["assets"][name] = f"/scenarios/{SCENARIO_ID}/climate/{t}/{name}.png"
    snap_path.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # 3. timeline.json：对应点的 layers 补齐（去重），并写每层真实状态。
    #    point.status 仍是整体主状态（scenario_based）；不写 layer_status 的话，
    #    泳道图上气候点的悬停会错标成"情景重建"（ui-dev 2026-11-30 上报）。
    tl_path = WEB / f"timeline/{SCENARIO_ID}.json"
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    for p in tl["points"]:
        if p["time_ma"] == t:
            for name in ["tsurf", "prec", "snowice"]:
                if name not in p["layers"]:
                    p["layers"].append(name)
            ls = p.setdefault("layer_status", {})
            ls.setdefault("terrain", "scenario_based")
            for name in ["tsurf", "prec", "snowice"]:
                ls[name] = "internal_simulation"
    tl_path.write_text(json.dumps(tl, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def collect(sim_dir: Path) -> None:
    """读 WSL 拷出的模拟输出，生成贴图与 meta 更新。"""
    jobs = json.loads((DEFAULT_PREPARE_OUT / "jobs.json").read_text(encoding="utf-8"))
    for job in jobs:
        t = job["time_ma"]
        nc = sim_dir / job["name"] / "output" / f"recon_{job['name']}.nc"
        if not nc.exists():
            nc = sim_dir / job["name"] / "output" / f"climate_{t}.nc"
        if not nc.exists():
            print(f"[跳过] {t} Ma：没有 {nc}")
            continue
        land_cells = check_land_mask(nc, job)  # 对不上地形文件就直接停
        print(f"{t} Ma：模拟里的陆地格 {land_cells} 个，和这片该用的地形文件对得上")
        fields = read_sim_output(nc)
        out_dir = WEB / f"scenarios/{SCENARIO_ID}/climate/{t}"
        out_dir.mkdir(parents=True, exist_ok=True)
        for name in ["tsurf", "prec", "snowice"]:
            web_field = to_web_grid(fields[name])
            write_layer_png(out_dir, name, web_field)
            job[f"gm_{name}"] = round(global_mean(web_field), 4)
            # 逐月贴图（季节循环）：m01..m12，年平均 ann 沿用 <layer>.png。
            for m in range(12):
                write_layer_png(out_dir, f"{name}_m{m + 1:02d}", to_web_grid(fields[f"{name}_monthly"][m]))
        update_meta_and_timeline(job, nc)
        print(
            f"{t:>3} Ma 完成：均温 {job['gm_tsurf']:.1f}°C，降水 {job['gm_prec']:.2f} mm/d，"
            f"雪冰 {job['gm_snowice']:.1f}%，逐月 12 张 × 3 层",
            flush=True,
        )
    print("collect 完成")


def main(argv: list[str] | None = None) -> int:
    # Windows 控制台默认 GBK，打不出 ² 等字符（2026-11-30 实测崩溃）。
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--prepare-out", default=str(DEFAULT_PREPARE_OUT))
    parser.add_argument("--sim-dir", default=str(DEFAULT_SIM_DIR))
    args = parser.parse_args(argv)
    if args.prepare:
        prepare(Path(args.prepare_out))
    if args.collect:
        raise SystemExit(
            "ADR-015（2026-12-06）：PALEOMAP 路线不再做本地模拟的气候，collect 已停用。"
            "已经算完的片留在 runs_final，不放上网页。"
        )
        collect(Path(args.sim_dir))  # noqa: B012 — 留作记录，上面已经停了
    if not args.prepare and not args.collect:
        parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
