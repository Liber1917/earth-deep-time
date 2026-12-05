"""地形降尺度：把粗网格（T21，64×32）的逐月气温、降水搬到细网格上，并用高程补细节。

做法（气候统计降尺度的常规做法，和 CHELSA 一类方法的思路相同）：
- 气温：细网格某格的温度 = 它所在粗格的温度 − 递减率 × (这格高程 − 粗格里陆地的平均高程)。
  递减率默认每公里 6.5°C（对流层平均直减率）。
- 降水：默认不动；可选按高程做指数订正（海拔越高越多雨），系数要标明是调出来的。
- 只对"粗格是陆地、细格也是陆地"的格子做；其余格子原样取粗格的值。

注意：补出来的是推算的细节，不是模式算出来的。用之前要在今天的地球上验证
（validate_modern_downscale.py），重合度提不上去就不要用。
"""

from __future__ import annotations

import numpy as np


def coarse_cell_index(lat_coarse: np.ndarray, lon_coarse: np.ndarray,
                      lat_fine: np.ndarray, lon_fine: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """细网格每个格心落在哪个粗格里。粗格纬度取高斯格（用相邻中心的中点分界），
    经度等间距。返回 (行索引, 列索引)，形状都是 (细网格纬度数, 细网格经度数)。"""
    edges = np.concatenate([[90.0], (lat_coarse[:-1] + lat_coarse[1:]) / 2.0, [-90.0]])  # 降序
    ascending = -edges[1:]
    row = np.clip(np.searchsorted(ascending, -np.asarray(lat_fine, dtype=float), side="left"), 0, len(lat_coarse) - 1)
    dlon = 360.0 / len(lon_coarse)
    half = dlon / 2.0
    x = (np.asarray(lon_fine, dtype=float) + 180.0) % 360.0
    col = (np.floor(((x + half) % 360.0) / dlon).astype(int)) % len(lon_coarse)
    return row[:, None] * np.ones(len(lon_fine), dtype=int), np.ones(len(lat_fine), dtype=int)[:, None] * col


def coarse_land_mean_elevation(z_fine: np.ndarray, lat_fine: np.ndarray, row_idx: np.ndarray, col_idx: np.ndarray,
                               nlat_coarse: int, nlon_coarse: int) -> tuple[np.ndarray, np.ndarray]:
    """每个粗格里细网格陆地的面积加权平均高程，以及这样的陆地格有几个。

    返回的一维数组长度是 纬度数×经度数；没有陆地格的粗格平均高程为 NaN。
    """
    w = np.cos(np.deg2rad(np.asarray(lat_fine, dtype=float)))[:, None] * np.ones((1, z_fine.shape[1]))
    land = z_fine > 0
    flat = (row_idx * nlon_coarse + col_idx)[land]
    n = nlat_coarse * nlon_coarse
    total = np.bincount(flat, weights=w[land], minlength=n)
    count = np.bincount(flat, minlength=n)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(total > 0, np.bincount(flat, weights=(w * z_fine)[land], minlength=n) / total, np.nan)
    return mean, count  # 都是一维，下标是 行×粗网格经度数+列


def downscale(tas_m: np.ndarray, pr_m: np.ndarray, row_idx: np.ndarray, col_idx: np.ndarray,
              land_coarse: np.ndarray, z_fine: np.ndarray, coarse_mean: np.ndarray,
              nlat_coarse: int, nlon_coarse: int, lapse_k_per_km: float = 6.5,
              precip_per_km: float = 0.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """粗网格逐月气温 (12, 纬, 经)、降水（同形状）→ 细网格逐月气温、降水，以及"可用的细格"掩膜。

    precip_per_km 是降水的订正系数：降水 × exp(系数 × 高程差公里数)。0 表示不动。
    """
    flat = row_idx * nlon_coarse + col_idx
    t = tas_m.reshape(len(tas_m), -1)[:, flat].reshape(len(tas_m), *flat.shape)
    p = pr_m.reshape(len(pr_m), -1)[:, flat].reshape(len(pr_m), *flat.shape)
    mean_flat = coarse_mean.reshape(-1)
    usable = land_coarse.reshape(-1)[flat] & (z_fine > 0) & np.isfinite(mean_flat[flat])
    dz_km = np.where(usable, (z_fine - mean_flat[flat]) / 1000.0, 0.0)
    t = t - lapse_k_per_km * dz_km[None]
    if precip_per_km:
        p = p * np.exp(precip_per_km * dz_km[None])
    return t, p, usable
