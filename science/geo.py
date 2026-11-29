"""经纬度和三维坐标的换算。整个项目只在这里做这一种换算，免得各处约定不一。

约定用右手系，Y 轴指向北极，和 Three.js 球体默认的贴图方向一致：
- 经度 0 度、纬度 0 度在 +X；
- 东经 90 度在 -Z，西经 90 度在 +Z；
- 北纬 90 度在 +Y。

从北极上空看，经度增加是逆时针方向，和地球自西向东转一致。
"""

from __future__ import annotations

import numpy as np

EARTH_MEAN_RADIUS_M = 6_371_000.0


def normalize_lon(lon):
    """把任意经度折算到 [-180, 180)。180 度和 -180 度是同一条经线，统一记成 -180。"""
    lon = np.asarray(lon, dtype=float)
    return ((lon + 180.0) % 360.0) - 180.0


def wrap_delta_lon(lon_a, lon_b):
    """两条经线的最小夹角，范围 [-180, 180)。前者在东边时为正。"""
    return normalize_lon(np.asarray(lon_a, dtype=float) - np.asarray(lon_b, dtype=float))


def lonlat_to_vector(lon, lat):
    """经纬度（单位是度）转成单位向量。"""
    lon = np.deg2rad(np.asarray(lon, dtype=float))
    lat = np.deg2rad(np.asarray(lat, dtype=float))
    lon, lat = np.broadcast_arrays(lon, lat)
    return np.stack([np.cos(lat) * np.cos(lon), np.sin(lat), -np.cos(lat) * np.sin(lon)], axis=-1)


def vector_to_lonlat(vector):
    """单位向量转回 (经度, 纬度)，单位是度。"""
    v = np.asarray(vector, dtype=float)
    lat = np.rad2deg(np.arcsin(np.clip(v[..., 1], -1.0, 1.0)))
    lon = np.rad2deg(np.arctan2(-v[..., 2], v[..., 0]))
    return normalize_lon(lon), lat


def equirect_pixel_to_lonlat(col, row, width, height):
    """等距圆柱投影贴图上某个像素的中心对应哪个经纬度。

    贴图约定：第 0 行在最北边，第 0 列是 -180 度经线，每度占同样多的像素。
    """
    lon = -180.0 + (np.asarray(col, dtype=float) + 0.5) * 360.0 / width
    lat = 90.0 - (np.asarray(row, dtype=float) + 0.5) * 180.0 / height
    return lon, lat


def cell_area_m2(lat_bounds, lon_bounds, radius=EARTH_MEAN_RADIUS_M):
    """一组经纬度格子的面积，单位平方米。两个参数形状都是 (N, 2)，单位是度。

    把地球当球体。格子南北两条边是纬线，东西两条边是经线。
    """
    lat = np.deg2rad(np.asarray(lat_bounds, dtype=float))
    lon = np.deg2rad(np.asarray(lon_bounds, dtype=float))
    return radius**2 * (lon[..., 1] - lon[..., 0]) * (np.sin(lat[..., 1]) - np.sin(lat[..., 0]))
