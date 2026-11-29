"""栅格的坐标约定。项目内部统一成：第 0 行在最南边，纬度从下往上涨。"""

from __future__ import annotations

import numpy as np
from affine import Affine

from science.geo import normalize_lon


def to_south_up(values, transform):
    """如果第 0 行在最北边，就上下翻转。返回 (数组, 新的 transform)。

    只处理不倾斜的地理栅格（行列和经纬线对齐）。
    """
    if transform.b != 0 or transform.d != 0:
        raise ValueError("只支持不倾斜的栅格")
    values = np.asarray(values)
    if transform.e >= 0:
        return values, transform
    rows = values.shape[-2]
    # 原来最南边那一行变成第 0 行，起点要落在它的南边缘上
    flipped = Affine(transform.a, 0.0, transform.c, 0.0, -transform.e, transform.f + transform.e * rows)
    return values[..., ::-1, :], flipped


def cell_centres(transform, shape):
    """每个格子的中心坐标。返回 (经度数组, 纬度数组)，形状是 (列数,) 和 (行数,)。"""
    rows, cols = shape[-2], shape[-1]
    xs = transform.c + (np.arange(cols) + 0.5) * transform.a
    ys = transform.f + (np.arange(rows) + 0.5) * transform.e
    return xs, ys


def close_longitude_seam(values, xs):
    """让栅格在 180 度经线处首尾相接，贴到球上才不会留缝。

    首列在 -180 度、末列不在 +180 度时，把首列复制到末尾。其它情况原样返回：
    已经闭合的、格子中心从 -177.5 度开始的、不是从 -180 度开始的，都不需要处理。
    """
    values = np.asarray(values)
    xs = np.asarray(xs, dtype=float)
    if abs(normalize_lon(xs[0]) + 180.0) > 1e-9 or abs(xs[-1] - 180.0) < 1e-9:
        return values, xs
    return np.concatenate([values, values[..., :1]], axis=-1), np.append(xs, 180.0)


def block_upscale(values, lat_edges, lon_edges, width, height):
    """把格点数据铺到等距圆柱投影贴图上，每个格子铺成一个色块，不做任何平滑。

    values 的第 0 行在最南边；lat_edges、lon_edges 是格子的边界，单位是度。
    不平滑是有意的：给粗网格做插值，等于编造出并不存在的细节。
    """
    values = np.asarray(values)
    row_lat = 90.0 - (np.arange(height) + 0.5) * 180.0 / height  # 贴图第 0 行在最北
    col_lon = -180.0 + (np.arange(width) + 0.5) * 360.0 / width
    # values 本身南在上，所以最北那条带就是它最后一行，直接用带子的编号当行号
    rows = np.searchsorted(lat_edges, row_lat, side="right") - 1
    cols = np.searchsorted(lon_edges, col_lon, side="right") - 1
    if rows.min() < 0 or rows.max() >= values.shape[-2] or cols.min() < 0 or cols.max() >= values.shape[-1]:
        raise ValueError("贴图上有像素落在了格子范围之外")
    return values[..., rows[:, None], cols[None, :]]
