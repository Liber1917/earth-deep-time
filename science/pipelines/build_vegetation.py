"""植被/生物群系图层：本地模拟气候 → Whittaker 生物群系映射（示意）。

方法：用自家 ExoPlaSim 输出的逐月地表气温（MAT）与降水（MAP），按 Whittaker
（1975）图解的常用阈值近似分类。这是"气候推导的现代类比"，不是植被重建；
网页标注 internal_simulation，并在 assumptions 里写明近似。

Whittaker 阈值近似（MAT °C / MAP mm·yr⁻¹，先判冷端再判干湿）：
  ice      MAT < -6                    极地冰原
  tundra   MAT <  3                    苔原
  taiga    MAT < 13 且 MAP ≥ 500       北方针叶林
  steppe   MAT < 13 且 MAP <  500      干草原/寒漠
  temperate 干带之外 13≤MAT<18 且 MAP ≥ 1000  温带森林
  woodland 13≤MAT<18 且 MAP <  1000   疏林灌丛
  subtropical desert 18≤MAT<24 且 MAP < 600  亚热带荒漠
  seasonal forest 18≤MAT<24 且 MAP ≥ 600 温带/亚热带季林
  savanna  MAT ≥ 24 且 MAP < 1800      稀树草原
  rainforest MAT ≥ 24 且 MAP ≥ 1800    热带雨林

用法：
    uv run python -m science.pipelines.build_vegetation
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from science.climate_reconciliation.run_notes import RUNS_DIR
REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "datasets/web"
SCENARIO_ID = "paleomap_v1"
CLIMATE_TIMES = list(range(25, 251, 25))
SIM_DIR = RUNS_DIR
# 0 Ma 校验用的现代地球对照片（modern_control.py）。2026-12-05 以前用的是
# modern_ctrl_output 里那份（地形偏北一格、山地被稀释），作废。
MODERN_NC = RUNS_DIR / "modern_ctrl" / "output" / "recon_modern_ctrl.nc"

# 生物群系 id（稳定顺序）、中文名与配色（示意色，参考 Whittaker 图经典配色）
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


def log(msg: str) -> None:
    print(msg, flush=True)


def read_fields(nc_path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """读逐月 tas/pr → (MAT, MAP_mm_per_year, lsm)。"""
    import netCDF4

    ds = netCDF4.Dataset(nc_path)
    tas_m = np.asarray(ds.variables["tas"][:], dtype=float)  # (12,32,64) K
    pr_m = np.asarray(ds.variables["pr"][:], dtype=float)  # m/s
    lsm = np.asarray(ds.variables["lsm"][:], dtype=float)  # 陆地掩膜
    ds.close()
    if lsm.ndim == 3:  # (12,32,64) → 取第一时步
        lsm = lsm[0]
    mat = tas_m.mean(axis=0) - 273.15
    # PlaSim 360 天日历，每月 30 天 → 年降水 = 月平均速率 × 360 天
    map_mm = pr_m.mean(axis=0) * 86400.0 * 1000.0 * 360.0
    return mat, map_mm, (lsm > 0.5)


def whittaker(mat: np.ndarray, map_mm: np.ndarray, land: np.ndarray) -> np.ndarray:
    out = np.zeros(mat.shape, dtype=np.int32)
    idx = lambda name: BIOME_IDS[name]
    cold = land & (mat < 3)
    mid = land & (mat >= 3) & (mat < 13)
    temperate = land & (mat >= 13) & (mat < 18)
    subtrop = land & (mat >= 18) & (mat < 24)
    trop = land & (mat >= 24)
    out[land & (mat < -6)] = idx("ice")
    out[cold & (mat >= -6)] = idx("tundra")
    out[mid & (map_mm >= 500)] = idx("taiga")
    out[mid & (map_mm < 500)] = idx("steppe")
    out[temperate & (map_mm >= 1000)] = idx("temperate_forest")
    out[temperate & (map_mm < 1000)] = idx("woodland")
    out[subtrop & (map_mm < 600)] = idx("subtropical_desert")
    out[subtrop & (map_mm >= 600)] = idx("seasonal_forest")
    out[trop & (map_mm < 1800)] = idx("savanna")
    out[trop & (map_mm >= 1800)] = idx("rainforest")
    return out


def to_web(field: np.ndarray) -> np.ndarray:
    return np.repeat(np.repeat(field, 180 // 32, axis=0), 360 // 64, axis=1)


def render(grid: np.ndarray, out_path: Path) -> None:
    colors = np.array([b[2] for b in BIOMES], dtype=np.uint8)
    rgba = np.zeros(grid.shape + (4,), dtype=np.uint8)
    rgba[..., 0:3] = colors[grid - 1]
    rgba[..., 3] = np.where(grid > 0, 255, 0)
    Image.fromarray(rgba, "RGBA").save(out_path, optimize=True)


VEG_NOTE = (
    "生物群系是由本地模拟的年均温和年降水按 Whittaker（1975）图解的阈值近似推导的示意，"
    "不是植被重建，也不代表真实物种分布。海洋和冰原之外的大类只有 10 种。"
)


def update_meta(t: int, sim_note: str = "") -> None:
    meta_path = WEB / f"scenarios/{SCENARIO_ID}/{t}/meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["layers"]["vegetation"] = {
        "asset": f"/scenarios/paleomap_v1/climate/{t}/vegetation.png",
        "label_zh": "生物群系（示意）",
        "units": None,
        "status": "internal_simulation",
        "legend": [
            {"value": BIOME_IDS[b[0]], "color": list(b[2]), "name_zh": b[1]} for b in BIOMES
        ],
        "legend_note": "海洋为透明；分类阈值见 assumptions。",
    }
    assumptions = meta.get("assumptions", [])
    if VEG_NOTE not in assumptions:
        assumptions.append(VEG_NOTE)
    meta["assumptions"] = assumptions
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # snapshot/timeline 同步
    snap_path = WEB / f"snapshots/{SCENARIO_ID}/{t}.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    snap["layer_status"]["vegetation"] = "internal_simulation"
    snap["assets"]["vegetation"] = f"/scenarios/paleomap_v1/climate/{t}/vegetation.png"
    snap_path.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tl_path = WEB / f"timeline/{SCENARIO_ID}.json"
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    for p in tl["points"]:
        if p["time_ma"] == t:
            if "vegetation" not in p["layers"]:
                p["layers"].append("vegetation")
            p.setdefault("layer_status", {})["vegetation"] = "internal_simulation"
    tl_path.write_text(json.dumps(tl, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main() -> int:
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    for t in CLIMATE_TIMES:
        nc = SIM_DIR / f"climate_{t}" / "output" / f"recon_climate_{t}.nc"
        if not nc.exists():
            log(f"[跳过] {t} Ma")
            continue
        mat, map_mm, land = read_fields(nc)
        grid = whittaker(mat, map_mm, land)
        out_dir = WEB / f"scenarios/paleomap_v1/climate/{t}"
        render(to_web(grid), out_dir / "vegetation.png")
        update_meta(t)
        counts = {BIOMES[i - 1][1]: int((grid == i).sum()) for i in range(1, len(BIOMES) + 1)}
        log(f"{t:>3} Ma 完成：{ {k: v for k, v in counts.items() if v} }")

    # 0 Ma 校验：现代对照模拟 → Whittaker，与 WWF biomes 0.25° 对照主群系占比
    if MODERN_NC.exists():
        mat, map_mm, land = read_fields(MODERN_NC)
        grid = whittaker(mat, map_mm, land)
        w = np.cos(np.deg2rad(90.0 - (np.arange(32) + 0.5) * 180.0 / 32.0))
        frac = {BIOMES[i - 1][1]: round(float((w[:, None] * (grid == i)).sum() / (w.sum() * 64)), 3)
                for i in range(1, len(BIOMES) + 1) if (grid == i).any()}
        log(f"0 Ma 校验（现代对照模拟的 Whittaker 陆地占比）：{frac}")
        Path("E:/Temp/edt/bc/ready/vegetation_modern_check.json").write_text(
            json.dumps({"note": "现代对照模拟 Whittaker 分类面积占比（校验用，不上线）", "frac": frac},
                       ensure_ascii=False, indent=1), encoding="utf-8")
    log("全部完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
