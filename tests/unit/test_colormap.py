import numpy as np
import pytest
from numpy.testing import assert_allclose

from science.colormap import (
    LAND_HEIGHT_M,
    OCEAN_DEPTH_M,
    SURFACE_AIR_TEMPERATURE_C,
    ColorRamp,
    terrain_legend,
    terrain_rgb,
)

RAMP = ColorRamp(((0.0, (0, 0, 0)), (10.0, (100, 200, 50))))


def test_values_between_stops_are_interpolated():
    assert_allclose(RAMP([0, 5, 10])[:, :3], [[0, 0, 0], [50, 100, 25], [100, 200, 50]])
    assert (RAMP([5])[:, 3] == 255).all()


def test_values_outside_the_range_use_the_end_colours():
    assert_allclose(RAMP([-100])[0, :3], [0, 0, 0])
    assert_allclose(RAMP([1e9])[0, :3], [100, 200, 50])


def test_nan_and_invalid_cells_are_transparent():
    rgba = RAMP([5, np.nan, 7], valid=[True, True, False])
    assert rgba[:, 3].tolist() == [255, 0, 0]


def test_stops_must_be_at_least_two_and_increasing():
    with pytest.raises(ValueError):
        ColorRamp(((0.0, (0, 0, 0)), (0.0, (1, 1, 1))))
    with pytest.raises(ValueError):
        ColorRamp(((0.0, (0, 0, 0)),))


def test_legend_lists_every_stop():
    assert RAMP.legend() == [{"value": 0.0, "color": [0, 0, 0]}, {"value": 10.0, "color": [100, 200, 50]}]


def test_freezing_point_is_a_visible_break():
    below = SURFACE_AIR_TEMPERATURE_C([-1.0])[0, :3].astype(int)
    above = SURFACE_AIR_TEMPERATURE_C([1.0])[0, :3].astype(int)
    assert np.abs(below - above).sum() > 60


def test_sea_level_separates_ocean_from_land_colours():
    image = terrain_rgb(np.array([[-4000.0, -50.0], [5.0, 3000.0]])).astype(int)
    ocean, land = image[0], image[1]
    assert (ocean[:, 2] > ocean[:, 0]).all()  # 海洋偏蓝
    assert (land[:, 1] > land[:, 2]).all()  # 陆地偏绿或棕
    assert (image[:, :, 3] == 255).all()


def test_terrain_legend_has_no_duplicate_sea_level_entry():
    values = [stop["value"] for stop in terrain_legend()]
    assert values == sorted(set(values))
    assert len(values) == len(OCEAN_DEPTH_M.stops) + len(LAND_HEIGHT_M.stops) - 1
