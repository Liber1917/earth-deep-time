"""对账：本地模式在论文自己的地形上算的气候，和 Way et al. (2021) 存档里的结果比。

2026-12-06 重写。旧版（2026-11-30）有这些问题：直接读输出里的变量和经度（月份错了两个月、
经度错了 177 度），只比全球平均和纬向平均（对"整体挪一格"不敏感），用的是 ADR-012 作废的
那三次模拟。新版的做法：
- 读本地输出一律走 run_notes.read_months（排成日历顺序）和 run_notes.true_longitudes
  （各列真实的经度）。
- 论文的格点中心用 science.climate.way 里核对过的：AIJ 文件的 lat 坐标是均匀的 -90 到 90，
  不是格点中心，不能直接拿去插值。
- 除了平均值，把论文的场按面积聚合到模式的 64×32 格上，逐格比。

比什么（都是年平均）：
1. 地表气温：全球、陆地、海洋的平均。
2. 纬向平均气温剖面：形态相关、均方根差。
3. 逐格：气温和降水的平均偏差、均方根差、形态相关（全部格和陆地格分开算）。
4. 降水：全球平均、陆地平均。
5. 雪冰：模式的"海冰超过 15% 或陆地上有雪"的面积占比，对论文的雪冰覆盖率。
  两边的定义不完全一样，只能粗比。
6. 相对格局：Aurica 比现代暖多少，两边各算一遍。

两组：
- aurica_250f：本地模式用论文的 Aurica 地形（第 3 号实验）算的。地形相同，是真正的对账。
- modern_ctrl：本地模式用的是现实的现今地形，论文的现代对照（第 7 号实验）地形略有不同，
  只能当参考。Amasia 那一组按 ADR-015 不再重算。

存档里 Aurica 这一组只有年平均，没有分季节的输出，所以这里不比季节。

用法（仓库根目录）：
    uv run python -m science.climate_reconciliation.compare_to_paper [--out 输出目录]
不给 --out 只打印结果；给了就把数字（JSON）和图（纬向剖面、逐格对比图）写进去。
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

import numpy as np

from science.climate import way
from science.climate_reconciliation.run_notes import RUNS_DIR, read_months, true_longitudes

REPO = Path(__file__).resolve().parents[2]
WAY_ZIP = REPO / "datasets/raw/way_2021_osf_4yxnk/The_climates_of_Earths_next_supercontinent.zip"

# 作业名 → (论文存档里的年平均输出, 两边的地形是不是同一套)
PAIRS = {
    "aurica_250f": ("AIJ/03_ANN1990-1999.aijFAURICA250f01.nc", True),
    "modern_ctrl": ("AIJ/07_ANN2990-2999.aijFEarthNoAerNoO3b.nc", False),
}
PAPER_LAND = 0.5  # 论文的格子里陆地（土壤）占一半以上才算陆地格
SEA_ICE_THRESHOLD = 0.15  # 和网页雪冰图层的定义一致：海冰超过 15% 算有雪冰


def read_ours(nc_path: Path) -> dict:
    """读一片本地输出。逐月场排成日历顺序，经度用各列真实的经度。"""
    import netCDF4

    with netCDF4.Dataset(nc_path) as ds:
        tas_m = read_months(ds, "tas") - 273.15  # 摄氏度，下标 0 是 1 月
        pr_units = str(getattr(ds.variables["pr"], "units", ""))
        pr_m = read_months(ds, "pr")
        sic_m = read_months(ds, "sic")
        snd_m = read_months(ds, "snd")
        lat = np.asarray(ds.variables["lat"][:], dtype=float)  # 从北到南
        lsm = read_months(ds, "lsm")
        land = (lsm[0] if lsm.ndim == 3 else lsm) > 0.5  # 掩膜带着时间维，每个月都一样，取第一个
        config = {key: float(ds.getncattr(key)) for key in
                  ("solar_constant_wm2", "co2_ppmv", "sidereal_day_s", "residual_trend_C_per_year") if key in ds.ncattrs()}
    if pr_units in ("m s-1", "m/s", "m"):
        pr_m = pr_m * 86400.0 * 1000.0  # 米每秒 → 毫米每天
    elif pr_units in ("kg m-2 s-1", "kg/m2/s"):
        pr_m = pr_m * 86400.0
    elif pr_units not in ("mm/day", "mm day-1", "mm"):
        raise ValueError(f"不认识的降水单位：{pr_units}")
    shape = tas_m.shape[1:]
    return {
        "tas": tas_m.mean(axis=0), "pr": pr_m.mean(axis=0), "sea_ice": sic_m.mean(axis=0),
        "frozen": ((sic_m > SEA_ICE_THRESHOLD) | (snd_m > 0)).astype(float).mean(axis=0),
        "lat": lat, "lon": true_longitudes(shape[1]), "land": land,
        "weight": np.cos(np.deg2rad(lat))[:, None] * np.ones((1, shape[1])),
        "config": config,
    }


def read_paper(member: str) -> dict:
    """从存档里读论文的一组年平均输出，行序改成从北到南，和本地输出一致。"""
    with zipfile.ZipFile(WAY_ZIP) as archive:
        ds = way.read_member(archive, member)
        field = {name: way.physical_values(ds, name)[::-1]
                 for name in ("tsurf", "prec", "snowicefr", "oicefr", "soilfr", "axyp")}
        lat = np.asarray(ds["lat"].values, dtype=float)[::-1]
        lon = np.asarray(ds["lon"].values, dtype=float)
    return {
        "tas": field["tsurf"], "pr": field["prec"],
        "snow_ice": field["snowicefr"] / 100.0, "sea_ice": field["oicefr"] / 100.0,
        "land": field["soilfr"] / 100.0 > PAPER_LAND, "lat": lat, "lon": lon, "weight": field["axyp"],
    }


def model_cell_index(lat_model: np.ndarray, lon_model: np.ndarray, lat_paper: np.ndarray, lon_paper: np.ndarray):
    """论文每个格心落在模式的哪一格：返回 (行下标, 列下标)。

    列：模式的一格是一条经度带（宽是 360 度除以列数），从 -180 度往东数。
    行：取纬度最近的那一行；模式最外面一行一直管到极点。
    """
    width = 360.0 / len(lon_model)
    col = np.floor((np.asarray(lon_paper) + 180.0) / width).astype(int) % len(lon_model)
    row = np.argmin(np.abs(np.asarray(lat_paper)[:, None] - np.asarray(lat_model)[None, :]), axis=1)
    return row, col


def paper_to_model(field: np.ndarray, weight: np.ndarray, row: np.ndarray, col: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """把论文的场按面积加权聚合到模式的网格上。落在同一格里的论文格取加权平均。"""
    index = (row[:, None] * shape[1] + col[None, :]).ravel()
    size = shape[0] * shape[1]
    numerator = np.bincount(index, weights=(field * weight).ravel(), minlength=size)
    denominator = np.bincount(index, weights=weight.ravel(), minlength=size)
    return (numerator / np.maximum(denominator, 1e-12)).reshape(shape)


def area_mean(field: np.ndarray, weight: np.ndarray, mask: np.ndarray | None = None) -> float:
    """面积加权平均。给了掩膜就只在掩膜内平均（权重铺满每一列）。"""
    w = weight if mask is None else weight * mask
    return float((field * w).sum() / w.sum())


def zonal(field: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """每一行的面积加权平均。"""
    return (field * weight).sum(axis=1) / weight.sum(axis=1)


def cell_stats(ours: np.ndarray, paper_on_model: np.ndarray, weight: np.ndarray, mask: np.ndarray) -> dict:
    """逐格比：平均偏差（本地减论文）、均方根差、面积加权的形态相关。"""
    w = weight * mask
    flat = w.ravel() > 0
    x = paper_on_model.ravel()[flat]
    y = ours.ravel()[flat]
    ww = w.ravel()[flat]
    x = x - np.average(x, weights=ww)
    y = y - np.average(y, weights=ww)
    denominator = np.sqrt((ww * x * x).sum() * (ww * y * y).sum())
    difference = ours - paper_on_model
    return {
        "mean_bias": round(area_mean(difference, weight, mask), 3),
        "rms": round(float(np.sqrt((difference ** 2 * w).sum() / w.sum())), 3),
        "correlation": round(float((ww * x * y).sum() / denominator), 3) if denominator > 0 else None,
    }


def registration(tas: np.ndarray, tas_on_model: np.ndarray, pr: np.ndarray, pr_on_model: np.ndarray,
                land: np.ndarray, land_on_model: np.ndarray, weight: np.ndarray) -> dict:
    """对齐核对：两边的场在经度上是不是对上了。

    把本地的场沿经度整体挪 k 列，和论文的场比形态相关。对齐正确时"不挪"应该最高。
    2026-12-05 以前的比较把模式地图转了半圈再比（经度错了 177 度），这种错只看平均值查不出来，
    所以每次对账都查一遍。
    """
    everywhere = np.ones_like(tas, dtype=bool)
    shifts = range(-(tas.shape[1] // 2), tas.shape[1] // 2)

    def best_shift(field: np.ndarray, reference: np.ndarray) -> tuple[int, float]:
        scores = [(k, cell_stats(np.roll(field, k, axis=1), reference, weight, everywhere)["correlation"]) for k in shifts]
        k, value = max(scores, key=lambda kv: kv[1])
        return k, round(value, 3)

    return {
        "land_mask_correlation": round(cell_stats(land, land_on_model, weight, everywhere)["correlation"], 3),
        "best_shift_tas": list(best_shift(tas, tas_on_model)),
        "best_shift_pr": list(best_shift(pr, pr_on_model)),
    }


def compare(ours: dict, paper: dict) -> tuple[dict, dict]:
    """一组对账，返回 (数字, 画图要用的场)。逐格比较是把论文的场聚合到模式的网格上以后做的。"""
    shape = ours["tas"].shape
    row, col = model_cell_index(ours["lat"], ours["lon"], paper["lat"], paper["lon"])
    weight = ours["weight"]
    tas_on_model = paper_to_model(paper["tas"], paper["weight"], row, col, shape)
    pr_on_model = paper_to_model(paper["pr"], paper["weight"], row, col, shape)
    paper_land_on_model = paper_to_model(paper["land"].astype(float), paper["weight"], row, col, shape) > PAPER_LAND
    everywhere = np.ones(shape, dtype=bool)
    both_land = ours["land"] & paper_land_on_model
    land_on_model = paper_to_model(paper["land"].astype(float), paper["weight"], row, col, shape)

    # 纬向剖面：两边都插到公共纬度上再比
    common = np.linspace(-86.0, 86.0, 87)
    zonal_ours = np.interp(common, ours["lat"][::-1], zonal(ours["tas"], weight)[::-1])
    zonal_paper = np.interp(common, paper["lat"][::-1], zonal(paper["tas"], paper["weight"])[::-1])

    numbers = {
        "land_fraction": [round(area_mean(ours["land"].astype(float), weight), 4),
                          round(area_mean(paper["land"].astype(float), paper["weight"]), 4)],
        "tas": {
            "global": [round(area_mean(ours["tas"], weight), 2), round(area_mean(paper["tas"], paper["weight"]), 2)],
            "land": [round(area_mean(ours["tas"], weight, ours["land"]), 2), round(area_mean(paper["tas"], paper["weight"], paper["land"]), 2)],
            "ocean": [round(area_mean(ours["tas"], weight, ~ours["land"]), 2), round(area_mean(paper["tas"], paper["weight"], ~paper["land"]), 2)],
        },
        "pr": {
            "global": [round(area_mean(ours["pr"], weight), 3), round(area_mean(paper["pr"], paper["weight"]), 3)],
            "land": [round(area_mean(ours["pr"], weight, ours["land"]), 3), round(area_mean(paper["pr"], paper["weight"], paper["land"]), 3)],
        },
        "snow_ice": [round(area_mean(ours["frozen"], weight), 4), round(area_mean(paper["snow_ice"], paper["weight"]), 4)],
        "sea_ice": [round(area_mean(ours["sea_ice"], weight), 4), round(area_mean(paper["sea_ice"], paper["weight"]), 4)],
        "zonal": {
            "correlation": round(float(np.corrcoef(zonal_ours, zonal_paper)[0, 1]), 4),
            "rms": round(float(np.sqrt(np.mean((zonal_ours - zonal_paper) ** 2))), 3),
        },
        "cells_tas": {"all": cell_stats(ours["tas"], tas_on_model, weight, everywhere),
                      "land": cell_stats(ours["tas"], tas_on_model, weight, both_land)},
        "cells_pr": {"all": cell_stats(ours["pr"], pr_on_model, weight, everywhere),
                     "land": cell_stats(ours["pr"], pr_on_model, weight, both_land)},
        "registration": registration(ours["tas"], tas_on_model, ours["pr"], pr_on_model,
                                     ours["land"].astype(float), land_on_model, weight),
    }
    fields = {"tas_on_model": tas_on_model, "pr_on_model": pr_on_model, "both_land": both_land,
              "common": common, "zonal_ours": zonal_ours, "zonal_paper": zonal_paper}
    return numbers, fields


def format_report(results: dict) -> None:
    for name, r in results.items():
        t, p = r["tas"], r["pr"]
        print(f"{name}（{'和论文同一套地形' if r['same_terrain'] else '地形不同，只当参考'}）")
        print(f"  气温，本地 / 论文（本地减论文）：全球 {t['global'][0]} / {t['global'][1]}（{t['global'][0] - t['global'][1]:+.2f}）；"
              f"陆地 {t['land'][0]} / {t['land'][1]}（{t['land'][0] - t['land'][1]:+.2f}）；"
              f"海洋 {t['ocean'][0]} / {t['ocean'][1]}（{t['ocean'][0] - t['ocean'][1]:+.2f}）")
        print(f"  降水（毫米每天），本地 / 论文：全球 {p['global'][0]} / {p['global'][1]}"
              f"（{100 * (p['global'][0] / p['global'][1] - 1):+.1f}%）；陆地 {p['land'][0]} / {p['land'][1]}"
              f"（{100 * (p['land'][0] / p['land'][1] - 1):+.1f}%）")
        print(f"  纬向平均气温剖面：相关 {r['zonal']['correlation']}，均方根差 {r['zonal']['rms']} 度")
        for key, label, unit in (("cells_tas", "气温", "度"), ("cells_pr", "降水", "毫米每天")):
            for scope, scope_label in (("all", "全部格"), ("land", "两边都是陆地的格")):
                c = r[key][scope]
                print(f"  逐格{label}（{scope_label}）：平均偏差 {c['mean_bias']:+.2f}，均方根差 {c['rms']} {unit}，形态相关 {c['correlation']}")
        print(f"  雪冰覆盖占全球：本地 {100 * r['snow_ice'][0]:.1f}%，论文 {100 * r['snow_ice'][1]:.1f}%；"
              f"只算海冰：本地 {100 * r['sea_ice'][0]:.1f}%，论文 {100 * r['sea_ice'][1]:.1f}%")
        reg = r["registration"]
        print(f"  对齐核对：海陆掩膜的形态相关 {reg['land_mask_correlation']}；沿经度挪动时相关最高的挪法："
              f"气温挪 {reg['best_shift_tas'][0]} 列（{reg['best_shift_tas'][1]}），降水挪 {reg['best_shift_pr'][0]} 列（{reg['best_shift_pr'][1]}）")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="", help="输出目录：给了就写 JSON 和图")
    args = parser.parse_args(argv)

    results: dict[str, dict] = {}
    fields: dict[str, dict] = {}
    for name, (member, same_terrain) in PAIRS.items():
        nc = RUNS_DIR / name / "output" / f"recon_{name}.nc"
        if not nc.exists():
            print(f"[跳过] {name}：没有 {nc}")
            continue
        ours, paper = read_ours(nc), read_paper(member)
        numbers, extra = compare(ours, paper)
        results[name] = {"paper_member": member, "same_terrain": same_terrain, "config": ours["config"], **numbers}
        fields[name] = {"ours": ours, "paper": paper, **extra}

    format_report(results)
    if "aurica_250f" in results and "modern_ctrl" in results:
        a, m = results["aurica_250f"], results["modern_ctrl"]
        relative = {
            "tas_global": [round(a["tas"]["global"][0] - m["tas"]["global"][0], 2), round(a["tas"]["global"][1] - m["tas"]["global"][1], 2)],
            "tas_land": [round(a["tas"]["land"][0] - m["tas"]["land"][0], 2), round(a["tas"]["land"][1] - m["tas"]["land"][1], 2)],
            "pr_global": [round(a["pr"]["global"][0] - m["pr"]["global"][0], 3), round(a["pr"]["global"][1] - m["pr"]["global"][1], 3)],
        }
        results["aurica_minus_modern"] = relative
        print(f"相对格局（Aurica 减现代）：全球气温 本地 {relative['tas_global'][0]:+.2f}，论文 {relative['tas_global'][1]:+.2f}；"
              f"陆地气温 本地 {relative['tas_land'][0]:+.2f}，论文 {relative['tas_land'][1]:+.2f}；"
              f"全球降水 本地 {relative['pr_global'][0]:+.2f}，论文 {relative['pr_global'][1]:+.2f} 毫米每天")

    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "reconciliation_numbers.json").write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        make_figures(fields, out)
        print(f"数字和图已写到 {out}")
    return 0


def make_figures(fields: dict[str, dict], out: Path) -> None:
    """两张图：纬向平均气温剖面；Aurica 的逐格对比（气温、降水各三行：论文、本地、差）。"""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # 图上的中文：没有中文字体时字都变成方框
    matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
    matplotlib.rcParams["axes.unicode_minus"] = False

    fig, axes = plt.subplots(1, 2, figsize=(13, 4.6), sharey=True)
    titles = {"modern_ctrl": "现今地形（两边地形不同，只当参考）", "aurica_250f": "Aurica 250 Ma（两边同一套地形）"}
    for ax, name in zip(axes, ("modern_ctrl", "aurica_250f")):
        if name not in fields:
            continue
        f = fields[name]
        ax.plot(f["common"], f["zonal_paper"], color="#1f77b4", label="论文（ROCKE-3D）")
        ax.plot(f["common"], f["zonal_ours"], color="#d62728", label="本地（ExoPlaSim T21）")
        ax.set_title(titles[name])
        ax.set_xlabel("纬度（度，北纬为正）")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("纬带平均地表气温（°C）")
    axes[0].legend(loc="lower center")
    fig.tight_layout()
    fig.savefig(out / "reconciliation_zonal.png", dpi=110)
    plt.close(fig)
    if "aurica_250f" not in fields:
        return

    f = fields["aurica_250f"]
    ours, paper = f["ours"], f["paper"]
    paper_edges = (way.LON_EDGES_DEG, way.LAT_EDGES_DEG[::-1])  # 行从北到南，边界也按从北到南给
    model_edges = (-180.0 + 360.0 / len(ours["lon"]) * np.arange(len(ours["lon"]) + 1),
                   np.concatenate([[90.0], (ours["lat"][:-1] + ours["lat"][1:]) / 2.0, [-90.0]]))
    panels = [
        (paper["tas"], paper_edges, "气温：论文", "RdYlBu_r", (-25, 45), "°C"),
        (ours["tas"], model_edges, "气温：本地模式", "RdYlBu_r", (-25, 45), "°C"),
        (ours["tas"] - f["tas_on_model"], model_edges, "气温：本地减论文", "RdBu_r", (-20, 20), "°C"),
        (paper["pr"], paper_edges, "降水：论文", "YlGnBu", (0, 15), "毫米/天"),
        (ours["pr"], model_edges, "降水：本地模式", "YlGnBu", (0, 15), "毫米/天"),
        (ours["pr"] - f["pr_on_model"], model_edges, "降水：本地减论文", "BrBG", (-5, 5), "毫米/天"),
    ]
    fig, axes = plt.subplots(3, 2, figsize=(15, 9))
    for ax, (field, (x, y), title, cmap, limits, unit) in zip(axes.ravel(), panels):
        mesh = ax.pcolormesh(x, y, field, cmap=cmap, vmin=limits[0], vmax=limits[1], shading="flat")
        ax.set_title(f"{title}（{unit}）")
        fig.colorbar(mesh, ax=ax, shrink=0.9)
    fig.tight_layout()
    fig.savefig(out / "reconciliation_aurica_maps.png", dpi=90)
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
