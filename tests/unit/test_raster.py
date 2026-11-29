import numpy as np
import pytest
from affine import Affine
from numpy.testing import assert_allclose

from science.raster import cell_centres, close_longitude_seam, to_south_up

NORTH_UP = Affine(10, 0, -180, 0, -10, 90)  # 10 度一格，左上角在 (-180, 90)，越往下纬度越低


def test_north_up_raster_is_flipped_south_up():
    values = np.arange(18).reshape(2, 9)
    south_up, transform = to_south_up(values, NORTH_UP)
    assert_allclose(south_up, values[::-1])
    assert transform.e == 10
    # 翻转后第 0 行必须还是原来最南边那一行：中心纬度 75，而不是 85
    _, ys = cell_centres(transform, south_up.shape)
    assert_allclose(ys, [75, 85])


def test_south_up_raster_is_returned_unchanged():
    values = np.arange(18).reshape(2, 9)
    south_up = Affine(10, 0, -180, 0, 10, 70)
    out, transform = to_south_up(values, south_up)
    assert out is values
    assert transform is south_up


def test_tilted_rasters_are_rejected():
    with pytest.raises(ValueError):
        to_south_up(np.zeros((2, 2)), Affine(1, 0.1, 0, 0.1, 1, 0))


def test_cell_centres_are_the_middle_of_each_cell():
    # 9 列从 -180 度排到 -90 度：中心是 -175 到 -95
    xs, ys = cell_centres(NORTH_UP, (2, 9))
    assert_allclose(xs, np.arange(-175, -90, 10))
    assert_allclose(ys, [85, 75])


def test_seam_is_closed_by_repeating_the_first_column():
    xs = np.arange(-180, 180, 10)  # 36 列，最后一列在 170 度
    values = np.arange(72).reshape(2, 36)
    closed, closed_xs = close_longitude_seam(values, xs)
    assert closed.shape == (2, 37)
    assert_allclose(closed[:, -1], values[:, 0])
    assert closed_xs[-1] == 180


def test_already_closed_raster_is_left_alone():
    xs = np.arange(-180, 181, 10)  # 37 列，首尾都是 180 度经线
    values = np.zeros((2, 37))
    closed, closed_xs = close_longitude_seam(values, xs)
    assert closed.shape == (2, 37)
    assert len(closed_xs) == 37


def test_cell_centred_raster_is_left_alone():
    xs = np.arange(-177.5, 178, 5)  # 格子中心，没有落在 180 度经线上的列
    values = np.zeros((2, len(xs)))
    closed, closed_xs = close_longitude_seam(values, xs)
    assert closed.shape == values.shape
    assert len(closed_xs) == len(xs)


def test_raster_not_starting_at_180_west_is_left_alone():
    xs = np.arange(0, 360, 10)
    closed, _ = close_longitude_seam(np.zeros((2, 36)), xs)
    assert closed.shape == (2, 36)
