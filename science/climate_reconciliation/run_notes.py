"""气候批跑产物的公共信息：输出目录、算法说明、平衡情况。

批跑（run_climate_jobs.py --co2-ramp）把每片的结果放在
    <RUNS_DIR>/<作业名>/output/recon_<作业名>.nc
收尾脚本（collect、植被、距平视图、纬向剖线）都从这里取目录和说明文字，避免各写一份。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

RUNS_DIR = Path("E:/Temp/edt/bc/runs_final")

METHOD_NOTE = (
    "气候是本地轻量模式 ExoPlaSim 3.4.2 算的：分辨率 T21（全球 64×32 格，一格约 600 公里），"
    "海洋只有混合层。先在高二氧化碳下起步，再逐步降到 285.2 ppmv，最后 30 年平衡、取末 10 年平均。"
)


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


def sra_land_cells(path: Path) -> int:
    """数一数 .sra 掩膜文件里有几个陆地格（大于 0.5）。"""
    lines = Path(path).read_text(encoding="ascii").splitlines()
    return sum(1 for line in lines[1:] for token in line.split() if float(token) > 0.5)


def check_land_mask(nc_path: Path, job: dict) -> None:
    """模拟输出里的陆地格数必须和这片该用的地形文件对得上，对不上就停。

    PLASIM 找不到地形文件时会静默用默认地球继续跑（2026-12-03 之前有 26 片就是这样跑的，
    输出里 674 个陆地格，全是同一张默认地球地图，当时没有被发现）。
    """
    import netCDF4

    expected = sra_land_cells(bc_land_mask_path(job))
    with netCDF4.Dataset(nc_path) as ds:
        lsm = np.asarray(ds.variables["lsm"][:], dtype=float)
    if lsm.ndim == 3:
        lsm = lsm[0]
    got = int((lsm > 0.5).sum())
    if abs(got - expected) > max(2, round(expected * 0.02)):
        raise SystemExit(
            f"{job['name']}：模拟输出里有 {got} 个陆地格，这片该用的地形文件有 {expected} 个，"
            "对不上。多半是模式没用上指定的地形（会静默退回默认地球），这片不能用。")
    return got
