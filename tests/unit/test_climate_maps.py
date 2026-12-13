"""给设定用的成图（climate_maps）：色标的插值和截断、投影出图时地图内外的像素、分类图和连续量的取样。"""

from __future__ import annotations

import numpy as np
import pytest

from science.climate_downscaling import climate_maps as cm


def test_colormap_interpolates_and_clips():
    rgb = cm.colormap(np.array([-5.0, 0.0, 5.0, 10.0, 15.0]), [(0, (0, 0, 0)), (10, (100, 200, 50))])
    np.testing.assert_allclose(rgb, [[0, 0, 0], [0, 0, 0], [50, 100, 25], [100, 200, 50], [100, 200, 50]])


def test_legend_covers_the_data():
    """色标两头要把 250 Ma 终点上的数都包住，不然图上会有一片看不出差别的颜色（2026-12-13 实测：
    7 月气温低到零下 65 度、高到 50 度，年降水 0 到 3300 毫米，月降水最多 430 毫米）。"""
    for name, (low, high) in (("tsurf_m07", (-66.0, 53.5)), ("tsurf", (-44.0, 54.0)), ("prec", (0.0, 3300.0)),
                              ("prec_m01", (0.0, 430.0)), ("prec_m07", (0.0, 320.0))):
        anchors = cm.LAYER_INFO[name][0]
        assert anchors[0][0] <= low and anchors[-1][0] >= high, f"{name} 的色标包不住数据"


def test_terrain_layer_is_height_colours_without_any_climate():
    """纯地形图：陆地按高度上色（网页地形图层的那条色带），海和主图里一样按深度上色，没有气候的颜色。"""
    from science.climate_downscaling.hero_map import OCEAN_DEEP, OCEAN_SHALLOW
    from science.colormap import LAND_HEIGHT_M

    z = np.full((cm.NLAT, cm.NLON), -3000.0, dtype=np.float32)  # 山体阴影按真实网格的纬度算，只能用整张网格
    z[900:920, 1800:1830] = 200.0  # 赤道上的平地（高于 0 米才是陆地）
    z[905:915, 1808:1822] = 4000.0  # 高原
    z[907:910, 1812:1816] = 8000.0  # 山顶
    rgb = cm.terrain_field(z, shade=0.3)
    stops = list(LAND_HEIGHT_M.stops)
    assert rgb.dtype == np.float32 and rgb.shape == z.shape + (3,)
    np.testing.assert_allclose(rgb[902, 1802], cm.colormap(np.float32(200.0), stops), atol=1)  # 平地的明暗系数是 1，颜色就是色带上的
    np.testing.assert_allclose(rgb[910, 1809], cm.colormap(np.float32(4000.0), stops), atol=1)
    np.testing.assert_allclose(rgb[908, 1813], cm.colormap(np.float32(8000.0), stops), atol=1)
    np.testing.assert_allclose(rgb[100, 100], (np.array(OCEAN_SHALLOW) + np.array(OCEAN_DEEP)) / 2, atol=1)  # 3000 米深：两种海色的正中


def test_render_draws_inside_the_map_and_leaves_the_rest():
    pyproj = pytest.importorskip("pyproj")
    red, blue = np.array([255, 0, 0], dtype=np.float32), np.array([0, 0, 255], dtype=np.float32)
    categorical = np.zeros((cm.NLAT, cm.NLON, 3), dtype=np.float32)
    categorical[: cm.NLAT // 2] = red  # 北半球红、南半球蓝
    categorical[cm.NLAT // 2:] = blue
    continuous = np.repeat(np.linspace(0, 255, cm.NLON, dtype=np.float32)[None, :, None], 3, axis=2)
    continuous = np.repeat(continuous, cm.NLAT, axis=0)
    canvases, (width, height) = cm.render({"koppen": categorical, "tsurf": continuous}, width=120, supersample=2, band_rows=16)
    assert height == round(120 * float(pyproj.Proj(proj="natearth")(0.0, 90.0)[1]) / float(pyproj.Proj(proj="natearth")(180.0, 0.0)[0]))
    koppen = canvases["koppen"].astype(int)
    np.testing.assert_array_equal(koppen[0, 0], cm.OUT_OF_MAP.astype(int))  # 画布的角在地图外
    middle = koppen[height // 2 - 6: height // 2 + 6, width // 2 - 6: width // 2 + 6].reshape(-1, 3).mean(axis=0)
    np.testing.assert_allclose(middle, [127.5, 0, 127.5], atol=3)  # 赤道上红蓝各一半（抗锯齿把两色平均）
    top = koppen[height // 4, width // 2]
    bottom = koppen[3 * height // 4, width // 2]
    np.testing.assert_array_equal(top, [255, 0, 0])
    np.testing.assert_array_equal(bottom, [0, 0, 255])
    # 连续量：双线性插值。经向是线性渐变，取赤道上几列，应该单调上升，相邻两列差不到 3
    row = canvases["tsurf"][height // 2].astype(int)
    inside = np.flatnonzero((np.abs(row - cm.OUT_OF_MAP.astype(int)).sum(axis=1) > 0))
    assert inside.size > 60, "地图里的像素太少，这个测试没考到东西"
    red_channel = row[inside[5]: inside[-5], 0]
    assert (np.diff(red_channel) >= -3).all() and red_channel.max() - red_channel.min() > 150
