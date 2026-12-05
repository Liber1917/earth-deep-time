"""气候批跑收尾逻辑的单元测试（用合成的小文件，不需要 ExoPlaSim）。

2026-12-05 的事故：ExoPlaSim 的年度文件从 0 开始编号，收尾按从 1 开始去找末年文件，
模拟跑完两个多小时后在收尾一步报错，队列把同一片从头重跑。
"""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("netCDF4")

from science.climate_reconciliation import run_climate_jobs as rcj  # noqa: E402

NLAT, NLON = 4, 8


def _write_year(path, year: int, offset: float) -> None:
    """一个合成的年度文件：带时间维的变量 tas，和不带的 lat、lsm。"""
    import netCDF4

    with netCDF4.Dataset(path, "w") as ds:
        ds.createDimension("time", 12)
        ds.createDimension("lat", NLAT)
        ds.createDimension("lon", NLON)
        lat = np.linspace(80.0, -80.0, NLAT)
        ds.createVariable("lat", "f8", ("lat",))[:] = lat
        ds.createVariable("lsm", "f8", ("lat", "lon"))[:] = 1.0
        tas = ds.createVariable("tas", "f8", ("time", "lat", "lon"))
        tas[:] = 280.0 + offset + np.arange(12.0)[:, None, None] * 0.0


def test_final_segment_files_are_numbered_from_zero():
    # 两段渐降占 0 到 19；最终段 40 年是 20 到 59，不是 21 到 60
    assert rcj.final_segment_years(spinup=30, years=10) == (20, 59)
    assert rcj.final_segment_years(spinup=20, years=10) == (20, 49)


def test_averaging_uses_the_named_files_and_is_idempotent(tmp_path):
    for y in range(20, 32):
        _write_year(tmp_path / f"MOST.{y:05d}.nc", y, offset=float(y))
    rcj.average_yearly_files(tmp_path, 22, 31, note="test")
    import netCDF4

    with netCDF4.Dataset(tmp_path / "MOST.00031.nc") as ds:
        first = np.asarray(ds.variables["tas"][0, 0, 0])
        assert "averaging_note" in ds.ncattrs()
    assert first == pytest.approx(280.0 + np.mean(range(22, 32)))  # 22 到 31 年的平均
    rcj.average_yearly_files(tmp_path, 22, 31, note="test")  # 再做一遍不能把末年权重算两次
    with netCDF4.Dataset(tmp_path / "MOST.00031.nc") as ds:
        assert np.asarray(ds.variables["tas"][0, 0, 0]) == pytest.approx(first)


def test_missing_last_year_file_is_an_error(tmp_path):
    for y in range(20, 31):
        _write_year(tmp_path / f"MOST.{y:05d}.nc", y, offset=float(y))
    with pytest.raises(AssertionError, match="缺年度文件"):
        rcj.average_yearly_files(tmp_path, 22, 31, note="test")  # 31 号不存在


def test_finish_needs_every_file_of_the_final_segment(tmp_path):
    base = tmp_path / "job"
    work = base / "run"
    work.mkdir(parents=True)
    for y in range(20, 30):  # 少了 30、31 两年
        _write_year(work / f"MOST.{y:05d}.nc", y, offset=float(y))
    assert rcj.finish_from_yearly_files(str(base), str(work), "job", spinup=2, years=10) is None
    assert not (base / "output").exists(), "文件不齐时不应该产出任何东西"
    for y in range(30, 32):
        _write_year(work / f"MOST.{y:05d}.nc", y, offset=float(y))
    out = rcj.finish_from_yearly_files(str(base), str(work), "job", spinup=2, years=10)
    assert out and (base / "output" / "recon_job.nc").exists()


def test_live_running_marker_is_left_alone(tmp_path):
    marker = tmp_path / ".running"
    marker.write_text(str(rcj.os.getpid()), encoding="ascii")  # 写的是测试进程自己的号，它当然活着
    rcj._drop_dead_marker(str(tmp_path))
    assert marker.exists()
    marker.write_text("99999999", encoding="ascii")  # 不存在的进程号
    rcj._drop_dead_marker(str(tmp_path))
    assert not marker.exists()
