"""读模式输出时必须遵守的两条约定（都是 2026-12-05 查出来的）。

一、月份。PlaSim 的一年从春分开始，输出文件里的第 1 个月是 3 月，第 11 个月是 1 月。
以前逐月贴图和柯本分类都把第 1 个月当 1 月，季节整体错了两个月。
二、海陆掩膜。输出里的掩膜必须和这片该用的地形文件逐格相同。以前只比陆地格数，
镜像、错开一格都查不出来。
"""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("netCDF4")

from science.climate_reconciliation import run_notes as rn  # noqa: E402
from science.climate_reconciliation.make_bc import T21_LAT_DEFAULT, write_sra  # noqa: E402


def test_model_months_start_in_march():
    """模式顺序 [3 月, 4 月, …, 12 月, 1 月, 2 月] 排成 [1 月, …, 12 月]。"""
    field = np.arange(12.0)[:, None, None] * np.ones((1, 32, 64))
    ordered = rn.to_calendar_months(field)
    np.testing.assert_array_equal(ordered[:, 0, 0], [10, 11, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9])
    assert ordered[6, 0, 0] == 4, "排完以后下标 6 是 7 月，应该是模式的第 5 个月"
    assert ordered[0, 0, 0] == 10 and ordered[11, 0, 0] == 9, "1 月是模式的第 11 个月，2 月是第 12 个月"


def test_fields_without_a_month_axis_are_untouched():
    annual = np.arange(64.0)
    np.testing.assert_array_equal(rn.to_calendar_months(annual), annual)
    mask = np.zeros((32, 64))
    np.testing.assert_array_equal(rn.to_calendar_months(mask), mask)


def _czen_for(declination_deg: np.ndarray) -> np.ndarray:
    """按给定的逐月太阳赤纬，算各纬圈的日平均 cos(天顶角)，铺成 (12, 32, 64)。"""
    phi = np.deg2rad(T21_LAT_DEFAULT)[:, None]
    delta = np.deg2rad(declination_deg)[:, None, None]
    x = -np.tan(phi)[None] * np.tan(delta)
    h0 = np.arccos(np.clip(x, -1.0, 1.0))
    cos_zenith = (np.sin(phi)[None] * np.sin(delta) * h0 + np.cos(phi)[None] * np.cos(delta) * np.sin(h0)) / np.pi
    return np.broadcast_to(cos_zenith, (12, 32, 64)).copy()


def test_december_is_found_from_the_sun_not_assumed():
    """日历顺序的场，12 月在下标 11；按模式顺序放（第 1 个月是 3 月），12 月在下标 9。
    两边的陆地格数、年平均都一样，只有太阳知道差在哪。"""
    month_centre_day = 30.0 * np.arange(12) + 15.0
    calendar_declination = 23.7 * np.sin(2.0 * np.pi * (month_centre_day - 80.0) / 360.0)
    assert rn.december_month_index(_czen_for(calendar_declination)) == 11
    model_declination = calendar_declination[[2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 0, 1]]
    assert rn.december_month_index(_czen_for(model_declination)) == 9


def test_read_months_on_a_file_puts_january_first(tmp_path):
    import netCDF4

    path = tmp_path / "run.nc"
    with netCDF4.Dataset(path, "w") as ds:
        ds.createDimension("time", 12)
        ds.createDimension("lat", 32)
        ds.createDimension("lon", 64)
        tas = ds.createVariable("tas", "f8", ("time", "lat", "lon"))
        tas[:] = np.arange(12.0)[:, None, None] * np.ones((1, 32, 64))
        ds.createVariable("lsm", "f8", ("lat", "lon"))[:] = 1.0
    with netCDF4.Dataset(path) as ds:
        months = rn.read_months(ds, "tas")[:, 0, 0]
        np.testing.assert_array_equal(months, [10, 11, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9])
        assert rn.read_months(ds, "lsm").shape == (32, 64), "没有月维的场原样读出"


def test_columns_are_the_bands_counted_from_the_dateline():
    """输出的第 j 列是从 -180 度往东的第 j 条带；文件里的 lon 坐标（从 0 起）不能用。"""
    lon = rn.true_longitudes(64)
    assert lon[0] == pytest.approx(-177.1875) and lon[32] == pytest.approx(2.8125) and lon[63] == pytest.approx(177.1875)
    # 和边界条件的放法一致：源格中心离它落进去的那一列的真实经度不超过半条带
    src_lon = -180.0 + (np.arange(360) + 0.5)
    column = ((src_lon + 180.0) // 5.625).astype(int) % 64
    assert np.abs(src_lon - lon[column]).max() <= 2.8125


def test_bilinear_and_nearest_neighbour_use_the_same_columns():
    """细格正好落在某个粗格的中心上时，双线性插值应该全取这一列，和最近邻一致。"""
    from science.climate_downscaling.downscale import bilinear_weights, coarse_cell_index

    lat = T21_LAT_DEFAULT
    lon_labels = 5.625 * np.arange(64)  # 文件里的 lon 坐标，数值不应该被用到
    lon_true = rn.true_longitudes(64)
    _rows, cols = coarse_cell_index(lat, lon_labels, lat, lon_true)
    i00, i01, i10, i11, w00, w01, w10, w11 = bilinear_weights(lat, lon_labels, lat, lon_true)
    for i in (0, 10, 31):
        for j in (0, 5, 31, 40, 63):
            assert cols[i, j] == j
            assert i00[i, j] % 64 == j and i01[i, j] % 64 == (j + 1) % 64, "插值的两个经度角是这一列和它东边一列"
            on_itself = sum(float(w[i, j]) for idx, w in ((i00, w00), (i01, w01), (i10, w10), (i11, w11)) if idx[i, j] == i * 64 + j)
            assert on_itself == pytest.approx(1.0), "细格在粗格正中时应该全取这一格"


@pytest.mark.parametrize("aridity, ordered, raw", [("winter_high", "Am", "BSh"), ("summer_high", "BSh", "Am")])
def test_koppen_sees_the_right_seasons_after_reordering(aridity, ordered, raw):
    """一格年均 24 度、雨水集中在上半年的热带气候（年降水 550 毫米），按模式顺序存。
    排成日历再分类，雨季在夏半年；不排直接分类，雨季被算到冬半年，干旱阈值跟着变，
    热带和草原正好互换。两种干旱判法的结果相反，所以把两种都写出来。
    气温给一个很小的年循环（4 到 9 月 25 度，其余 23 度）：原文的写法里夏半年是"较暖的六个月"，
    气温全年一样的话较暖的半年定不下来，北纬的格会被算成 10 到次年 3 月是夏天。"""
    from science.climate_downscaling.koppen import classify

    tas = np.where(np.isin(np.arange(12), [3, 4, 5, 6, 7, 8]), 25.0, 23.0)  # 1 月到 12 月
    pr = np.array([25.0, 25.0, 25.0, 150.0, 150.0, 25.0, 25.0, 25.0, 25.0, 25.0, 25.0, 25.0])
    lat = np.array([10.0])
    model_order = [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 0, 1]  # 模式：3 月、4 月 … 12 月、1 月、2 月
    for half_year in ("warmer", "hemisphere"):
        _codes, fixed = classify(rn.to_calendar_months(tas[model_order])[:, None, None], rn.to_calendar_months(pr[model_order])[:, None, None], lat, aridity, half_year)
        assert fixed[0, 0] == ordered
        _codes, messy = classify(tas[model_order][:, None, None], pr[model_order][:, None, None], lat, aridity, half_year)
        assert messy[0, 0] == raw, "不排月份时判成了别的，说明季节确实会影响分类"


def _write_job_files(tmp_path, mask: np.ndarray):
    sra = tmp_path / "job_surf_0172.sra"
    write_sra(sra, 172, mask.astype(float))
    job = {"name": "job", "bcdir": str(tmp_path).replace("\\", "/")}
    return sra, job


def _write_output(path, lsm: np.ndarray) -> None:
    import netCDF4

    with netCDF4.Dataset(path, "w") as ds:
        ds.createDimension("lat", 32)
        ds.createDimension("lon", 64)
        ds.createVariable("lsm", "f8", ("lat", "lon"))[:] = lsm


@pytest.fixture
def mask() -> np.ndarray:
    rng = np.random.default_rng(3)
    return np.kron(rng.random((8, 16)) > 0.5, np.ones((4, 4)))


def test_land_mask_must_match_cell_by_cell(tmp_path, mask):
    _sra, job = _write_job_files(tmp_path, mask)
    good = tmp_path / "good.nc"
    _write_output(good, mask.astype(float))
    assert rn.check_land_mask(good, job) == int(mask.sum())
    for label, broken in [("北移一格", np.roll(mask, 1, axis=0)), ("上下翻转", mask[::-1]), ("错开 180 度", np.roll(mask, 32, axis=1))]:
        bad = tmp_path / "bad.nc"
        _write_output(bad, broken.astype(float))
        assert int(broken.sum()) == int(mask.sum()), label  # 陆地格数没变，只数个数查不出来
        with pytest.raises(SystemExit, match="对不上"):
            rn.check_land_mask(bad, job)
