"""面板增强的推导数据：从已有管线产物推导，不跑新模拟。

产出（datasets/web/derived/ 与 scenarios/<情景>/climate/<t>/）：
1. land_fraction.json      陆占比时间序列（源自 paleomap_v1 build-report.json）
2. plate_velocities.json   每 1 Ma 各板块质心速度矢量（东向/北向，cm/yr）
3. zonal_profile.json      各情景各时间点的纬带平均气温（本地模拟），按情景分开
4. climate/<t>/tsurf_range.png   年较差（最暖月-最冷月地表气温）
5. climate/<t>/tsurf_delta.png   较现代差值（本地模拟口径一致）
另有 compare_sets.json（三情景并排对比的索引）。

第 1、2 项来自 PALEOMAP 的已发表板块模型，只有 paleomap_v1 有。第 3 到 5 项是从本地模拟的气候
算出来的：哪些情景、哪些时刻有，跟着网页上已经放了气候的帧走（publish_climate.climate_slices()，
2026-12-06 之前写死只有 paleomap_v1）。用户的决定是面板上的这类功能跟着 Aurica 走（ADR-015），
PALEOMAP 已经算完的几帧也有。

全部是 internal_simulation / scenario_based 的派生品，前端展示时要带状态标注。

用法（仓库根目录，在 publish_climate 和 build_koppen_layer 之后）：
    uv run python -m science.pipelines.build_panel_derived
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

from science.trajectory.frames import plate_centroids
from science.trajectory.plates import (
    PlateLookupGrid,
    PlatePolygons,
    load_rotation_model,
    load_terrane_polygons,
)
from science.trajectory.rotations import (
    angular_velocity_rad_per_myr,
    lonlat_to_vector,
)

from science.climate_reconciliation.run_notes import RUNS_DIR, read_months
from science.pipelines.publish_climate import climate_slices
REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "datasets/web"
DERIVED = WEB / "derived"
# "现代"的基线是现代地球对照片（modern_control.py），和各时间点同一个模式、同一套做法。
# 2026-12-05 以前用的是 modern_ctrl_output 里那份（地形偏北一格、没有二氧化碳渐降），作废。
MODERN_NC = RUNS_DIR / "modern_ctrl" / "output" / "recon_modern_ctrl.nc"

RANGE_LEGEND = [
    {"value": 0, "color": [247, 247, 247]},
    {"value": 15, "color": [253, 219, 199]},
    {"value": 30, "color": [244, 165, 130]},
    {"value": 45, "color": [178, 24, 43]},
]
RAMP_RANGE = np.array([[247, 247, 247], [253, 219, 199], [244, 165, 130], [178, 24, 43]], dtype=float)
RANGE_STOPS = [0.0, 15.0, 30.0, 45.0]

DELTA_LEGEND = [
    {"value": -20, "color": [33, 102, 172]},
    {"value": -10, "color": [103, 169, 207]},
    {"value": -2, "color": [209, 229, 240]},
    {"value": 0, "color": [247, 247, 247]},
    {"value": 2, "color": [253, 219, 199]},
    {"value": 10, "color": [244, 165, 130]},
    {"value": 20, "color": [178, 24, 43]},
]
DELTA_STOPS = [-20.0, -10.0, -2.0, 0.0, 2.0, 10.0, 20.0]
RAMP_DELTA = np.array([
    [33, 102, 172],
    [103, 169, 207],
    [209, 229, 240],
    [247, 247, 247],
    [253, 219, 199],
    [244, 165, 130],
    [178, 24, 43],
], dtype=float)


def log(msg: str) -> None:
    print(msg, flush=True)


def ramp_png(field: np.ndarray, stops: list[float], colors: np.ndarray, out_path: Path) -> None:
    """按色阶铺 RGBA（线性插值，超界取端点色），与贴图约定一致（色块不平滑）。"""
    v = np.asarray(field, dtype=float)
    rgb = np.stack([np.interp(v, stops, colors[:, i]) for i in range(3)], axis=-1)
    rgba = np.concatenate([np.rint(rgb).astype(np.uint8), np.full(v.shape + (1,), 255, dtype=np.uint8)], axis=-1)
    Image.fromarray(rgba, "RGBA").save(out_path, optimize=True)


def to_web_grid(field: np.ndarray) -> np.ndarray:
    """T21 32×64 → 160×320 的贴图（每格重复成 5×5 个像素；第 j 列就是 -180 度往东的第 j 条带）。"""
    return np.repeat(np.repeat(field, 180 // 32, axis=0), 360 // 64, axis=1)


def modern_grid_1deg() -> np.ndarray:
    from rasterio.enums import Resampling

    import rasterio

    tif = next((REPO / "datasets/raw/etopo_2022_60s_surface").glob("*.tif"))
    with rasterio.open(tif) as rds:
        return np.ma.filled(
            rds.read(1, out_shape=(180, 360), resampling=Resampling.average, masked=True).astype("float64"), 0.0
        )


def build_land_fraction() -> None:
    report = json.loads((WEB / "scenarios/paleomap_v1/build-report.json").read_text(encoding="utf-8"))
    fracs = report["land_fraction"]
    out = {
        "scenario_id": "paleomap_v1",
        "unit": "fraction",
        "note": "面积加权陆地占比（高程>海平面）。碰撞带合并假设使数值略低于现代 29.2%，见主管线假设。",
        "series": [
            {"time_ma": int(t), "land_fraction": v}
            for t, v in sorted(fracs.items(), key=lambda kv: int(kv[0]))
        ],
    }
    DERIVED.mkdir(parents=True, exist_ok=True)
    (DERIVED / "land_fraction.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    log(f"1/5 陆占比序列 {len(out['series'])} 点")


def build_plate_velocities() -> None:
    z = zipfile.ZipFile(REPO / "datasets/raw/gplates_2.5_geodata/gplates_2.5.0_geodata.zip")
    polys = load_terrane_polygons(z)
    model = load_rotation_model(z)
    from science.pipelines.build_paleomap_frames import _fill_land_aware

    modern = modern_grid_1deg()
    raw_grid = PlateLookupGrid.build(PlatePolygons(polys), width=360, height=180, fill=False).grid
    lookup = PlateLookupGrid(360, 180, _fill_land_aware(raw_grid, modern, 360, 180))
    centroids = plate_centroids(lookup)

    frames = []
    for t in range(0, 251):
        tm = -float(t)
        arrows = []
        for plate, (clon, clat) in centroids.items():
            # t 时刻相对 t-1 的角速度（匀角速度插值假设同主管线）
            omega = angular_velocity_rad_per_myr(model.absolute(plate, tm + 1.0), model.absolute(plate, tm), 1.0)
            r = lonlat_to_vector(clon, clat) * 6371.0
            v = np.cross(omega, r)  # km/Myr
            speed_cm_yr = float(np.linalg.norm(v)) * 0.1  # km/Myr → cm/yr（÷10）
            if speed_cm_yr < 2.0:
                continue
            lon_r, lat_r = np.deg2rad(clon), np.deg2rad(clat)
            east = np.array([-np.sin(lon_r), np.cos(lon_r), 0.0])
            north = np.array([-np.sin(lat_r) * np.cos(lon_r), -np.sin(lat_r) * np.sin(lon_r), np.cos(lat_r)])
            ve, vn = float(np.dot(v, east)) * 0.1, float(np.dot(v, north)) * 0.1
            arrows.append({
                "plate": plate,
                "lon": round(clon, 2),
                "lat": round(clat, 2),
                "ve": round(ve, 2),
                "vn": round(vn, 2),
                "speed": round(speed_cm_yr, 2),
            })
        arrows.sort(key=lambda a: -a["speed"])
        frames.append({"time_ma": t, "arrows": arrows[:60]})
    out = {
        "scenario_id": "paleomap_v1",
        "unit": "cm/yr",
        "note": "板块质心速度矢量（PALEOMAP 路线派生）。每帧保留最快的 60 块；速度为相邻 1 Myr 的有限旋转差。",
        "frames": frames,
    }
    (DERIVED / "plate_velocities.json").write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    size = (DERIVED / "plate_velocities.json").stat().st_size / 1e6
    log(f"2/5 板块速度矢量 251 帧（{size:.1f} MB）")


def read_monthly_tas(nc_path: Path) -> tuple[np.ndarray, np.ndarray]:
    """读一片输出的逐月地表气温（12、32、64，摄氏度，下标 0 是 1 月）和模式的纬度。"""
    import netCDF4

    with netCDF4.Dataset(nc_path) as ds:
        tas_m = read_months(ds, "tas") - 273.15
        lat = np.asarray(ds.variables["lat"][:], dtype=float)  # T21 的高斯纬度，不是等间距的
    return tas_m, lat


def read_ann_tas(nc_path: Path) -> np.ndarray:
    return read_monthly_tas(nc_path)[0].mean(axis=0)


def zonal_mean(ann: np.ndarray) -> np.ndarray:
    """纬向平均：同一纬度上各格的权重相同，所以就是对这一行的经度取平均。

    2026-12-06 以前写的是 (ann * w[:, None]).sum(axis=1) / (w.sum() * 64)，分母用错了
    （除的是所有纬度的权重之和，不是这一行的），算出来的剖线明显偏小。tests/unit/test_panel_derived.py 盯着。
    """
    return ann.mean(axis=1)


def frames_with_climate(sim_dir: Path):
    """已经放了本地气候、并且找得到模拟输出的帧：(情景 id, 时间, 输出文件, meta 路径, meta)。
    meta 里还没有地表气温的帧不算，那一帧还没放气候。"""
    for web_id, t, job_name, _job in climate_slices():
        nc = sim_dir / job_name / "output" / f"recon_{job_name}.nc"
        meta_path = WEB / f"scenarios/{web_id}/{t}/meta.json"
        if not nc.exists() or not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if "tsurf" in meta["layers"]:
            yield web_id, t, nc, meta_path, meta


def build_range_and_profile(sim_dir: Path) -> None:
    profiles: dict[str, list] = {}
    for web_id, t, nc, meta_path, meta in frames_with_climate(sim_dir):
        tas_m, lat = read_monthly_tas(nc)
        rng = tas_m.max(axis=0) - tas_m.min(axis=0)  # 年较差 (32,64)
        range_path = WEB / f"scenarios/{web_id}/climate/{t}/tsurf_range.png"
        range_path.parent.mkdir(parents=True, exist_ok=True)
        ramp_png(to_web_grid(rng), RANGE_STOPS, RAMP_RANGE, range_path)
        zonal = zonal_mean(tas_m.mean(axis=0))
        profiles.setdefault(web_id, []).append({
            "time_ma": t,
            "lat": [round(float(x), 2) for x in lat],
            "tsurf": [round(float(x), 2) for x in zonal],
        })
        meta["layers"]["tsurf"]["range_asset"] = f"/scenarios/{web_id}/climate/{t}/tsurf_range.png"
        meta["layers"]["tsurf"]["range_legend"] = RANGE_LEGEND
        meta["layers"]["tsurf"]["range_note"] = "年较差：最暖月减最冷月的地表气温。数值越大越偏大陆性。本地模拟派生。"
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        log(f"  {web_id} {t:>3} Ma 年较差最大 {float(rng.max()):.1f} K")
    out = {
        "unit": "C",
        "note": "纬带（T21 高斯纬度中心）年平均地表气温。本地模拟 internal_simulation。按情景分开放，没有本地气候的情景不在里面。",
        "scenarios": {sid: {"scenario_id": sid, "profile": prof} for sid, prof in sorted(profiles.items())},
    }
    DERIVED.mkdir(parents=True, exist_ok=True)
    (DERIVED / "zonal_profile.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    log("年较差贴图 + 纬向剖线：" + "、".join(f"{sid} {len(prof)} 点" for sid, prof in sorted(profiles.items())))


def build_delta(sim_dir: Path) -> None:
    if not MODERN_NC.exists():
        log(f"  [跳过] 差值图：现代地球对照片还没有算完（{MODERN_NC}）")
        return
    modern = read_ann_tas(MODERN_NC)
    for web_id, t, nc, meta_path, meta in frames_with_climate(sim_dir):
        delta = read_ann_tas(nc) - modern
        delta_path = WEB / f"scenarios/{web_id}/climate/{t}/tsurf_delta.png"
        delta_path.parent.mkdir(parents=True, exist_ok=True)
        ramp_png(to_web_grid(delta), DELTA_STOPS, RAMP_DELTA, delta_path)
        meta["layers"]["tsurf"]["delta_asset"] = f"/scenarios/{web_id}/climate/{t}/tsurf_delta.png"
        meta["layers"]["tsurf"]["delta_legend"] = DELTA_LEGEND
        meta["layers"]["tsurf"]["delta_note"] = f"较现代的地表气温差（{t} Ma 减 0 Ma，同为本地模拟口径）。蓝=变冷，红=变暖。"
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        log(f"  {web_id} {t:>3} Ma 差值图（域 [{delta.min():.1f}, {delta.max():.1f}] °C）")


def build_compare_sets() -> None:
    out = {
        "note": "三情景端点：aurica_v1@250 与 amasia_v1@200 是已发表模拟；paleomap_v1@250 的气候是本地模拟（ADR-015）。前端并排对比直接引用各自 asset。",
        "sets": [
            {"scenario_id": "aurica_v1", "time_ma": 250},
            {"scenario_id": "amasia_v1", "time_ma": 200},
            {"scenario_id": "paleomap_v1", "time_ma": 250},
        ],
    }
    (DERIVED / "compare_sets.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    log("5/5 对比索引完成")


def main() -> int:
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    build_land_fraction()
    build_plate_velocities()
    # 第 3 到 5 项跟着网页上已经放了气候的帧走，所以要在 publish_climate 之后运行。
    build_range_and_profile(RUNS_DIR)
    build_delta(RUNS_DIR)
    build_compare_sets()
    log("全部完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
