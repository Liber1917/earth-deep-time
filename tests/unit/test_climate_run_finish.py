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


DIAG = """
 *         Solar irradiance      [W/m2] 1390.2500 *
 * Solar    day      :   88454.2 [s] *
 * Sidereal day      :   88200.0 [s] *
 *****************************************
 *     Computed Orbital Parameters       *
 *****************************************
 * Year AD           =                 1 *
 * Eccentricity      =          0.017465 *
 * Obliquity (deg)   =         23.695250 *
"""


def test_effective_config_comes_from_the_models_own_log(tmp_path):
    """配置文件里 OBLIQ、ECCEN 写的是 0，模式实际用的是它自己日志里的那一组。"""
    (tmp_path / "plasim_diag").write_text(DIAG, encoding="ascii")
    (tmp_path / "radmod_namelist").write_text(" &radmod_nl\n CO2  =  285.2 \n /END\n", encoding="ascii")
    assert rcj.effective_config(str(tmp_path)) == {
        "solar_constant_wm2": 1390.25, "sidereal_day_s": 88200.0,
        "eccentricity": 0.017465, "obliquity_deg": 23.69525, "co2_ppmv": 285.2,
    }
    assert rcj.effective_config(str(tmp_path / "nowhere")) == {}


def test_effective_config_prefers_the_log_saved_at_cold_start(tmp_path):
    """轨道参数只在冷启动时打印；后面重启会重写日志。工作目录里的日志没有了，
    就读批跑存在上一级的那份冷启动日志。"""
    work = tmp_path / "job" / "run"
    work.mkdir(parents=True)
    (tmp_path / "job" / rcj.START_LOG).write_text(DIAG, encoding="ascii")
    (work / "radmod_namelist").write_text(" &radmod_nl\n CO2  =  285.2 \n /END\n", encoding="ascii")
    (work / "plasim_diag").write_text("* Sidereal day      :   88200.0 [s] *\n", encoding="ascii")
    config = rcj.effective_config(str(work))
    assert config["obliquity_deg"] == pytest.approx(23.69525)
    assert config["solar_constant_wm2"] == 1390.25 and config["co2_ppmv"] == 285.2


def test_averaged_file_records_what_the_model_actually_used(tmp_path):
    for y in range(22, 32):
        _write_year(tmp_path / f"MOST.{y:05d}.nc", y, offset=float(y))
    (tmp_path / "plasim_diag").write_text(DIAG, encoding="ascii")
    (tmp_path / "radmod_namelist").write_text(" &radmod_nl\n CO2  =  285.2 \n /END\n", encoding="ascii")
    rcj.average_yearly_files(tmp_path, 22, 31, note="test")
    import netCDF4

    with netCDF4.Dataset(tmp_path / "MOST.00031.nc") as ds:
        assert float(ds.getncattr("solar_constant_wm2")) == 1390.25
        assert float(ds.getncattr("obliquity_deg")) == pytest.approx(23.69525)
        assert float(ds.getncattr("co2_ppmv")) == 285.2
        assert "3 月" in ds.getncattr("calendar_note")
