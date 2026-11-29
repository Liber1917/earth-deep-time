"""读取 Way et al. (2021) 的存档（OSF 项目 4yxnk）。

存档是一个 zip，里面的 NetCDF 是 classic 格式。这里直接从 zip 里按成员读取，不解压到磁盘，
原始文件保持只读。实验名单在 science/ingestion/sources.py。

这份存档里每个实验只有一个"端点"：超大陆成型之后的平衡气候，没有时间序列。
"""

from __future__ import annotations

import io
import zipfile

import numpy as np
import xarray as xr

from science.ingestion.sources import WAY_EXPERIMENTS
from science.units import is_missing, parse_model_unit

ARCHIVE_ROOT = "The_climates_of_Earths_next_supercontinent/"
N_LAT, N_LON = 46, 72

# 模式网格的纬度带：两头各一条 2 度宽的带，中间 44 条 4 度宽的带。
# 格点中心写在 INPUT_FILES 的边界条件文件里（-89, -86 … 86, 89）。
# AIJ 输出文件里的 lat 坐标却写成 -90 … 90 的均匀数列，那不是格点中心，不能直接用。
# 这个划分可以用文件自带的格点面积 axyp 核对，见 tests/scientific_validation。
LAT_CENTRES_DEG = np.array([-89.0] + [-86.0 + 4.0 * k for k in range(44)] + [89.0])
LAT_EDGES_DEG = np.concatenate([[-90.0], LAT_CENTRES_DEG[1:-1] - 2.0, [88.0, 90.0]])
LON_EDGES_DEG = -180.0 + 5.0 * np.arange(N_LON + 1)
LON_CENTRES_DEG = 0.5 * (LON_EDGES_DEG[:-1] + LON_EDGES_DEG[1:])


def experiment(n: int) -> dict:
    for entry in WAY_EXPERIMENTS:
        if entry["n"] == n:
            return entry
    raise KeyError(f"没有编号为 {n} 的实验")


def with_cell_centres(ds: xr.Dataset) -> xr.Dataset:
    """把数据集里的经纬度坐标换成真实的格点中心。别的尺寸的坐标原样保留。"""
    if ds.sizes.get("lat") == N_LAT:
        ds = ds.assign_coords(lat=("lat", LAT_CENTRES_DEG))
    if ds.sizes.get("lon") == N_LON:
        ds = ds.assign_coords(lon=("lon", LON_CENTRES_DEG))
    return ds


def read_member(archive: zipfile.ZipFile, member: str) -> xr.Dataset:
    """从 zip 里读一个 NetCDF 成员，返回的数据集已经带上正确的格点中心。"""
    raw = archive.read(ARCHIVE_ROOT + member)
    return with_cell_centres(xr.open_dataset(io.BytesIO(raw), engine="scipy"))


def physical_values(ds: xr.Dataset, name: str) -> np.ndarray:
    """取出一个二维变量，缺失值写成 NaN。

    单位带比例或偏移的变量（比如 slp 的 "mb-1000"）会直接报错，不悄悄导出。
    """
    da = ds[name]
    unit = parse_model_unit(da.attrs.get("units"))
    if not unit.is_identity:
        raise ValueError(f"{name} 的单位是 {da.attrs.get('units')!r}，需要人工确认，不能自动导出")
    values = np.asarray(da.values, dtype=float)
    return np.where(is_missing(values) | ~np.isfinite(values), np.nan, values)


def area_weighted_mean(values, area) -> float:
    """按格点面积求平均。缺失值和 NaN 不参与。"""
    v = np.asarray(values, dtype=float).ravel()
    w = np.asarray(area, dtype=float).ravel()
    ok = np.isfinite(v) & ~is_missing(v) & (w > 0)
    return float((v[ok] * w[ok]).sum() / w[ok].sum())
