"""把 Way et al. (2021) 论文的地形文件转成 ExoPlaSim 的 .sra 表面文件（T21 网格）。

这是气候对账试验（docs/science/evolution-trajectory-plan.md 第 4 步第 4 节，
ADR-009）的第一道工序。论文用 ROCKE-3D 的 72×46 网格（4°×5°），ExoPlaSim T21
用 64×32 高斯网格（5.625°×~5.6°）。转换规则：

- 陆海掩膜（kcode 172）：源网格 fgrnd（陆地分数 0~1）按面积加权平均到目标格，
  分数直接写（PLASIM 支持分数海岸线）。
- 地形（kcode 129）：只在目标格有陆地（平均 fgrnd > 0）时，写陆地部分按面积
  加权平均的 zatmo 高程；纯海洋格写 0（PLASIM 约定海上地形为 0，海陆由 172 决定）。
- 行序：.sra 第 0 行是最北（与 ExoPlaSim 自带 randomcontinents.writeSRA 的用法
  一致，lts 从 90° 向 -90° 递减）；T21 高斯纬度取包内 T21.nc 的坐标。

输入文件不在 Git 里，见 docs/data-audit-report.md 3.3（OSF 存档 zip）。

用法（仓库根目录）：
    uv run python -m science.climate_reconciliation.make_bc
    uv run python -m science.climate_reconciliation.make_bc --outdir E:/Temp/edt/bc/ready
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import xarray as xr

REPO = Path(__file__).resolve().parents[2]
# 原始 zip 在 datasets/raw（Git 外），解包后的 INPUT_FILES 在本机临时目录。
# 用 unzip -o 或 --indir 指定；这里是 team-lead 本机的解包位置。
INPUT = Path("E:/Temp/edt/bc/The_climates_of_Earths_next_supercontinent/INPUT_FILES")

EXPERIMENTS = {
    # 对账实验名: 论文 Z 文件
    "modern_ctrl": "Z72X46N_gas.1_nocasp_btub005.nc",
    "aurica_250f": "Z72X46N_aurica_250f.nc",
    "amasia_200f": "Z72X46N_amasia_200f2.nc",
}

# ExoPlaSim 包内自带 T21.nc，从这里拿高斯纬度（85.76°N 起降序）和经度（0° 起）。
# wsl 路径由 run 脚本传入；本机直跑时可以退化为线性近似的高斯点。
T21_LAT_DEFAULT = np.array([
    85.7606, 80.2688, 74.7445, 69.2130, 63.6786, 58.1430, 52.6068, 47.0703,
    41.5336, 35.9969, 30.4602, 24.9234, 19.3867, 13.8500, 8.3132, 2.7765,
    -2.7765, -8.3132, -13.8500, -19.3867, -24.9234, -30.4602, -35.9969,
    -41.5336, -47.0703, -52.6068, -58.1430, -63.6786, -69.2130, -74.7445,
    -80.2688, -85.7606,
])


def read_t21_lat_from_nc(nc_path: str) -> np.ndarray:
    """优先从 ExoPlaSim 包内 T21.nc 读准确的高斯纬度。"""
    try:
        import netCDF4  # noqa: PLC0415

        ds = netCDF4.Dataset(nc_path)
        lat = np.asarray(ds.variables["lat"][:], dtype=float)
        ds.close()
        return lat
    except Exception:
        return T21_LAT_DEFAULT


def gaussian_edges(lat: np.ndarray) -> np.ndarray:
    """高斯格的纬度边界（相邻格中心的中点，两端到 ±90）。返回长度 len(lat)+1。"""
    mid = (lat[:-1] + lat[1:]) / 2.0
    return np.concatenate([[90.0], mid, [-90.0]])


def area_overlap_weights(
    target_lat: np.ndarray, target_lon: np.ndarray,
    source_lat: np.ndarray, source_lon: np.ndarray,
    source_dlat: float, source_dlon: float,
) -> np.ndarray:
    """目标格 × 源格的交叠面积权重（含 cos 纬度，经度按 wrap 处理）。

    返回形状 (nTlat, nTlon, nSlat, nSlon) 的权重数组（未归一化）。
    源格视为以中心为中心、dlat×dlon 的矩形，面积 ∝ cos(源格中心纬度)。
    """
    t_edges = gaussian_edges(target_lat)  # (nT+1,)
    t_dlat = t_edges[:-1] - t_edges[1:]  # 半宽×2，正值（北→南递减 lat）
    s_top = source_lat + source_dlat / 2.0
    s_bot = source_lat - source_dlat / 2.0

    # 纬度方向交叠（目标边界 t_hi > t_lo）
    ov_lat = np.zeros((len(target_lat), len(source_lat)))
    for i in range(len(target_lat)):
        t_hi, t_lo = t_edges[i], t_edges[i + 1]
        ov_lat[i] = np.maximum(0.0, np.minimum(t_hi, s_top) - np.maximum(t_lo, s_bot))

    # 经度方向交叠（目标格中心 target_lon，半宽 target_dlon/2；源格同理，wrap 到 360）
    half_t = (360.0 / len(target_lon)) / 2.0
    half_s = source_dlon / 2.0
    dlon = np.abs(target_lon[:, None] - source_lon[None, :])
    dlon = np.minimum(dlon, 360.0 - dlon)
    ov_lon = np.maximum(0.0, (half_t + half_s) - dlon)

    cos_s = np.cos(np.deg2rad(source_lat))
    return ov_lat[:, None, :, None] * ov_lon[None, :, None, :] * cos_s[None, None, :, None]


def write_sra(out_path: Path, kcode: int, field: np.ndarray) -> None:
    """按 ExoPlaSim randomcontinents.writeSRA 的文本格式写 .sra。

    头 8 个整数：kcode, 0, 20170927, 0, NLON, NLAT, 0, 0；随后每行 8 个 %9.3f。
    field 形状 (NLAT, NLON)，第 0 行最北。
    """
    nlat, nlon = field.shape
    # 逐字符对齐 ExoPlaSim 官方 writeSRA（" %11d" 头、" %9.3f" 数据行）。
    # 必须 LF 换行：Windows 上 write_text 默认会写 CRLF，Fortran 读到 ^M 会浮点
    # 异常崩溃（2026-11-30 冒烟实测 rank 1 signal 8 的根因）。
    header = "".join(" %11d" % v for v in [kcode, 0, 20170927, 0, nlon, nlat, 0, 0])
    flat = field.reshape(nlat * nlon)
    lines = []
    for i in range(0, len(flat), 8):
        lines.append("".join(" %9.3f" % v for v in flat[i : i + 8]))
    out_path.write_text(header + "\n" + "\n".join(lines) + "\n", encoding="ascii", newline="\n")


def convert_fields(
    land_frac_src: np.ndarray,
    zatmo_src: np.ndarray,
    src_lat: np.ndarray,
    src_lon: np.ndarray,
    t21_lat: np.ndarray,
    nlon: int = 64,
) -> tuple[np.ndarray, np.ndarray]:
    """任意高程场 → (二值掩膜, 位势地形)，与 convert 同样的散射规则。

    land_frac_src：源网格陆地分数（0~1）；zatmo_src：源网格陆面高程（米）。
    """
    nlat_t = len(t21_lat)
    edges = gaussian_edges(t21_lat)

    dA = np.cos(np.deg2rad(src_lat))[:, None] * np.ones((1, len(src_lon)))
    num_land = np.zeros((nlat_t, nlon))
    num_elev = np.zeros((nlat_t, nlon))
    den = np.zeros((nlat_t, nlon))
    tj = ((src_lon + 180.0) // (360.0 / nlon)).astype(int) % nlon
    for r in range(land_frac_src.shape[0]):
        # 含这个纬度的目标行。2026-12-05 之前写的是 side="right" 再减 1，每个源行都落到
        # 偏北一格的行里（1° 网格 180 行错了 173 行），最南那一行永远是海：所有本地模拟
        # 用的大陆整体偏北约 600 公里，南极极点那里是一片海。陆占比、二值、单位这些
        # 检查挪一行都不变，所以一直没查出来；行对应由 tests/unit/test_make_bc_rows.py 守。
        ti = int(np.searchsorted(-edges[1:], -src_lat[r], side="left"))
        ti = min(max(ti, 0), nlat_t - 1)
        for c in range(land_frac_src.shape[1]):
            t = (ti, tj[c])
            den[t] += dA[r, c]
            num_land[t] += dA[r, c] * land_frac_src[r, c]
            num_elev[t] += dA[r, c] * land_frac_src[r, c] * zatmo_src[r, c]

    land_frac = np.where(den > 0, num_land / np.maximum(den, 1e-12), 0.0)
    land_frac = np.clip(land_frac, 0.0, 1.0)
    # 二值化 + 陆地高程截 0 + 位势换算，理由同 convert（见 convert 内注释）。
    is_land = land_frac > 0.5
    # 陆地部分的面积加权平均高程：除数是陆地部分的面积权重，不是整格的（陆地加海洋）。
    # 2026-12-05 之前除的是整格，陆地占 60% 的格山地只写了真实高度的 60%（现代地球的
    # 安第斯山 2900 米写成了 1600 米），和降尺度里"减去粗格陆地平均高程"的做法也对不上。
    elev_land = np.where(num_land > 1e-12, num_elev / np.maximum(num_land, 1e-12), 0.0)
    topo = np.where(is_land, np.maximum(elev_land, 0.0), 0.0) * 9.80665
    return is_land.astype(float), topo


def convert(zfile: Path, t21_lat: np.ndarray, nlon: int = 64) -> tuple[np.ndarray, np.ndarray]:
    """论文 Z 文件 → (掩膜分数场, 地形场)，形状 (32, 64)，行 0 最北。

    用"源→目标散射"：论文 46 纬行不是均匀 4°（首行中心距 3°），格宽假设会
    系统性失真（2026-11-30 实测 Aurica 陆占比 25.3%→10.7%）。这里不假设源格宽，
    把每个源格当作以中心为点、面积 ∝ cos(lat) 的面积源，散射进覆盖它的目标格。

    2026-12-05 之前行对应差了一格（见 convert_fields），在那之前用这个函数做的
    对账试验，地形都整体偏北一格。
    """
    ds = xr.open_dataset(zfile)
    fgrnd = ds["fgrnd"].values.astype(float)  # (46, 72)，lat 升序 -89→+89
    zatmo = ds["zatmo"].values.astype(float)
    src_lat = ds["lat"].values.astype(float)
    src_lon = ds["lon"].values.astype(float)  # -177.5 起 5°
    ds.close()
    return convert_fields(fgrnd, zatmo, src_lat, src_lon, t21_lat, nlon)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--outdir", default=str(REPO / "datasets/web/.tmp-reconciliation"))
    parser.add_argument("--indir", default=str(INPUT))
    parser.add_argument("--t21nc", default="", help="ExoPlaSim 包内 T21.nc 的路径（可省，用内置近似坐标）")
    args = parser.parse_args(argv)

    t21_lat = T21_LAT_DEFAULT
    if args.t21nc:
        t21_lat = read_t21_lat_from_nc(args.t21nc)
    print(f"T21 高斯纬度：{t21_lat[0]:.4f} → {t21_lat[-1]:.4f}，{len(t21_lat)} 行")

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    for name, fname in EXPERIMENTS.items():
        zfile = Path(args.indir) / fname
        land_frac, topo = convert(zfile, t21_lat)
        write_sra(outdir / f"{name}_surf_0172.sra", 172, land_frac)
        write_sra(outdir / f"{name}_surf_0129.sra", 129, topo)
        print(
            f"{name}: 全球陆地面积占比 {land_frac.mean() * 100:.1f}%（不加权），"
            f"陆上最大高程 {topo.max():.0f} m，已写 {outdir}/{name}_surf_0*.sra"
        )
    # 同时写一份作业清单，这两个终点可以用批跑队列重跑（和 28 片同一套做法），重做对账报告。
    # 论文地形下的现代对照不写进去：队列里的 modern_ctrl 是 modern_control.py 用 ETOPO 地形做的那一片。
    from science.climate_reconciliation.run_experiments import EXPERIMENTS as RUNS

    jobs = [{"name": name, "time_ma": {"aurica_250f": 250, "amasia_200f": 200}[name],
             "flux": RUNS[name][0], "bcdir": str(outdir).replace("\\", "/")}
            for name in ("aurica_250f", "amasia_200f")]
    (outdir / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
