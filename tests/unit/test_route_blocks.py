"""自编路线的刚体分块，以及拟合里的重叠计数（2026-12-06）。

2026-12-06 用户看 250 Ma 的主图，发现"亚欧大陆被切了一刀"：分块把欧洲和亚洲各算一块，
终点各转各的，中间裂开一个几百公里宽的海湾。这里用不需要原始数据的小例子钉住三件事：
- 连在一起的大陆是同一块刚体；
- 拟合里两块以上叠在一起的陆地要数出来，一块内部的重复不算；
- 路线里的块和归属表里的块对不上时，出地形要报错，不能悄悄少一块。
"""

from __future__ import annotations

import numpy as np
import pytest

from science.pipelines.build_route_frames import QuatRoute, cell_vectors, frame_elevation, rotate_many
from science.pipelines.route_fine_terrain import fine_frame
from science.trajectory import route_fit
from science.trajectory.route_blocks import rigid_blocks
from science.trajectory.route_fitting import grid_to_vectors
from science.trajectory.rotations import quat_about_pivot, quat_conjugate


def test_rigid_blocks_merge_connected_continents_and_drop_empty_ones():
    land = np.zeros((180, 360), dtype=bool)
    land[40, 190] = True  # 北纬 50 度、东经 10 度，原来的欧洲块
    land[30, 280] = True  # 北纬 60 度、东经 100 度，原来的亚洲块
    land[90, 200] = True  # 赤道、东经 20 度，非洲块
    blocks = rigid_blocks(land)
    assert list(blocks) == ["欧亚", "非洲"], "欧洲和亚洲并成一块，没有陆地的块不出现"
    assert blocks["欧亚"].sum() == 2 and blocks["非洲"].sum() == 1
    assert blocks["欧亚"][40, 190] and blocks["欧亚"][30, 280]


def _vector(lat_deg: float, lon_deg: float) -> np.ndarray:
    lat, lon = np.deg2rad(lat_deg), np.deg2rad(lon_deg)
    return np.array([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])


def test_blocks_stacked_on_each_other_are_counted():
    """两块完全叠在一起：叠了的面积等于一块的面积。"""
    block = np.zeros((180, 360), dtype=bool)
    block[100:102, 200:202] = True  # 赤道附近的 4 格
    cells = {"甲": grid_to_vectors(block), "乙": grid_to_vectors(block)}
    still = {"甲": (0.0, 0.0, 0.0), "乙": (0.0, 0.0, 0.0)}
    cover = route_fit.land_cover(cells, still)
    assert cover.sum() == 8 and int((cover == 2).sum()) == 4 and int((cover == 1).sum()) == 0
    one_block_area = float(route_fit.AREA[cover == 2].sum())
    assert route_fit.stacked_fraction(cover, 2.0 * one_block_area) == pytest.approx(0.5)
    # 两块不叠就没有重叠
    moved = {"甲": (0.0, 0.0, 0.0), "乙": (0.0, 0.0, 90.0)}
    assert route_fit.stacked_fraction(route_fit.land_cover(cells, moved), one_block_area) == pytest.approx(0.0)


def test_two_points_of_one_block_in_the_same_cell_are_not_an_overlap():
    """一块里两个点落到同一格不算叠：出地形是回查法，一块内部没有这种重复。"""
    same_cell = np.array([_vector(0.2, 10.2), _vector(0.4, 10.3)])  # 都在赤道那一行的同一格里
    cover = route_fit.land_cover({"甲": same_cell}, {"甲": (0.0, 0.0, 0.0)})
    assert cover.sum() == 1 and cover.max() == 1


def test_terrain_refuses_routes_and_owner_table_from_different_block_sets():
    """少一块不会报错的话，那一块的陆地会从第一帧起原地消失，画面看着还正常。"""
    route = QuatRoute("甲", [(0, quat_about_pivot(0.0, 0.0, 0.0))])
    modern = np.zeros((180, 360))
    table = np.zeros((180, 360), dtype=np.int16)
    with pytest.raises(ValueError, match="不是同一套"):
        frame_elevation({"甲": route}, {"乙": 1}, table, modern, 0.0)
    with pytest.raises(ValueError, match="不是同一套"):
        fine_frame({"甲": route}, {"乙": 1}, table, np.zeros((1800, 3600), dtype=np.float32), 0.0, np.zeros(2048, dtype=bool))


def test_route_quaternion_takes_a_point_back_to_the_present():
    """终点测试里把现代的格子转到终点，用的是路线的反方向。恒等路线转过去位置不变。"""
    vec = cell_vectors(np.array([40]), np.array([190]))  # 北纬 49.5 度、东经 10.5 度
    identity = QuatRoute("甲", [(0, quat_about_pivot(0.0, 0.0, 0.0))])
    np.testing.assert_allclose(rotate_many(vec, quat_conjugate(identity.quat_at(-250.0)))[0], vec[0], atol=1e-12)
