"""从原始数据生成网页用的贴图、图例、时间轴和快照。

用法（在仓库根目录）：
    python -m science.pipelines.build_web_assets

输出到 datasets/web/，结构和含义见 docs/architecture/web-assets.md。
同样的原始数据会生成同样的贴图，所以输出里不写时间戳。
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np
import rasterio
import shapefile
from PIL import Image
from rasterio.enums import Resampling
from yaml import safe_load

from science import snapshots
from science.climate import way
from science.colormap import (
    PRECIPITATION_MM_DAY,
    SURFACE_AIR_TEMPERATURE_C,
    terrain_legend,
    terrain_rgb,
)
from science.raster import block_upscale, close_longitude_seam

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW = REPO_ROOT / "datasets" / "raw"
WEB = REPO_ROOT / "datasets" / "web"

MODERN_ROWS, MODERN_COLS = 2048, 4095  # 再补一列闭合经线，贴图是 4096×2048
ENDPOINT_WIDTH, ENDPOINT_HEIGHT = 1440, 720
SNOW_COLOUR = (245, 248, 255)

ENDPOINT_WARNINGS = [
    "这是论文里的一次模拟结果，不是预测，也不是随时间变化的过程。",
    "分辨率只有 4°×5°，贴图是按格子铺的色块，没有更细的细节。",
    "一个格子里可能同时有海和陆，贴图按整个格子显示。",
]


def log(message: str) -> None:
    print(message, flush=True)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def manifest(dataset_id: str) -> dict:
    path = REPO_ROOT / "datasets" / "manifests" / f"{dataset_id}.yaml"
    return safe_load(path.read_text(encoding="utf-8"))


def provenance(dataset_id: str, **extra) -> dict:
    m = manifest(dataset_id)
    return {
        "dataset_id": dataset_id,
        "title": m["title"],
        "citation": m["citation"],
        "license": m["license"]["name"],
        "landing_page": m["landing_page"],
        "doi": m["doi"],
        "source_file": m["files"][0]["path"],
        "source_sha256": m["files"][0]["sha256"],
        **extra,
    }


def plain(value):
    """把 numpy 的数换成普通 Python 数，JSON 才能写出去。"""
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return round(float(value), 4)  # 说明文件里的数字留 4 位小数就够，global_mean 本身有 float32 的精度
    return value


def write_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plain(obj), ensure_ascii=False, indent=1), encoding="utf-8")


def save_texture(rgba, path: Path) -> None:
    """保存贴图。传进来的数组第 0 行在最北边。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.asarray(rgba, dtype=np.uint8), "RGBA").save(path, optimize=True)
    log(f"  {path.relative_to(REPO_ROOT)}  {path.stat().st_size:,} 字节")


def snow_rgb(fraction_pct) -> np.ndarray:
    """雪冰覆盖：颜色不变，用透明度表示覆盖率。"""
    v = np.asarray(fraction_pct, dtype=float)
    alpha = np.where(np.isfinite(v), np.rint(np.clip(np.nan_to_num(v), 0, 100) / 100 * 255), 0).astype(np.uint8)
    colour = np.broadcast_to(np.array(SNOW_COLOUR, dtype=np.uint8), v.shape + (3,))
    return np.concatenate([colour, alpha[..., None]], axis=-1)


def polar_band_notes(topo) -> list[str]:
    """极点附近那两条纬度带在贴图上是一整条色带，看图的人容易觉得奇怪，所以如实写明它们是什么。"""
    notes = []
    for row, name, where in ((0, "南极点", "最下"), (-1, "北极点", "最上")):
        land = float(np.nanmean(topo["fgrnd"].values[row]))
        height = float(np.nanmean(topo["zatmocean"].values[row]))
        notes.append(f"贴图{where}面那一行是{name}附近的纬度带：陆地占 {land:.0%}，平均高度 {height:.0f} 米。")
    return notes


def build_modern() -> None:
    log("[现今地形：ETOPO 2022]")
    src = RAW / "etopo_2022_60s_surface" / "ETOPO_2022_v1_60s_N90W180_surface.tif"
    with rasterio.open(src) as ds:
        # 源数据北在上。先按面积平均降采样，再上下翻成南在上，好统一处理。
        north_up = ds.read(1, out_shape=(MODERN_ROWS, MODERN_COLS), resampling=Resampling.average, masked=True)
        units, crs, nodata = ds.units[0], str(ds.crs), ds.nodata
    south_up = np.ma.filled(north_up, np.nan)[::-1]
    xs = -180.0 + np.arange(MODERN_COLS) * 360.0 / MODERN_COLS
    closed, _ = close_longitude_seam(south_up, xs)
    save_texture(terrain_rgb(closed)[::-1], WEB / "modern" / "terrain.png")

    lat = -90.0 + (np.arange(MODERN_ROWS) + 0.5) * 180.0 / MODERN_ROWS
    weights = np.cos(np.deg2rad(lat))[:, None] * np.ones((1, MODERN_COLS))
    meta = {
        "scenario_id": "modern",
        "time_ma": 0,
        "status": "observed_baseline",
        "resolution": "60 角秒（约 1.8 公里）。显示的是降采样到 4096×2048 的版本。",
        "layers": {
            "terrain": {
                "asset": "terrain.png",
                "label_zh": "地形高度",
                "units": units,
                "status": "observed_baseline",
                "legend": terrain_legend(),
                "min": float(np.nanmin(south_up)),
                "max": float(np.nanmax(south_up)),
                "land_fraction": float(np.average(south_up >= 0, weights=weights)),
            }
        },
        "assumptions": [
            "高程相对于 EGM2008 大地水准面，可以近似当成平均海平面。",
            "显示的贴图做过降采样（面积平均），比原数据粗。",
        ],
        "warnings": [],
        "provenance": provenance(
            "etopo_2022_60s_surface",
            horizontal_crs=crs,
            nodata=nodata,
            processing="用 rasterio 的面积平均重采样降到 2048×4095，再把第一列复制到末尾，闭合成 4096×2048",
        ),
    }
    write_json(meta, WEB / "modern" / "terrain_meta.json")


def build_coastline() -> None:
    log("[现今海岸线：Natural Earth]")
    with zipfile.ZipFile(RAW / "natural_earth_110m_land" / "ne_110m_land.zip") as archive:
        reader = shapefile.Reader(
            shp=io.BytesIO(archive.read("ne_110m_land.shp")),
            shx=io.BytesIO(archive.read("ne_110m_land.shx")),
            dbf=io.BytesIO(archive.read("ne_110m_land.dbf")),
        )
        features = [{"type": "Feature", "properties": {}, "geometry": shape.__geo_interface__} for shape in reader.shapes()]
    write_json({"type": "FeatureCollection", "features": features}, WEB / "modern" / "coastline_110m.geojson")
    log(f"  modern/coastline_110m.geojson  {len(features)} 个多边形")


def build_endpoint(scenario_id: str, entry: dict, scenario: dict) -> None:
    time_ma = entry["endpoint_time_ma"]
    log(f"[{scenario_id} 的端点：{time_ma:g} Ma]")
    experiment = way.experiment(entry["endpoint_experiment_n"])
    archive_path = RAW / "way_2021_osf_4yxnk" / "The_climates_of_Earths_next_supercontinent.zip"
    out = WEB / "scenarios" / scenario_id / f"{time_ma:g}"
    with zipfile.ZipFile(archive_path) as archive:
        topo = way.read_member(archive, entry["topography_member"])
        climate = way.read_member(archive, entry["climate_member"])
        # zatmocean 在陆地是地面高度，在海洋是海底深度（负数），正好用一个值画整张地形
        elevation = way.physical_values(topo, "zatmocean")
        fields = {name: way.physical_values(climate, name) for name in ("tsurf", "prec", "snowicefr")}
        area = np.asarray(climate["axyp"].values, dtype=float)
        means = {name: way.area_weighted_mean(values, area) for name, values in fields.items()}
        variants = []
        for n in entry.get("variant_experiment_ns", []):
            other = way.read_member(archive, way.experiment(n)["aij_annual_member"])
            variants.append({
                "n": n,
                "archive_name": way.experiment(n)["archive_name"],
                "topography_class": way.experiment(n)["topography_class"],
                "tsurf_global_mean_c": way.area_weighted_mean(way.physical_values(other, "tsurf"), area),
            })

    def texture(values, ramp=None):
        block = block_upscale(values, way.LAT_EDGES_DEG, way.LON_EDGES_DEG, ENDPOINT_WIDTH, ENDPOINT_HEIGHT)
        return ramp(block) if ramp is not None else snow_rgb(block)

    save_texture(texture(elevation, terrain_rgb), out / "terrain.png")
    save_texture(texture(fields["tsurf"], SURFACE_AIR_TEMPERATURE_C), out / "tsurf.png")
    save_texture(texture(fields["prec"], PRECIPITATION_MM_DAY), out / "prec.png")
    save_texture(texture(fields["snowicefr"]), out / "snowice.png")

    snow = (245, 248, 255)
    layers = {
        "terrain": {
            "asset": "terrain.png",
            "label_zh": "地形高度",
            "units": topo["zatmocean"].attrs.get("units"),
            "units_note": "文件里没有写单位。数值的范围和米一致。",
            "status": "published_simulation",
            "legend": terrain_legend(),
            "min": float(np.nanmin(elevation)),
            "max": float(np.nanmax(elevation)),
        },
        "tsurf": {
            "asset": "tsurf.png",
            "label_zh": "地表气温",
            "units": climate["tsurf"].attrs.get("units"),
            "status": "published_simulation",
            "legend": SURFACE_AIR_TEMPERATURE_C.legend(),
            "global_mean": means["tsurf"],
        },
        "prec": {
            "asset": "prec.png",
            "label_zh": "降水",
            "units": climate["prec"].attrs.get("units"),
            "status": "published_simulation",
            "legend": PRECIPITATION_MM_DAY.legend(),
            "global_mean": means["prec"],
        },
        "snowice": {
            "asset": "snowice.png",
            "label_zh": "雪冰覆盖",
            "units": climate["snowicefr"].attrs.get("units"),
            "status": "published_simulation",
            "legend": [{"value": 0, "color": list(snow)}, {"value": 100, "color": list(snow)}],
            "legend_note": "颜色不变，越白表示雪冰覆盖的比例越高，透明表示没有雪冰。",
            "global_mean": means["snowicefr"],
        },
    }
    meta = {
        "scenario_id": scenario_id,
        "time_ma": time_ma,
        "status": "published_simulation",
        "resolution": "4°×5°（全球 72×46 格）",
        "layers": layers,
        "assumptions": list(scenario["assumptions"]),
        "warnings": [
            *ENDPOINT_WARNINGS,
            "贴图最上面和最下面各有一整条色带。这是正常的：极点附近的纬度带在这种贴图上被横向拉满了。",
            *polar_band_notes(topo),
        ],
        "provenance": provenance(
            "way_2021_osf_4yxnk",
            archive_experiment=experiment["archive_name"],
            paper_table_row=experiment["paper_row"],
            members=[entry["topography_member"], entry["climate_member"]],
            other_topography_variants=variants,
        ),
    }
    write_json(meta, out / "meta.json")


# 变体实验的地形成员（在 Way 存档 INPUT_FILES 里逐一核实，2026-11-29）。
VARIANT_TOPO_MEMBERS = {
    1: "INPUT_FILES/Z72X46N_aurica_rand_ctrl.nc",
    2: "INPUT_FILES/Z72X46N_aurica_rand_PD.nc",
    4: "INPUT_FILES/Z72X46N_amasia_rand_ctrl4.nc",
    5: "INPUT_FILES/Z72X46N_amasia_rand_PD4.nc",
}
VARIANT_LABEL_ZH = {"ctrl": "平原版", "pd": "现代高度版"}


def build_variants(scenario_id: str, entry: dict, scenario: dict) -> None:
    """生成端点时间点的 ctrl / pd 两版资产（mtns 主版本由 build_endpoint 生成）。"""
    time_ma = entry["endpoint_time_ma"]
    archive_path = RAW / "way_2021_osf_4yxnk" / "The_climates_of_Earths_next_supercontinent.zip"
    with zipfile.ZipFile(archive_path) as archive:
        endpoint_climate = way.read_member(archive, entry["climate_member"])
        area = np.asarray(endpoint_climate["axyp"].values, dtype=float)
        mtns_mean = way.area_weighted_mean(way.physical_values(endpoint_climate, "tsurf"), area)
        for n in entry.get("variant_experiment_ns", []):
            exp = way.experiment(n)
            vclass = exp["topography_class"].lower()
            topo = way.read_member(archive, VARIANT_TOPO_MEMBERS[n])
            climate = way.read_member(archive, exp["aij_annual_member"])
            elevation = way.physical_values(topo, "zatmocean")
            fields = {name: way.physical_values(climate, name) for name in ("tsurf", "prec", "snowicefr")}
            means = {name: way.area_weighted_mean(values, area) for name, values in fields.items()}
            out = WEB / "scenarios" / scenario_id / "variants" / vclass / f"{time_ma:g}"

            def texture(values, ramp=None):
                block = block_upscale(values, way.LAT_EDGES_DEG, way.LON_EDGES_DEG, ENDPOINT_WIDTH, ENDPOINT_HEIGHT)
                return ramp(block) if ramp is not None else snow_rgb(block)

            save_texture(texture(elevation, terrain_rgb), out / "terrain.png")
            save_texture(texture(fields["tsurf"], SURFACE_AIR_TEMPERATURE_C), out / "tsurf.png")
            save_texture(texture(fields["prec"], PRECIPITATION_MM_DAY), out / "prec.png")
            save_texture(texture(fields["snowicefr"]), out / "snowice.png")

            label = VARIANT_LABEL_ZH.get(vclass, vclass)
            layers = {
                "terrain": {
                    "asset": "terrain.png",
                    "label_zh": f"地形高度（{label}）",
                    "units": topo["zatmocean"].attrs.get("units"),
                    "units_note": "文件里没有写单位。数值的范围和米一致。",
                    "status": "published_simulation",
                    "legend": terrain_legend(),
                    "min": float(np.nanmin(elevation)),
                    "max": float(np.nanmax(elevation)),
                },
                "tsurf": {
                    "asset": "tsurf.png",
                    "label_zh": "地表气温",
                    "units": climate["tsurf"].attrs.get("units"),
                    "status": "published_simulation",
                    "legend": SURFACE_AIR_TEMPERATURE_C.legend(),
                    "global_mean": means["tsurf"],
                },
                "prec": {
                    "asset": "prec.png",
                    "label_zh": "降水",
                    "units": climate["prec"].attrs.get("units"),
                    "status": "published_simulation",
                    "legend": PRECIPITATION_MM_DAY.legend(),
                    "global_mean": means["prec"],
                },
                "snowice": {
                    "asset": "snowice.png",
                    "label_zh": "雪冰覆盖",
                    "units": climate["snowicefr"].attrs.get("units"),
                    "status": "published_simulation",
                    "legend": [{"value": 0, "color": [245, 248, 255]}, {"value": 100, "color": [245, 248, 255]}],
                    "legend_note": "颜色不变，越白表示雪冰覆盖的比例越高，透明表示没有雪冰。",
                    "global_mean": means["snowicefr"],
                },
            }
            meta = {
                "scenario_id": scenario_id,
                "time_ma": time_ma,
                "variant": vclass,
                "status": "published_simulation",
                "resolution": "4°×5°（全球 72×46 格）",
                "layers": layers,
                "assumptions": list(scenario["assumptions"]) + [
                    f"本版本是论文三组地形中的「{label}」（{exp['topography_class']}）："
                    "陆地接近海平面、随机起伏，没有山脉。"
                    if vclass == "ctrl"
                    else f"本版本是论文三组地形中的「{label}」（{exp['topography_class']}）：陆地平均高度接近现代，但没有山脉。",
                    f"三组地形的全球平均地表气温差约 3 °C：本组 {means['tsurf']:.1f} °C，带山版（mtns）{mtns_mean:.1f} °C。",
                ],
                "warnings": [
                    *ENDPOINT_WARNINGS,
                    "贴图最上面和最下面各有一整条色带。这是正常的：极点附近的纬度带在这种贴图上被横向拉满了。",
                    *polar_band_notes(topo),
                ],
                "provenance": provenance(
                    "way_2021_osf_4yxnk",
                    archive_experiment=exp["archive_name"],
                    paper_table_row=exp["paper_row"],
                    members=[VARIANT_TOPO_MEMBERS[n], exp["aij_annual_member"]],
                ),
            }
            write_json(meta, out / "meta.json")
            log(f"  [{scenario_id} 变体 {vclass}：{time_ma:g} Ma，全球均温 {means['tsurf']:.1f} °C]")


def main() -> None:
    registry = safe_load((REPO_ROOT / "scenarios" / "registry.yaml").read_text(encoding="utf-8"))
    build_modern()
    build_coastline()
    for scenario_id, entry in registry["scenarios"].items():
        scenario = snapshots.load_scenario(REPO_ROOT / "scenarios" / entry["file"])
        build_endpoint(scenario_id, entry, scenario)
        build_variants(scenario_id, entry, scenario)
        timeline = snapshots.timeline(scenario)
        if entry.get("variant_experiment_ns"):
            # 端点时间点有三种可选地形版本（mtns 主版本 + ctrl/pd 变体），告知前端。
            classes = ["mtns"] + [way.experiment(n)["topography_class"].lower() for n in entry["variant_experiment_ns"]]
            for point in timeline["points"]:
                if point["time_ma"] == entry["endpoint_time_ma"]:
                    point["variants"] = classes
        write_json(timeline, WEB / "timeline" / f"{scenario_id}.json")
        for milestone in scenario["milestones"]:
            time_ma = milestone["time_ma"]
            write_json(snapshots.snapshot(scenario, time_ma), WEB / "snapshots" / scenario_id / f"{time_ma:g}.json")
            log(f"  snapshots/{scenario_id}/{time_ma:g}.json")
    log("完成")


if __name__ == "__main__":
    main()
