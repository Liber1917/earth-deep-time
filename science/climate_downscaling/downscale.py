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
    经度等间距。返回 (行索引, 列索引)，形状都是 (细网格纬度数, 细网格经度数)。

    粗格的第 j 列是从 -180 度往东的第 j 条带（边界在 -180 度加 5.625 度的整数倍上），
    只看 lon_coarse 有几列，不看它的数值：输出文件里的 lon 坐标和各列的真实经度差 177 度
    （见 run_notes.true_longitudes）。2026-12-05 以前这里按"以 -180 度加 5.625 度整数倍为中心"
    归并，等于把每条带西半边的气候安到了东半边，错开半格。
    """
    edges = np.concatenate([[90.0], (lat_coarse[:-1] + lat_coarse[1:]) / 2.0, [-90.0]])  # 降序
    ascending = -edges[1:]
    row = np.clip(np.searchsorted(ascending, -np.asarray(lat_fine, dtype=float), side="left"), 0, len(lat_coarse) - 1)
    dlon = 360.0 / len(lon_coarse)
    col = (np.floor(((np.asarray(lon_fine, dtype=float) + 180.0) % 360.0) / dlon).astype(int)) % len(lon_coarse)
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


def _adjust(t: np.ndarray, p: np.ndarray, usable: np.ndarray, dz_km: np.ndarray, lapse_k_per_km: float,
            precip_per_km: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """气温按高程差做递减率订正，降水按高程做指数订正（系数为 0 时不动）。"""
    t = t - lapse_k_per_km * np.where(usable, dz_km, 0.0)[None]
    if precip_per_km:
        p = p * np.exp(precip_per_km * np.where(usable, dz_km, 0.0)[None])
    return t, p, usable


def fill_from_land(field: np.ndarray, land: np.ndarray) -> np.ndarray:
    """粗格的海洋格取最近陆地格的值，逐圈向外推。field 形状 (12, 纬, 经)。

    只为给海岸线上"模式算成海、地形却是陆"的窄边找气候，以及让随后的插值不在海岸边
    被海洋气候稀释。真正的海洋格的值在这里会被改掉，所以只能用在插值用的副本上。
    """
    from scipy import ndimage

    known = np.where(land[None], field, np.nan)
    for _ in range(field.shape[1] + field.shape[2]):
        todo = np.isnan(known)
        if not todo.any():
            break
        total = np.pad(np.nan_to_num(known, nan=0.0), ((0, 0), (1, 1), (0, 0)))
        count = np.pad(np.isfinite(known).astype(float), ((0, 0), (1, 1), (0, 0)))
        mean = ndimage.uniform_filter(total, size=(1, 3, 3), mode="wrap")[..., 1:-1, :]
        num = ndimage.uniform_filter(count, size=(1, 3, 3), mode="wrap")[..., 1:-1, :]
        grow = todo & (num > 1e-9)
        if not grow.any():
            break
        known[grow] = mean[grow] / num[grow]
    return known


def downscale(tas_m: np.ndarray, pr_m: np.ndarray, row_idx: np.ndarray, col_idx: np.ndarray,
              land_coarse: np.ndarray, z_fine: np.ndarray, coarse_mean: np.ndarray,
              nlat_coarse: int, nlon_coarse: int, lapse_k_per_km: float = 6.5,
              precip_per_km: float = 0.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """粗网格逐月气温 (12, 纬, 经)、降水（同形状）→ 细网格逐月气温、降水，以及"可用的细格"掩膜。

    最近邻取值：细格直接拿它所在粗格的值。气候区的边界是粗格的台阶。
    precip_per_km 是降水的订正系数：降水 × exp(系数 × 高程差公里数)。0 表示不动。
    """
    flat = row_idx * nlon_coarse + col_idx
    t = tas_m.reshape(len(tas_m), -1)[:, flat]
    p = pr_m.reshape(len(pr_m), -1)[:, flat]
    mean_flat = coarse_mean.reshape(-1)
    usable = land_coarse.reshape(-1)[flat] & (z_fine > 0) & np.isfinite(mean_flat[flat])
    dz_km = (z_fine - mean_flat[flat]) / 1000.0
    return _adjust(t, p, usable, dz_km, lapse_k_per_km, precip_per_km)


def bilinear_weights(lat_coarse: np.ndarray, lon_coarse: np.ndarray, lat_fine: np.ndarray, lon_fine: np.ndarray):
    """细网格每个格心在粗网格里做双线性插值时，四个角的（拍平）下标和权重。

    粗格纬度按中心坐标插值（高斯格间距不均匀也没关系），经度首尾相接。
    粗格第 j 列的中心在 -180 度往东第 j 条带的正中（run_notes.true_longitudes），
    和 coarse_cell_index 是同一套约定；不看 lon_coarse 的数值。
    2026-12-05 以前这里用的是文件里的 lon 坐标，插值时经度差了 177 度，
    "先插值再分类重合度从 67% 掉到 40%"的结论就是这么来的，作废。
    """
    lat_c = np.asarray(lat_coarse, dtype=float)
    n = len(lat_c)
    ascending = lat_c[::-1]
    lat_f = np.asarray(lat_fine, dtype=float)
    a = np.clip(np.searchsorted(ascending, lat_f, side="right") - 1, 0, n - 2)
    t = np.clip((lat_f - ascending[a]) / (ascending[a + 1] - ascending[a]), 0.0, 1.0)
    t = np.where(lat_f >= ascending[-1], 1.0, t)  # 最北那一格的中心（和更北）全取最北的格
    row_south, row_north = n - 1 - a, n - 2 - a  # 降序下标：南边的格和北边的格
    nlon = len(lon_coarse)
    dlon = 360.0 / nlon
    x = (np.asarray(lon_fine, dtype=float) + 180.0 - dlon / 2.0) % 360.0  # 离第 0 列中心的角距
    j = np.floor(x / dlon).astype(int)
    u = np.clip(x / dlon - j, 0.0, 1.0)
    col_left, col_right = j % nlon, (j + 1) % nlon

    def combine(rows_1d: np.ndarray, cols_1d: np.ndarray) -> np.ndarray:
        return rows_1d[:, None] * nlon + cols_1d[None, :]

    i00, i01 = combine(row_south, col_left), combine(row_south, col_right)
    i10, i11 = combine(row_north, col_left), combine(row_north, col_right)
    t2, u2 = t[:, None], u[None, :]
    return i00, i01, i10, i11, (1 - t2) * (1 - u2), (1 - t2) * u2, t2 * (1 - u2), t2 * u2


def interp_coarse(field: np.ndarray, weights) -> np.ndarray:
    """按 bilinear_weights 的结果把粗格场插到细网格。field 形状 (12, 粗格纬度数, 粗格经度数)。"""
    flat = field.reshape(len(field), -1)
    i00, i01, i10, i11, w00, w01, w10, w11 = weights
    return flat[:, i00] * w00 + flat[:, i01] * w01 + flat[:, i10] * w10 + flat[:, i11] * w11


def downscale_bilinear(tas_m: np.ndarray, pr_m: np.ndarray, lat_coarse: np.ndarray, lon_coarse: np.ndarray,
                       lat_fine: np.ndarray, lon_fine: np.ndarray, z_fine: np.ndarray,
                       lapse_k_per_km: float = 6.5, precip_per_km: float = 0.0):
    """双线性插值版：气候区的边界是曲线，不是粗格的台阶。

    插值只是让边界好看，不增加信息。调用方应先保证粗格的海洋上已经有合适的值
    （比如用最近陆地格的值填过），否则海岸线会被海洋气候"稀释"。
    返回 (气温, 降水, 可用的细格, 所在粗格的行下标, 列下标)。
    """
    row_idx, col_idx = coarse_cell_index(lat_coarse, lon_coarse, lat_fine, lon_fine)
    nlat, nlon = len(lat_coarse), len(lon_coarse)
    mean, _count = coarse_land_mean_elevation(z_fine, lat_fine, row_idx, col_idx, nlat, nlon)
    weights = bilinear_weights(lat_coarse, lon_coarse, lat_fine, lon_fine)
    t = interp_coarse(tas_m, weights)
    p = interp_coarse(pr_m, weights)
    mean_flat = mean.reshape(-1)[row_idx * nlon + col_idx]
    usable = (z_fine > 0) & np.isfinite(mean_flat)
    dz_km = (z_fine - mean_flat) / 1000.0
    t, p, usable = _adjust(t, p, usable, dz_km, lapse_k_per_km, precip_per_km)
    return t, p, usable, row_idx, col_idx


def smooth_class_map(codes: np.ndarray, size: int) -> np.ndarray:
    """把按粗格铺出来的类别图的台阶边界抹圆，不改变每个格子本来属于哪个粗格。

    做法：每个类别的指示图做一次方形均值滤波，逐格取分数最高的类别。经度方向首尾相接。
    size 是滤波窗口的边长（细网格格数），1 或更小表示不动。

    2026-12-05 曾在今天的地球上和"先双线性插值再分类"比过，报出的结论是插值后
    逐格重合度从 67% 掉到 40%。那个结论作废：当时插值的经度错了 177 度（见
    bilinear_weights），对照模拟的地形也有错。两种做法哪个好，等现代地球对照片
    重跑后重比（ADR-012）。
    """
    from scipy import ndimage

    if size <= 1:
        return codes
    best = np.full(codes.shape, -1.0, dtype=np.float32)
    out = np.zeros(codes.shape, dtype=np.uint8)
    for c in np.unique(codes):
        score = ndimage.uniform_filter((codes == c).astype(np.float32), size=size, mode=["nearest", "wrap"])
        take = score > best
        best[take] = score[take]
        out[take] = c
    return out
