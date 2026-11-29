import numpy as np
import pytest
from numpy.testing import assert_allclose as _assert_allclose

from science.geo import (
    EARTH_MEAN_RADIUS_M,
    cell_area_m2,
    equirect_pixel_to_lonlat,
    lonlat_to_vector,
    normalize_lon,
    vector_to_lonlat,
    wrap_delta_lon,
)


def assert_allclose(actual, desired, atol=1e-12):
    # 三角函数算出来的 0 往往是 1e-17 这样的数，比较时得留一点容差
    _assert_allclose(actual, desired, atol=atol)


@pytest.mark.parametrize("lon, expected", [
    (0, 0), (179.5, 179.5), (180, -180), (-180, -180), (190, -170), (-190, 170), (540, -180), (-360, 0),
])
def test_normalize_lon_folds_into_half_open_range(lon, expected):
    assert normalize_lon(lon) == pytest.approx(expected)


def test_zero_vectors_follow_the_project_convention():
    assert_allclose(lonlat_to_vector(0, 0), [1, 0, 0])
    assert_allclose(lonlat_to_vector(90, 0), [0, 0, -1])
    assert_allclose(lonlat_to_vector(-90, 0), [0, 0, 1])
    assert_allclose(lonlat_to_vector(0, 90), [0, 1, 0])
    assert_allclose(lonlat_to_vector(0, -90), [0, -1, 0])


def test_east_lies_on_the_negative_z_side():
    # 从北极上空往下看（Y 轴朝向观察者），+X 在右、+Z 在屏幕下方，逆时针是东。
    assert lonlat_to_vector(10, 0)[2] < 0 < lonlat_to_vector(-10, 0)[2]


def test_vectors_are_unit_length_and_round_trip():
    rng = np.random.default_rng(20261128)
    lon = rng.uniform(-180, 180, 2000)
    lat = np.degrees(np.arcsin(rng.uniform(-1, 1, 2000)))
    vectors = lonlat_to_vector(lon, lat)
    assert_allclose(np.linalg.norm(vectors, axis=-1), 1.0)
    lon_back, lat_back = vector_to_lonlat(vectors)
    assert_allclose(lon_back, lon, atol=1e-9)
    assert_allclose(lat_back, lat, atol=1e-9)


def test_texture_pixels_map_to_the_expected_coordinates():
    # 每度一个像素的贴图：左上角像素的中心在 (-179.5, 89.5)，正中像素的中心在 (-0.5, 0.5)
    assert_allclose(equirect_pixel_to_lonlat(0, 0, 360, 180), (-179.5, 89.5))
    assert_allclose(equirect_pixel_to_lonlat(179, 89, 360, 180), (-0.5, 0.5))


def test_longitude_difference_takes_the_short_way_round():
    assert wrap_delta_lon(170, -170) == pytest.approx(-20)
    assert wrap_delta_lon(-170, 170) == pytest.approx(20)
    assert wrap_delta_lon(10, 20) == pytest.approx(-10)


def test_cell_area_matches_a_one_degree_square_at_the_equator():
    # 赤道上 1 度见方的格子，边长约 111.2 公里
    area = cell_area_m2([[-0.5, 0.5]], [[-0.5, 0.5]])
    assert area[0] == pytest.approx(111.2e3 * 111.2e3, rel=2e-3)


def test_cell_area_shrinks_toward_the_poles():
    equator = cell_area_m2([[-0.5, 0.5]], [[-0.5, 0.5]])[0]
    near_pole = cell_area_m2([[70, 71]], [[-0.5, 0.5]])[0]
    assert near_pole < 0.35 * equator


def test_cell_areas_sum_to_the_surface_of_the_sphere():
    assert cell_area_m2([[-90, 90]], [[-180, 180]])[0] == pytest.approx(4 * np.pi * EARTH_MEAN_RADIUS_M**2)
