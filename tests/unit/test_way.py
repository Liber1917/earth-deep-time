import numpy as np
import pytest
import xarray as xr

from science.climate import way
from science.raster import block_upscale

COORDS = {"lat": way.LAT_CENTRES_DEG, "lon": way.LON_CENTRES_DEG}


def test_latitude_bands_are_two_degrees_at_the_poles_and_four_elsewhere():
    widths = np.diff(way.LAT_EDGES_DEG)
    assert widths[0] == 2 and widths[-1] == 2
    assert (widths[1:-1] == 4).all()
    assert len(way.LAT_EDGES_DEG) == way.N_LAT + 1
    assert way.LAT_EDGES_DEG[0] == -90 and way.LAT_EDGES_DEG[-1] == 90
    inside = (way.LAT_CENTRES_DEG > way.LAT_EDGES_DEG[:-1]) & (way.LAT_CENTRES_DEG < way.LAT_EDGES_DEG[1:])
    assert inside.all()


def test_longitude_cells_are_five_degrees_wide_and_centred_on_half_degrees():
    assert len(way.LON_EDGES_DEG) == way.N_LON + 1
    assert way.LON_CENTRES_DEG[0] == -177.5 and way.LON_CENTRES_DEG[-1] == 177.5
    assert (np.diff(way.LON_EDGES_DEG) == 5).all()


def test_cell_centres_replace_the_uniform_latitude_label():
    # AIJ 文件把纬度写成 -90, -86 … 90 的均匀数列；要换成真实的格点中心
    ds = xr.Dataset({"tsurf": (("lat", "lon"), np.zeros((46, 72)))},
                    coords={"lat": np.arange(-90, 91, 4.0), "lon": way.LON_CENTRES_DEG})
    fixed = way.with_cell_centres(ds)
    assert fixed.lat.values[[0, 1, -1]].tolist() == [-89.0, -86.0, 89.0]
    assert ds.lat.values[0] == -90  # 原数据集不被改动


def test_area_weighted_mean_skips_missing_values():
    values = np.array([[1.0, -1e30], [3.0, 5.0]])
    area = np.array([[1.0, 100.0], [1.0, 1.0]])
    assert way.area_weighted_mean(values, area) == pytest.approx(3.0)


def test_physical_values_rejects_units_that_need_manual_conversion():
    ds = xr.Dataset({"slp": (("lat", "lon"), np.zeros((46, 72)), {"units": "mb-1000"})}, coords=COORDS)
    with pytest.raises(ValueError):
        way.physical_values(ds, "slp")


def test_physical_values_turns_the_undeclared_fill_value_into_nan():
    ds = xr.Dataset({"sst": (("lat", "lon"), np.full((46, 72), -1e30), {"units": "C"})}, coords=COORDS)
    assert np.isnan(way.physical_values(ds, "sst")).all()


def test_block_upscale_gives_every_cell_an_exact_block():
    values = np.arange(144).reshape(2, 72)  # 北边一行是 72 到 143
    out = block_upscale(values, [-90.0, 0.0, 90.0], way.LON_EDGES_DEG, 720, 360)
    assert out.shape == (360, 720)
    assert (out[:180] == values[1][np.arange(720) // 10][None, :]).all()
    assert (out[180:] == values[0][np.arange(720) // 10][None, :]).all()


def test_block_upscale_on_the_way_grid_uses_the_real_band_heights():
    values = np.arange(46)[:, None] * np.ones((1, 72))
    out = block_upscale(values, way.LAT_EDGES_DEG, way.LON_EDGES_DEG, 72, 720)
    assert out.shape == (720, 72)
    rows_per_band = [int((out[:, 0] == k).sum()) for k in range(46)]
    assert rows_per_band[0] == 8 and rows_per_band[-1] == 8  # 2 度的带，每行 0.25 度
    assert set(rows_per_band[1:-1]) == {16}  # 4 度的带
    assert out[0, 5] == 45 and out[-1, 5] == 0  # 贴图最北一行是最北边那条带
