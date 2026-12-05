"""气候批跑产物的公共信息：输出目录、算法说明、平衡情况，以及读输出时要共同遵守的几条约定。

批跑（run_climate_jobs.py --co2-ramp）把每片的结果放在
    <RUNS_DIR>/<作业名>/output/recon_<作业名>.nc
收尾脚本（collect、植被、距平视图、纬向剖线）都从这里取目录和说明文字，避免各写一份。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from science.climate_reconciliation.run_climate_jobs import CALENDAR_NOTE, effective_config

__all__ = ["CALENDAR_NOTE", "effective_config", "RUNS_DIR", "METHOD_NOTE", "MODEL_MONTH_IS_CALENDAR",
           "to_calendar_months", "read_months", "december_month_index", "true_longitudes", "balance_note",
           "bc_land_mask_path", "read_sra_mask", "sra_land_cells", "check_land_mask"]

RUNS_DIR = Path("E:/Temp/edt/bc/runs_final")

METHOD_NOTE = (
    "气候是本地轻量模式 ExoPlaSim 3.4.2 算的：分辨率 T21（全球 64×32 格，一格约 600 公里），"
    "海洋只有混合层。先在高二氧化碳下起步，再逐步降到 285.2 ppmv，最后 30 年平衡、取末 10 年平均。"
)

MODEL_MONTH_IS_CALENDAR = (10, 11, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9)
"""把模式顺序的逐月场排成日历顺序（下标 0 是 1 月）要取的下标。

PlaSim 的一年从春分开始：输出文件里的第 1 个月是 3 月，第 4 个月是夏至所在的 6 月，
第 10 个月是 12 月，第 11、12 个月是 1 月、2 月。2026-12-05 从输出里的太阳天顶角反推
每个月的太阳赤纬才发现这一点。在那之前，逐月贴图和柯本分类都把第 1 个月当成 1 月，
季节整体错了两个月，按季节判别的气候型（夏干、冬干）也跟着错。
读逐月场一律用 read_months，不要直接读变量。
月份约定和实际生效的配置（effective_config）定义在 run_climate_jobs.py 里：
批跑在 WSL 的 venv 里单独运行，那个文件不能依赖仓库的其它模块。
"""


def to_calendar_months(field) -> np.ndarray:
    """把模式顺序的逐月场排成日历顺序（第 0 维是月，排完下标 0 是 1 月）。

    第 0 维不是 12 的场（年平均、没有月维的掩膜）原样返回。T21 的纬度、经度分别是 32、64，
    不会和月维混淆。
    """
    field = np.asarray(field)
    if field.ndim >= 1 and field.shape[0] == 12:
        return field[list(MODEL_MONTH_IS_CALENDAR)]
    return field


def read_months(ds, name: str) -> np.ndarray:
    """从 ExoPlaSim 输出里读一个场（转成浮点数）；带月维的排成日历顺序，下标 0 是 1 月。"""
    return to_calendar_months(np.asarray(ds.variables[name][:], dtype=float))


def true_longitudes(nlon: int = 64) -> np.ndarray:
    """模式输出各列真正对应的经度（带的中心）：第 j 列是从 -180 度往东数的第 j 条带。

    输出文件里的 lon 坐标是 (0, 5.625, 11.25, …)，那是模式自己的经度编号。地形是按下标
    放进去的（边界条件的第 j 列是 -180 度往东的第 j 条带），模式读进去、写出来都不换位置，
    所以各列的真实经度和 lon 坐标差 177 度。按坐标把气候画回地图是对的错不了的，
    但拿 lon 坐标去对真实地图就错了：2026-12-05 之前，"今天地球上验证"的脚本就是这么比的，
    等于把模式地图转了半圈再和真实分区图比，报出来的重合度不能用。
    凡是要知道某一列在真实世界的哪里，都用这个函数，不要用文件里的 lon。
    """
    dlon = 360.0 / nlon
    return -180.0 + dlon * (np.arange(nlon) + 0.5)


def december_month_index(czen: np.ndarray) -> int:
    """从输出里的 czen（太阳天顶角余弦的月平均）判断第几个输出月是 12 月（从 0 数）。

    做法：对每个输出月，找一个太阳赤纬，让"各纬圈的日平均 cos(天顶角)"和输出最吻合；
    赤纬最负的那个月就是冬至所在的 12 月。正常的输出返回 9（第 10 个输出月）。
    模式的轨道配置要是变了，一年从哪天开始也可能跟着变，所以每片都要查。
    czen 形状 (12, 32, 64)，纬度从北到南（T21 的高斯纬度）。
    """
    _x, _w = np.polynomial.legendre.leggauss(32)
    phi = np.degrees(np.arcsin(_x[::-1]))
    phi = np.deg2rad(phi)[:, None]
    czen = np.asarray(czen, dtype=float)
    if czen.ndim != 3 or czen.shape[1:] != (32, 64):
        raise ValueError(f"czen 的形状应该是 (12, 32, 64)，实际是 {czen.shape}")
    zonal = czen.mean(axis=2).T  # (32 个纬圈, 12 个月)
    deltas = np.linspace(-0.5, 0.5, 401)  # 弧度，约 ±28.6 度
    x = -np.tan(phi) * np.tan(deltas)[None, :]
    h0 = np.arccos(np.clip(x, -1.0, 1.0))
    model = (np.sin(phi) * np.sin(deltas)[None, :] * h0
             + np.cos(phi) * np.cos(deltas)[None, :] * np.sin(h0)) / np.pi  # (纬圈, 候选赤纬)
    best = [float(deltas[int(np.argmin(((model - zonal[:, m : m + 1]) ** 2).sum(axis=0)))]) for m in range(12)]
    return int(np.argmin(best))


def balance_note(nc_path: Path) -> str:
    """读输出文件里的残余趋势，写成一句说明。没有这个属性的旧文件返回空串。"""
    import netCDF4

    with netCDF4.Dataset(nc_path) as ds:
        if "residual_trend_C_per_year" not in ds.ncattrs():
            return ""
        trend = float(ds.getncattr("residual_trend_C_per_year"))
    size = abs(trend)
    if size < 0.02:
        how = "基本不再变化"
    elif size < 0.1:
        how = "还有小幅变化"
    else:
        how = "还在明显漂移，没有完全算稳"
    return f"平衡情况：取平均的这 10 年里，全球平均地表气温每年还变化约 {trend:+.2f}°C，{how}。"


def bc_land_mask_path(job: dict) -> Path:
    """这片作业该用的地形文件（陆海掩膜）在本机的路径。作业清单里写的是 WSL 路径。"""
    bcdir = job["bcdir"].replace("/mnt/e/", "E:/")
    return Path(bcdir) / f"{job['name']}_surf_0172.sra"


def read_sra_mask(path: Path) -> np.ndarray:
    """读 .sra 掩膜文件，返回 (32, 64) 的海陆掩膜，第 0 行最北。"""
    lines = Path(path).read_text(encoding="ascii").splitlines()
    values = np.array([float(token) for line in lines[1:] for token in line.split()])
    if values.size != 32 * 64:
        raise ValueError(f"{path} 里有 {values.size} 个值，不是 64×32")
    return values.reshape(32, 64) > 0.5


def sra_land_cells(path: Path) -> int:
    """数一数 .sra 掩膜文件里有几个陆地格（大于 0.5）。"""
    return int(read_sra_mask(path).sum())


def check_land_mask(nc_path: Path, job: dict) -> int:
    """模拟输出里的海陆掩膜必须和这片该用的地形文件逐格相同，不相同就停。返回陆地格数。

    只比陆地格数不够：镜像、错开一格查不出来，现代地球附近的地形（683 格）和模式默认地球
    （674 格）也只差几个格。
    PLASIM 找不到地形文件时会静默用默认地球继续跑（2026-12-03 之前有 26 片就是这样跑的，
    输出里 674 个陆地格，全是同一张默认地球地图，当时没有被发现）。
    """
    import netCDF4

    expected = read_sra_mask(bc_land_mask_path(job))
    with netCDF4.Dataset(nc_path) as ds:
        got = np.asarray(ds.variables["lsm"][:], dtype=float)
    if got.ndim == 3:
        got = got[0]
    got = got > 0.5
    if got.shape != expected.shape:
        raise SystemExit(f"{job['name']}：输出里的掩膜形状是 {got.shape}，地形文件是 {expected.shape}，对不上。")
    diff = int((got != expected).sum())
    if diff > 2:
        raise SystemExit(
            f"{job['name']}：模拟输出里的海陆掩膜和这片该用的地形文件有 {diff} 个格对不上"
            f"（输出 {int(got.sum())} 个陆地格，地形文件 {int(expected.sum())} 个）。"
            "多半是模式没用上指定的地形，或者读进去时错了位，这片不能用。")
    return int(got.sum())
