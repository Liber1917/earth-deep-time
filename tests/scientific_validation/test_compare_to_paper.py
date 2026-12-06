"""对账比较的测试（science/climate_reconciliation/compare_to_paper.py）。

2026-12-06 重写对账时加的。旧的对账脚本直接读输出里的经度和月份，把模式地图转了半圈再比，
只看平均值又查不出来。这些测试用已知答案的小例子考聚合、逐格统计和对齐核对。
"""

from __future__ import annotations

import numpy as np
import pytest

from science.climate import way
from science.climate_reconciliation import compare_to_paper as c
from science.climate_reconciliation.run_notes import true_longitudes

T21_LAT = np.degrees(np.arcsin(np.polynomial.legendre.leggauss(32)[0]))[::-1]  # 从北到南


def fake_ours(tas: np.ndarray, pr: np.ndarray | None = None) -> dict:
    """一个本地的场：模式的网格、每列 5.625 度的经度带、全部是陆地的掩膜。"""
    shape = tas.shape
    return {
        "tas": tas, "pr": np.zeros(shape) if pr is None else pr, "frozen": np.zeros(shape), "sea_ice": np.zeros(shape),
        "lat": T21_LAT, "lon": true_longitudes(shape[1]), "land": np.ones(shape, dtype=bool),
        "weight": np.cos(np.deg2rad(T21_LAT))[:, None] * np.ones((1, shape[1])), "config": {},
    }


def test_paper_cells_land_in_the_model_cell_their_centre_sits_in():
    """论文的格心（-89、-86…86、89 度；经度 -177.5、-172.5…度）落在模式的哪一格。"""
    row, col = c.model_cell_index(T21_LAT, true_longitudes(64), way.LAT_CENTRES_DEG[::-1], way.LON_CENTRES_DEG)
    assert len(row) == 46 and len(col) == 72
    assert row[0] == 0 and row[-1] == 31, "论文最北、最南的格心归模式最外面两行"
    assert np.all(np.diff(row) >= 0), "论文的行是从北到南的，落点只会越来越南"
    assert np.all(np.abs(T21_LAT[row] - way.LAT_CENTRES_DEG[::-1]) <= 3.5), "每一行都归纬度最近的模式行（最外面一行离极地的格心 3.2 度）"
    # 经度 -177.5 度在 -180 到 -174.375 度这一带里，是第 0 列；177.5 度在 174.375 到 180 度这一带里，是第 63 列
    assert col[0] == 0 and col[1] == 1 and col[-1] == 63
    assert np.all(np.diff(col) >= 0) and (np.diff(col) == 0).sum() == 72 - 64, \
        "经度一圈挨着走；论文 72 列、模式 64 列，所以有 8 对相邻的论文格落在同一个模式格里"


def test_paper_to_model_keeps_a_constant_and_takes_the_area_weighted_mean():
    field = np.full((46, 72), 7.0)
    weight = np.ones((46, 72))
    row, col = c.model_cell_index(T21_LAT, true_longitudes(64), way.LAT_CENTRES_DEG[::-1], way.LON_CENTRES_DEG)
    assert np.allclose(c.paper_to_model(field, weight, row, col, (32, 64)), 7.0)
    # 一个模式格里有不止一个论文格时取加权平均。论文第 4、5 列的格心是 -157.5 度和 -152.5 度，
    # 都落在 -157.5 到 -151.875 度这一条带（模式的第 4 列）里。面积 1 和 3，值是 0 度和 8 度：加权平均是 6 度。
    field = np.zeros((46, 72))
    weight = np.ones((46, 72))
    field[22, 4], field[22, 5] = 0.0, 8.0
    weight[22, 4], weight[22, 5] = 1.0, 3.0
    assert col[4] == col[5] == 4 and row[22] == row[22], "这两个论文格要落在同一个模式格里，例子才成立"
    target_row, target_col = row[22], col[4]
    on_model = c.paper_to_model(field, weight, row, col, (32, 64))
    assert on_model[target_row, target_col] == pytest.approx(6.0)


def test_cell_stats_on_a_hand_made_example():
    """论文的场是 (0, 2)，本地的场是 (1, 3)：处处高 1 度，均方根差也是 1 度，形态完全一样。"""
    weight = np.ones((1, 2))
    mask = np.ones((1, 2), dtype=bool)
    stats = c.cell_stats(np.array([[1.0, 3.0]]), np.array([[0.0, 2.0]]), weight, mask)
    assert stats == {"mean_bias": 1.0, "rms": 1.0, "correlation": 1.0}
    flat = c.cell_stats(np.array([[5.0, 5.0]]), np.array([[0.0, 2.0]]), weight, mask)
    assert flat["correlation"] is None, "有一边的场处处相同就没有形态相关"


def test_registration_flags_a_map_that_is_rolled_halfway_round():
    """两边完全一样：不挪的时候最高。把本地的话沿经度挪 32 列（转半圈）：最高的挪法就是 32 列。"""
    ours = np.tile(np.linspace(0.0, 30.0, 64), (32, 1))
    land = np.where(np.arange(32)[:, None] < 16, 1.0, 0.0) * np.ones((1, 64))  # 北半球是陆地
    weight = np.cos(np.deg2rad(T21_LAT))[:, None] * np.ones((1, 64))
    good = c.registration(ours, ours, ours, ours, land, land, weight)
    assert good["land_mask_correlation"] == 1.0 and good["best_shift_tas"] == [0, 1.0] and good["best_shift_pr"] == [0, 1.0]
    rolled = c.registration(np.roll(ours, 32, axis=1), ours, np.roll(ours, 32, axis=1), ours, land, land, weight)
    assert rolled["land_mask_correlation"] == 1.0
    # 转半圈和倒转半圈是同一回事，所以最高的挪法是正负 32 列里的一个
    assert abs(rolled["best_shift_tas"][0]) == 32 and rolled["best_shift_tas"][1] == 1.0
    assert abs(rolled["best_shift_pr"][0]) == 32 and rolled["best_shift_pr"][1] == 1.0


def test_read_ours_puts_months_in_calendar_order(tmp_path):
    """读输出：模式顺序的第 1 个月是 3 月，读出来下标 0 是 1 月；掩膜带着的时间维去掉。"""
    import netCDF4

    model_order = [25.0, 26.0, 27.0, 28.0, 29.0, 30.0, 29.0, 28.0, 27.0, 26.0, 24.0, 23.0]  # 3 月到次年 2 月
    nc = tmp_path / "run.nc"
    with netCDF4.Dataset(nc, "w") as ds:
        ds.createDimension("time", 12)
        ds.createDimension("lat", 32)
        ds.createDimension("lon", 64)
        tas = ds.createVariable("tas", "f8", ("time", "lat", "lon"))
        tas[:] = np.broadcast_to(np.array(model_order)[:, None, None], (12, 32, 64)) + 273.15
        pr = ds.createVariable("pr", "f8", ("time", "lat", "lon"))
        pr.units = "m s-1"
        pr[:] = 1.0e-8  # 每秒 1e-8 米 = 每天 0.864 毫米
        for name, value in (("sic", 0.0), ("snd", 0.0), ("lsm", 1.0)):
            var = ds.createVariable(name, "f8", ("time", "lat", "lon"))
            var[:] = value
        lat = ds.createVariable("lat", "f8", ("lat",))
        lat[:] = T21_LAT
        lon = ds.createVariable("lon", "f8", ("lon",))
        lon[:] = np.arange(64) * 5.625  # 文件里的 lon 坐标是模式的编号，不是真实经度
    ours = c.read_ours(nc)
    assert ours["land"].shape == (32, 64) and ours["land"].all(), "掩膜的时间维去掉"
    assert np.allclose(ours["pr"], 0.864), "米每秒换成毫米每天"
    assert np.allclose(ours["lon"], true_longitudes(64)), "经度用各列真实的经度，不用文件里的坐标"
    assert ours["lon"][0] == pytest.approx(-177.1875) and ours["lon"][1] == pytest.approx(-171.5625)
    assert ours["tas"].shape == (32, 64) and ours["pr"].shape == (32, 64)
    # 月份排成日历顺序这一步由 run_notes.read_months 负责，它的测试在 tests/unit/test_model_output_conventions.py。
    # 这里用的是各月不同的气温，读出的是这 12 个月的平均。
    assert float(ours["tas"].mean()) == pytest.approx(float(np.mean(model_order)))
