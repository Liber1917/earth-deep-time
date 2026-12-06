"""气候批跑收尾逻辑的单元测试（用合成的小文件，不需要 ExoPlaSim）。

2026-12-05 的事故：ExoPlaSim 的年度文件从 0 开始编号，收尾按从 1 开始去找末年文件，
模拟跑完两个多小时后在收尾一步报错，队列把同一片从头重跑。
"""

from __future__ import annotations

import os
import time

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


def _write_full_year(path, kelvin: float) -> None:
    """一个超过 1 兆字节的年度文件（真实的年度文件也是这个量级），气温处处是 kelvin。"""
    import netCDF4

    with netCDF4.Dataset(path, "w") as ds:
        ds.createDimension("time", 12)
        ds.createDimension("lat", NLAT)
        ds.createDimension("lon", NLON)
        ds.createDimension("pad", 131072)
        ds.createVariable("lat", "f8", ("lat",))[:] = np.linspace(80.0, -80.0, NLAT)
        ds.createVariable("tas", "f8", ("time", "lat", "lon"))[:] = kelvin
        ds.createVariable("pad", "f8", ("pad",))[:] = 0.0


def _first_segment(work, kelvin_by_year: dict) -> None:
    for year, kelvin in kelvin_by_year.items():
        path = work / f"MOST.{year:05d}.nc"
        _write_full_year(path, kelvin)
        old = time.time() - 1000.0
        os.utime(path, (old, old))


def test_resume_needs_the_whole_first_segment(tmp_path):
    """只有第一段 10 年整段跑完、restart 文件还在并且确认是第 9 年末的，才接着跑。"""
    work = tmp_path / "run"
    work.mkdir()
    assert not rcj.first_segment_complete(str(work))
    _first_segment(work, {y: 285.0 for y in range(9)})
    (work / "plasim_restart").write_bytes(b"restart-state")
    assert not rcj.first_segment_complete(str(work)), "只有 9 年不行"
    # 年度 .nc 是模式跑完以后才转换的，比 restart 晚十秒左右写出，这是正常情况
    _write_full_year(work / "MOST.00009.nc", 285.0)
    assert not rcj.first_segment_complete(str(work)), "没有第 9 年留下的那份 restart 副本，不能确认 restart 是第 9 年末的"
    (work / "MOST_REST.00009").write_bytes(b"restart-state")
    assert rcj.first_segment_complete(str(work))
    (work / "MOST_REST.00009").write_bytes(b"another-state-of-a-different-length")
    assert not rcj.first_segment_complete(str(work)), "restart 和第 9 年的副本不是同一份状态"
    (work / "MOST_REST.00009").write_bytes(b"restart-state")
    (work / "MOST.00003.nc").write_bytes(b"x" * 10)
    assert not rcj.first_segment_complete(str(work)), "文件太小（写满磁盘时留下的半截文件）不行"


def test_start_log_is_the_first_years_diag(tmp_path):
    """2026-12-05：模式跑完一年就把 plasim_diag 改名成 MOST_DIAG.<年号>，我去拷 plasim_diag，
    20 片在第一段跑完时报文件不存在。冷启动那段在 MOST_DIAG.00000 里；文件不在也不许报错。"""
    work = tmp_path / "job" / "run"
    work.mkdir(parents=True)
    assert rcj.DIAG_OF_FIRST_YEAR == "MOST_DIAG.00000"
    assert rcj.save_start_log(str(work), str(work.parent)) is False
    (work / rcj.DIAG_OF_FIRST_YEAR).write_text(DIAG, encoding="ascii")
    assert rcj.save_start_log(str(work), str(work.parent)) is True
    assert (work.parent / rcj.START_LOG).read_text(encoding="ascii") == DIAG


def test_reset_to_first_segment(tmp_path):
    """上次在第二段中途被打断（跑到了第 16 年）：restart 换回第 9 年末的，第二段的文件全删，
    第一段的文件一个不动。"""
    work = tmp_path / "run"
    (work / "snapshots").mkdir(parents=True)
    _first_segment(work, {y: 285.0 for y in range(10)})
    for year in range(10, 17):
        _write_full_year(work / f"MOST.{year:05d}.nc", 280.0)
        (work / f"MOST_DIAG.{year:05d}").write_bytes(b"diag")
        (work / f"MOST_REST.{year:05d}").write_bytes(b"later-state")
    (work / "snapshots" / "MOST_SNAP.00012.nc").write_bytes(b"snap")
    (work / "MOST_REST.00009").write_bytes(b"ninth-year-state")
    (work / "plasim_restart").write_bytes(b"sixteenth-year-state")
    (work / "plasim_output").write_bytes(b"half-written")
    (work / "N032_surf_0172.sra").write_bytes(b"terrain")

    removed = rcj.reset_to_first_segment(str(work))

    assert (work / "plasim_restart").read_bytes() == b"ninth-year-state"
    assert sorted(p.name for p in work.iterdir() if p.name.startswith("MOST") and not p.name.endswith(".nc")) == ["MOST_REST.00009"]
    assert sorted(p.name for p in work.iterdir() if p.name.endswith(".nc")) == sorted(f"MOST.{y:05d}.nc" for y in range(10))
    assert list((work / "snapshots").iterdir()) == []
    assert (work / "N032_surf_0172.sra").exists(), "地形文件不能被当成第二段的输出删掉"
    assert removed == 1 + 7 * 3 + 1


def test_resume_is_checked_not_assumed(tmp_path):
    """接着跑之后要查：旧文件没被动、新文件是新写的、气温接得上。任何一样不对就不算接上。"""
    work = tmp_path / "run"
    work.mkdir()
    _first_segment(work, {y: 285.0 for y in range(10)})
    before = {y: os.path.getmtime(work / f"MOST.{y:05d}.nc") for y in range(10)}
    started = time.time()
    for year in range(10, 20):
        _write_full_year(work / f"MOST.{year:05d}.nc", 284.0)
    assert rcj.resumed_continued(str(work), before, started)
    _write_full_year(work / "MOST.00010.nc", 268.0)  # 从初始场冷启动，第一年约零下 5 度
    assert not rcj.resumed_continued(str(work), before, started)
    _write_full_year(work / "MOST.00010.nc", 284.0)
    _write_full_year(work / "MOST.00003.nc", 285.0)  # 气温对上了，但第一段的文件被重写过
    assert not rcj.resumed_continued(str(work), before, started)
