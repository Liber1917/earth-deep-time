"""对账对比：ExoPlaSim 冒烟/全量结果 vs Way et al. (2021) 存档的 AIJ 场输出。

四个判据（提案稿，评审通过前只是参考线）：
1. 全球均温（地表气温，面积加权）差 ≤ 2 °C
2. 纬向温度剖面的形态相关 ≥ 0.9（两边的纬带均值插到公共纬度轴后算 Pearson）
3. 全球平均降水差 ≤ 20%
4. 雪/冰覆盖面积占比差 ≤ 5 个百分点（两边变量的语义不完全相同，见输出注记）

基准来自论文存档 AIJ 文件（46×72，面积权重用 axyp），模拟结果来自 ExoPlaSim
finalize 的输出（T21 32×64 高斯格，面积权重用 cos(纬度)）。

用法（仓库根目录，Windows venv）：
    uv run python -m science.climate_reconciliation.compare_to_paper \\
        --sim E:/Temp/edt/bc/simout --paper E:/Temp/edt/bc/The_climates_of_Earths_next_supercontinent/AIJ
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]

PAIRS = {
    # 实验名: (ExoPlaSim 输出子目录名, 论文 AIJ 文件名)
    "modern_ctrl": ("modern_ctrl", "07_ANN2990-2999.aijFEarthNoAerNoO3b.nc"),
    "aurica_250f": ("aurica_250f", "03_ANN1990-1999.aijFAURICA250f01.nc"),
    "amasia_200f": ("amasia_200f", "06_ANN2990-2999.aijFAMASIA200f01.nc"),
}


def read_exoplasim(nc_path: Path) -> dict:
    import netCDF4  # 仓库 venv 没装 netCDF4 的话用 xarray 也能读

    ds = netCDF4.Dataset(nc_path)
    tas = np.asarray(ds.variables["tas"][:], dtype=float)  # (12, 32, 64) K，月气候态
    pr = np.asarray(ds.variables["pr"][:], dtype=float)  # 降水
    pr_units = getattr(ds.variables["pr"], "units", "?")
    sic = np.asarray(ds.variables["sic"][:], dtype=float)  # 海冰覆盖 0~1
    snd = np.asarray(ds.variables["snd"][:], dtype=float)  # 雪厚 m
    lat = np.asarray(ds.variables["lat"][:], dtype=float)
    lon = np.asarray(ds.variables["lon"][:], dtype=float)
    ds.close()
    return {
        "tas_ann": tas.mean(axis=0),  # 年平均（月等权；PlaSim 月长相同）
        "pr_ann": pr.mean(axis=0),
        "pr_units": pr_units,
        "sic_ann": sic.mean(axis=0),
        "snd_ann": snd.mean(axis=0),
        "lat": lat,
        "lon": lon,
    }


def read_paper(nc_path: Path) -> dict:
    """论文 AIJ 基准（ModelE 输出）。用 netCDF4 读，Windows/WSL 两边都能跑。"""
    import netCDF4

    ds = netCDF4.Dataset(nc_path)
    out = {
        "tsurf": np.asarray(ds.variables["tsurf"][:], dtype=float),
        "prec": np.asarray(ds.variables["prec"][:], dtype=float),
        "snowicefr": np.asarray(ds.variables["snowicefr"][:], dtype=float),
        "oicefr": np.asarray(ds.variables["oicefr"][:], dtype=float),
        "lat": np.asarray(ds.variables["lat"][:], dtype=float),
        "axyp": np.asarray(ds.variables["axyp"][:], dtype=float),
    }
    ds.close()
    return out


def area_mean(field: np.ndarray, lat: np.ndarray, axyp: np.ndarray | None = None) -> float:
    """面积加权全球平均。有 axyp 用 axyp，否则 cos(纬度)。"""
    if axyp is not None:
        return float((field * axyp).sum() / axyp.sum())
    w = np.cos(np.deg2rad(lat))[:, None] * np.ones((1, field.shape[1]))
    return float((field * w).sum() / w.sum())


def zonal_mean(field: np.ndarray, lat: np.ndarray, axyp: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """纬带均值（每行面积加权）。返回 (纬度, 均值)。"""
    if axyp is None:
        axyp = np.cos(np.deg2rad(lat))[:, None] * np.ones((1, field.shape[1]))
    return lat, (field * axyp).sum(axis=1) / axyp.sum(axis=1)


def zonal_correlation(sim: dict, paper: dict) -> float:
    """纬向温度剖面相关：两边插到公共纬度轴。"""
    from numpy import interp

    lat_s, z_s = zonal_mean(sim["tas_ann"] - 273.15, sim["lat"])
    lat_p, z_p = zonal_mean(paper["tsurf"], paper["lat"], paper["axyp"])
    common = np.linspace(-85, 85, 36)
    a = interp(common, lat_s[::-1], z_s[::-1])  # 高斯 lat 是降序，翻转成升序再插
    b = interp(common, lat_p, z_p)
    return float(np.corrcoef(a, b)[0, 1])


def compare_one(name: str, sim_dir: Path, paper_file: Path) -> dict:
    sim = read_exoplasim(next(sim_dir.glob("*.nc")))
    paper = read_paper(paper_file)

    tas_c = sim["tas_ann"] - 273.15
    pr_field = sim["pr_ann"]
    # pr 单位兼容：m/s → mm/day ×86400000；kg/m2/s → mm/day ×86400
    if sim["pr_units"] in ("m s-1", "m/s"):
        pr_mm_day = pr_field * 86400.0 * 1000.0
    elif sim["pr_units"] in ("kg m-2 s-1", "kg/m2/s"):
        pr_mm_day = pr_field * 86400.0
    else:
        raise ValueError(f"不认识的降水单位：{sim['pr_units']}")

    t_sim = area_mean(tas_c, sim["lat"])
    t_ref = area_mean(paper["tsurf"], paper["lat"], paper["axyp"])
    p_sim = area_mean(pr_mm_day, sim["lat"])
    p_ref = area_mean(paper["prec"], paper["lat"], paper["axyp"])

    # 雪冰面积占比：ExoPlaSim 侧 = (海冰 sic>0.15 或 陆雪 snd>0) 的面积占比；
    # 论文侧 snowicefr 是"雪或冰覆盖时间百分比"的全球平均，语义接近但不等同。
    frozen = (sim["sic_ann"] > 0.15) | (sim["snd_ann"] > 0)
    si_sim = area_mean(frozen.astype(float), sim["lat"])
    si_ref = area_mean(paper["snowicefr"], paper["lat"], paper["axyp"]) / 100.0

    corr = zonal_correlation(sim, paper)
    return {
        "experiment": name,
        "tas_sim": round(t_sim, 2),
        "tas_paper": round(t_ref, 2),
        "tas_bias": round(t_sim - t_ref, 2),
        "zonal_corr": round(corr, 3),
        "prec_sim_mm_day": round(p_sim, 2),
        "prec_paper_mm_day": round(p_ref, 2),
        "prec_bias_pct": round(100 * (p_sim - p_ref) / p_ref, 1),
        "frozen_sim": round(si_sim, 3),
        "frozen_paper": round(si_ref, 3),
        "frozen_bias_pp": round(100 * (si_sim - si_ref), 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sim", required=True, help="ExoPlaSim 输出根目录（含 <实验>/output/*.nc）")
    parser.add_argument("--paper", required=True, help="论文 AIJ 目录")
    parser.add_argument("--out", default="", help="把对比结果写成的 json 路径")
    args = parser.parse_args()

    sim_root = Path(args.sim)
    paper_root = Path(args.paper)
    rows = []
    for name, (sim_name, paper_name) in PAIRS.items():
        sim_dir = sim_root / sim_name / "output"
        if not sim_dir.exists():
            print(f"[跳过] {name}：没有 {sim_dir}")
            continue
        rows.append(compare_one(name, sim_dir, paper_root / paper_name))

    print(f"{'实验':14s} {'均温差(°C)':>10s} {'纬向相关':>8s} {'降水差(%)':>9s} {'雪冰差(pp)':>10s}")
    for r in rows:
        print(
            f"{r['experiment']:14s} {r['tas_bias']:>+10.2f} {r['zonal_corr']:>8.3f} "
            f"{r['prec_bias_pct']:>+9.1f} {r['frozen_bias_pp']:>+10.1f}"
        )
    if args.out:
        Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"已写 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
