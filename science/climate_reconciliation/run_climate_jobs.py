"""批跑中间气候作业（在 WSL Ubuntu-22.04、用户 exo、ExoPlaSim venv 里运行）。

读 build_intermediate_climate.py --prepare 生成的 jobs.json，逐个时间点跑
ExoPlaSim（20 年 spinup + 10 年采样），输出 nc 到 <outroot>/<name>/output/。

    ~/exoplasim-test/venv/bin/python run_climate_jobs.py \
        --jobs /mnt/e/Temp/edt/bc/climate_bc/jobs.json --outroot ~/climate_runs
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import time

CO2_PPMV = 285.2
ROTATION_DAYS = 24.5 / 24.0

CALENDAR_NOTE = (
    "月份按模式顺序存：第 1 个月是 3 月，第 11 个月是 1 月（PlaSim 的一年从春分开始）。"
    "用的时候要排成日历顺序，见 science/climate_reconciliation/run_notes.py 的 read_months。"
)
START_LOG = "model_log_start.txt"  # 冷启动那一段的模式诊断日志，存在工作目录的上一级
DIAG_OF_FIRST_YEAR = "MOST_DIAG.00000"  # 冷启动那一年的诊断日志（模式跑完一年就给日志改名）
FIRST_SEGMENT_YEARS = 10  # 第一段（CO2 1140）的年数，和下面 ramp 里的第一段一致


def effective_config(workdir: str) -> dict:
    """从模式留在工作目录里的诊断日志和辐射配置里，读出实际生效的参数。

    配置文件里写的不一定是模式实际用的：planet_namelist 里 OBLIQ、ECCEN 写的是 0，
    模式实际按公元 1 年的地球轨道算（黄赤交角 23.70 度、偏心率 0.0175）。诊断日志里有
    "Computed Orbital Parameters" 一段，以它为准。找不到的项不写。
    轨道参数那段只在冷启动时打印，之后每段重启都会重写日志，所以批跑在第一段跑完后
    把日志拷成工作目录上一级的 START_LOG；这里优先读它，没有才读工作目录里现有的日志。
    这个文件在 WSL 的 venv 里单独运行，不能依赖仓库的其它模块，所以函数放在这里。
    """
    out: dict = {}
    start_log = os.path.join(os.path.dirname(os.path.normpath(workdir)), START_LOG)
    first_year_diag = os.path.join(workdir, DIAG_OF_FIRST_YEAR)
    if os.path.exists(start_log):
        diag = start_log
    elif os.path.exists(first_year_diag):
        diag = first_year_diag
    else:
        diag = os.path.join(workdir, "plasim_diag")
    if os.path.exists(diag):
        text = open(diag, encoding="ascii", errors="replace").read()
        for key, pattern in [
            ("solar_constant_wm2", r"Solar irradiance\s+\[W/m2\]\s+([0-9.]+)"),
            ("obliquity_deg", r"Obliquity \(deg\)\s+=\s+([0-9.]+)"),
            ("eccentricity", r"Eccentricity\s+=\s+([0-9.]+)"),
            ("sidereal_day_s", r"Sidereal day\s*:\s*([0-9.]+)\s*\[s\]"),
        ]:
            found = re.search(pattern, text)
            if found:
                out[key] = float(found.group(1))
    rad = os.path.join(workdir, "radmod_namelist")
    if os.path.exists(rad):
        found = re.search(r"CO2\s*=\s*([0-9.eE+-]+)", open(rad, encoding="ascii", errors="replace").read())
        if found:
            out["co2_ppmv"] = float(found.group(1))
    return out


def assert_staged_sra_matches(workdir: str, bcdir: str, name: str) -> None:
    """run 前断言 workdir 里的掩膜/地形与源文件 md5 一致。

    PLASIM 找不到 sra 时会静默用内置默认地球继续跑（零报错），所以必须主动校验。
    """
    import hashlib

    for suffix in ("_surf_0172.sra", "_surf_0129.sra"):
        staged = os.path.join(workdir, f"N032{suffix}")
        src = os.path.join(bcdir, f"{name}{suffix}")
        with open(staged, "rb") as f:
            h1 = hashlib.md5(f.read()).hexdigest()
        with open(src, "rb") as f:
            h2 = hashlib.md5(f.read()).hexdigest()
        assert h1 == h2, f"{name}: workdir 的 {suffix} 与源不一致（{h1[:8]} vs {h2[:8]}）"


def average_yearly_files(workdir: str, first_year: int, last_year: int, note: str) -> None:
    """把第 first_year..last_year 的年度文件按对应月平均，写回末年文件。

    只平均带时间维的变量（逐月记录按月对齐平均）；其余变量原样取末年文件。
    """
    import netCDF4
    import numpy as np

    paths = [os.path.join(workdir, f"MOST.{y:05d}.nc") for y in range(first_year, last_year + 1)]
    missing = [p for p in paths if not os.path.exists(p)]
    assert not missing, f"缺年度文件：{missing[:3]}"
    with netCDF4.Dataset(paths[-1]) as last:
        if "averaging_note" in last.ncattrs():
            return  # 末年文件已经是平均结果，再做一遍会把末年的权重算两次
    tmp = paths[-1] + ".avg.tmp"
    # 残余趋势：平均窗口内全球年均温的线性斜率（°C/年），判断是否已平衡用
    annual_gm = []
    for p in paths:
        with netCDF4.Dataset(p) as ds:
            tas = np.asarray(ds.variables["tas"][:], dtype=float)
            lat = np.asarray(ds.variables["lat"][:], dtype=float)
        w = np.cos(np.deg2rad(lat))[:, None]
        annual_gm.append(float((tas.mean(axis=0) * w).sum() / (w.sum() * tas.shape[2])) - 273.15)
    trend = float(np.polyfit(np.arange(len(annual_gm)), annual_gm, 1)[0])
    with netCDF4.Dataset(paths[-1]) as last, netCDF4.Dataset(tmp, "w") as out:
        out.setncatts({k: last.getncattr(k) for k in last.ncattrs()})
        out.setncattr("averaging_note", f"{note}; mean of model years {first_year}-{last_year}")
        out.setncattr("global_mean_tsurf_per_year_C", [round(v, 4) for v in annual_gm])
        out.setncattr("residual_trend_C_per_year", round(trend, 4))
        # 实际生效的配置和月份约定写进文件，收尾和质量检查都从这里读
        out.setncattr("calendar_note", CALENDAR_NOTE)
        for key, value in effective_config(workdir).items():
            out.setncattr(key, value)
        for dname, dim in last.dimensions.items():
            out.createDimension(dname, len(dim))
        for name, var in last.variables.items():
            fill = var.getncattr("_FillValue") if "_FillValue" in var.ncattrs() else None
            new = out.createVariable(name, var.dtype, var.dimensions, fill_value=fill)
            for k in var.ncattrs():
                if k != "_FillValue":
                    new.setncattr(k, var.getncattr(k))
            if var.dimensions and var.dimensions[0] == "time":
                stack = []
                for p in paths:
                    with netCDF4.Dataset(p) as ds:
                        stack.append(ds.variables[name][:])
                new[:] = np.ma.mean(np.ma.stack(stack), axis=0)
            else:
                new[:] = var[:]
    os.replace(tmp, paths[-1])


def run_job(job: dict, years: int, spinup: int, ncpus: int, outroot: str, warm_restart: str = "") -> str:
    import hashlib

    import exoplasim as exo

    name = job["name"]
    # ExoPlaSim 的 finalize() 会 os.chdir(outputdir) 且不恢复 cwd（__init__.py:1521），
    # 多实验循环里后续实验的相对路径解析会错位——Fortran 静默回退到构造时 staged 的
    # 默认地球 sra（2026-12-03 实锤：16 片输出 lsm 全同=默认地球 674 陆格）。
    # 修正：所有路径一律绝对化，且每次实验前把 cwd 重置到固定锚点。
    base = os.path.abspath(os.path.join(os.path.abspath(outroot), name))
    os.makedirs(base, exist_ok=True)
    workdir = os.path.join(base, "run")
    os.makedirs(workdir, exist_ok=True)
    os.chdir(base)

    t0 = time.monotonic()
    m = exo.Model(
        workdir=workdir,
        modelname=f"recon_{name}",
        resolution="T21",
        layers=10,
        ncpus=ncpus,
        outputtype=".nc",
    )
    m.configure(
        flux=job["flux"],
        rotationperiod=ROTATION_DAYS,
        landmap=os.path.join(job["bcdir"], f"{name}_surf_0172.sra"),
        topomap=os.path.join(job["bcdir"], f"{name}_surf_0129.sra"),
        seaice=True,
        restartfile=warm_restart or job.get("restartfile"),
    )
    m._edit_namelist("radmod_namelist", "CO2", str(CO2_PPMV))  # 绕过 pCO2 换算 bug，见对账报告第 4 节
    m.exportcfg()

    # 护栏（2026-12-03 sra 静默回退事故）：run 前断言 workdir 里的掩膜/地形与源文件
    # md5 一致，防止路径错位导致的"默认地球静默回退"。
    for code, suffix in [("0172", "_surf_0172.sra"), ("0129", "_surf_0129.sra")]:
        staged = os.path.join(workdir, f"N032{suffix}")
        src = os.path.join(job["bcdir"], f"{name}{suffix}")
        h1 = hashlib.md5(open(staged, "rb").read()).hexdigest()
        h2 = hashlib.md5(open(src, "rb").read()).hexdigest()
        assert h1 == h2, f"{name}: workdir 的 {code} sra 与源不一致（staged {h1[:8]} vs 源 {h2[:8]}）"

    # finalize 会清掉 run 目录；把配置快照留到 base/ 下备查（2026-11-30 排障教训）。
    for fname in os.listdir(workdir):
        if fname.endswith((".namelist", ".nl", ".cfg")):
            with open(os.path.join(workdir, fname), "rb") as f:
                content = f.read()
            with open(os.path.join(base, fname), "wb") as f:
                f.write(content)

    m.run(years=spinup + years, crashifbroken=True)
    for y in range(spinup):
        stem = f"MOST.{y:05d}"
        for suffix in ["", "_SNAP", "_DIAG", "_REST", "_SNOW"]:
            p = os.path.join(workdir, stem + suffix)
            if os.path.exists(p):
                os.remove(p)
    out = os.path.join(base, "output")
    m.finalize(out)
    print(f"[{name}] {job['time_ma']} Ma 完成（{time.monotonic() - t0:.0f}s）→ {out}", flush=True)
    return out


RAMP_YEARS = 20  # 两段二氧化碳渐降一共 20 年（10 + 10）


def final_segment_years(spinup: int, years: int) -> tuple[int, int]:
    """最终段（目标二氧化碳那一段）的年度文件编号：第一个和最后一个。

    ExoPlaSim 的年度文件从 0 开始编号（MOST.00000.nc 是第 1 年）。两段渐降占 0 到 19，
    最终段是 20 到 20+spinup+years-1。2026-12-05 事故：这里按从 1 开始算，去找不存在的
    末年文件，模拟跑完两个多小时后在收尾一步报错，队列又把它从头重跑。
    """
    return RAMP_YEARS, RAMP_YEARS + spinup + years - 1


def finish_from_yearly_files(base: str, workdir: str, name: str, spinup: int, years: int) -> str | None:
    """模式已经跑完、年度文件齐全时，直接做多年平均并收尾，不再跑模式。

    收尾做的事和 ExoPlaSim 的 finalize（默认只留末年）一样：末年的 .nc 和快照拷一份到
    output/，再留一份配置。年度文件不齐返回 None。
    """
    import shutil

    first, last = final_segment_years(spinup, years)
    paths = [os.path.join(workdir, f"MOST.{y:05d}.nc") for y in range(first, last + 1)]
    if not all(os.path.exists(q) for q in paths):
        return None
    average_yearly_files(workdir, last - years + 1, last, note=f"{years}-year mean at CO2={CO2_PPMV} ppmv")
    modelname = f"recon_{name}"
    out = os.path.join(base, "output")
    os.makedirs(out, exist_ok=True)
    shutil.copyfile(paths[-1], os.path.join(out, modelname + ".nc"))
    snapshot = os.path.join(workdir, f"MOST_SNAP.{last:05d}.nc")
    if os.path.exists(snapshot):
        shutil.copyfile(snapshot, os.path.join(out, modelname + "_snapshot.nc"))
    for fname in os.listdir(workdir):
        if fname.endswith((".namelist", ".nl", ".cfg")):
            shutil.copyfile(os.path.join(workdir, fname), os.path.join(base, fname))
    return out


def _alive(pid: int) -> bool:
    """这个进程号对应的进程还在不在。

    在 Windows 上不能用 os.kill(pid, 0) 来探测：那里的 os.kill 不是发信号，
    除两个控制事件外的任何值都会直接终止目标进程（2026-12-05 写测试时发现）。
    批跑只在 WSL（Linux）里运行，但这段代码会被单元测试在 Windows 上执行。
    """
    if os.name == "nt":
        import ctypes

        process_query_limited_information = 0x1000
        still_active = 259
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == still_active
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _drop_dead_marker(base: str) -> None:
    """运行标记里的进程已经不在了，就把标记删掉（它只是上次出错留下的）。"""
    pid_file = os.path.join(base, ".running")
    if not os.path.exists(pid_file):
        return
    marker = open(pid_file, encoding="ascii").read().strip()
    if not (marker.isdigit() and _alive(int(marker))):
        os.remove(pid_file)


class ResumeFailed(Exception):
    """想从上次跑完的第一段接着跑，没接上。调用方清掉工作目录，从头冷启动。"""


def first_segment_complete(workdir: str) -> bool:
    """上次这片是不是整段跑完了第一段（高二氧化碳的那 FIRST_SEGMENT_YEARS 年），可以从第二段接着跑。

    要年度文件一个不少、每个都超过 1 兆字节，restart 文件还在，并且和第 9 年留下的那份
    restart 副本（MOST_REST.00009）一样大：两个是同一份状态，一个拷贝一个改名，保证它就是
    第 9 年末的状态。不能拿 restart 和年度 .nc 比时间：.nc 是模式跑完以后才转换出来的，
    比 restart 晚十秒左右（2026-12-05 先按时间比，climate_25 和 modern_ctrl 因此被从头冷启动）。
    半截的不要：磁盘写满时留下的文件可能不完整。
    """
    yearly = [os.path.join(workdir, f"MOST.{y:05d}.nc") for y in range(FIRST_SEGMENT_YEARS)]
    restart = os.path.join(workdir, "plasim_restart")
    copy = os.path.join(workdir, f"MOST_REST.{FIRST_SEGMENT_YEARS - 1:05d}")
    if not (os.path.exists(restart) and os.path.exists(copy)):
        return False
    if os.path.getsize(restart) != os.path.getsize(copy):
        return False
    for path in yearly:
        if not os.path.exists(path) or os.path.getsize(path) < 1_000_000:
            return False
    return True


def save_start_log(workdir: str, base: str) -> bool:
    """把冷启动那一年的诊断日志拷到工作目录外面，收尾时从它读实际生效的轨道参数。

    模式每跑完一年，ExoPlaSim 就把 plasim_diag 改名成 MOST_DIAG.<年号>，所以第一段跑完以后
    工作目录里没有 plasim_diag，冷启动那段在 MOST_DIAG.00000 里。
    2026-12-05 我在这里写的是拷 plasim_diag：第一段一跑完就报文件不存在，20 片各白跑了 18 分钟，
    队列把它们全记成了失败。日志不在就返回 False，不影响模拟。
    """
    source = os.path.join(workdir, DIAG_OF_FIRST_YEAR)
    if not os.path.exists(source):
        print(f"    没找到 {DIAG_OF_FIRST_YEAR}，输出里不会记轨道参数", flush=True)
        return False
    shutil.copyfile(source, os.path.join(base, START_LOG))
    return True


def reset_to_first_segment(workdir: str) -> int:
    """把工作目录拨回"第一段刚跑完"的状态，返回删掉的文件数。

    restart 换成第 9 年末留下的那份（MOST_REST.00009），第二段以后留下的文件全删掉。
    工作目录里的 plasim_restart 是最新一年的状态：上次如果在第二段中途被打断（2026-12-05
    22:22 WSL 停机时两片都跑到了第 16 年），它是第 16 年末的，直接接着跑会让第二段多出
    几年、年号也对不上。拨回去以后，接着跑和从头冷启动走的是同一条路：第 10 年和第 20 年
    各重启一次，二氧化碳的阶梯完全一样。
    """
    shutil.copyfile(os.path.join(workdir, f"MOST_REST.{FIRST_SEGMENT_YEARS - 1:05d}"),
                    os.path.join(workdir, "plasim_restart"))
    removed = 0
    for folder in (workdir, os.path.join(workdir, "snapshots"), os.path.join(workdir, "highcadence")):
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            found = re.match(r"MOST[A-Z_]*\.(\d{5})", name)
            if found and int(found.group(1)) >= FIRST_SEGMENT_YEARS:
                os.remove(os.path.join(folder, name))
                removed += 1
    for name in ("plasim_status", "plasim_output", "plasim_diag", "plasim_snapshot", "plasim_hcadence", "Abort_Message"):
        path = os.path.join(workdir, name)
        if os.path.exists(path):
            os.remove(path)
            removed += 1
    return removed


def resumed_continued(workdir: str, before: dict[int, float], started: float) -> bool:
    """接着跑的第二段是不是真的接上了。三样都要对：

    - 第一段的 10 个年度文件一个没被动过（修改时间和接之前一样）；
    - 第 10 到 19 年的文件是这次新写的；
    - 第 10 年的全球平均气温和第 9 年接得上。没接上的话模式是从初始场冷启动的，第一年约 -5 度。
    """
    import netCDF4

    for year, mtime in before.items():
        path = os.path.join(workdir, f"MOST.{year:05d}.nc")
        if not os.path.exists(path) or abs(os.path.getmtime(path) - mtime) > 0.5:
            return False
    for year in range(FIRST_SEGMENT_YEARS, 2 * FIRST_SEGMENT_YEARS):
        path = os.path.join(workdir, f"MOST.{year:05d}.nc")
        if not os.path.exists(path) or os.path.getmtime(path) < started - 1.0:
            return False

    def mean_temperature(year: int) -> float:
        import numpy as np

        with netCDF4.Dataset(os.path.join(workdir, f"MOST.{year:05d}.nc")) as ds:
            tas = np.asarray(ds.variables["tas"][:], dtype=float)
            lat = np.asarray(ds.variables["lat"][:], dtype=float)
        field = tas.mean(axis=0) if tas.ndim == 3 else tas
        # 权重要铺满每一列：分母只除纬度权重之和的话，结果会大出"经度数"倍（这条管线第四次踩）
        w = np.cos(np.deg2rad(lat))[:, None] * np.ones((1, field.shape[1]))
        return float((field * w).sum() / w.sum()) - 273.15

    last_cold, first_resumed = FIRST_SEGMENT_YEARS - 1, FIRST_SEGMENT_YEARS
    gap = abs(mean_temperature(first_resumed) - mean_temperature(last_cold))
    print(f"    接着跑：第 {last_cold} 年均温 {mean_temperature(last_cold):.1f} 度，第 {first_resumed} 年 {mean_temperature(first_resumed):.1f} 度", flush=True)
    return gap < 6.0


def run_job_ramp(job: dict, years: int, spinup: int, ncpus: int, outroot: str, warm_restart: str = "",
                 allow_resume: bool = True) -> str:
    """CO2 渐降法：高 CO2 冷启动防雪球 → 同片 restart 续跑逐步降到目标 CO2。

    allow_resume：上次这片如果已经整段跑完了第一段（见 first_segment_complete），就从第二段
    接着跑，省下第一段的时间；接不上会抛 ResumeFailed，由调用方决定从头冷启动。

    2026-12-03 发现：CO2 285 ppmv 下部分地形冷启动必然落雪球（换扰动重试仍雪球，
    确定性吸引子）。物理标准做法是从强温室暖态起步、同片续跑逐步降 CO2——
    全程同一片同一地形，无热启动跨片的地形继承问题。
    阶梯：1140 ppmv × 10 年 → 570 × 10 年 → 285 × (spinup + years)。
    最终输出取 285 段（末 spinup+years 年的平衡气候）。
    """
    import exoplasim as exo

    name = job["name"]
    base = os.path.abspath(os.path.join(os.path.abspath(outroot), name))
    os.makedirs(base, exist_ok=True)
    workdir = os.path.join(base, "run")
    os.makedirs(workdir, exist_ok=True)
    os.chdir(base)

    # 上次如果模式跑完了、只是收尾出错，年度文件都还在：直接收尾，不重跑两个多小时。
    done = finish_from_yearly_files(base, workdir, name, spinup, years)
    if done:
        _drop_dead_marker(base)
        print(f"[{name}] 年度文件齐全，直接收尾 → {done}", flush=True)
        return done

    # 年度文件不齐：从头跑。先确认没有别的进程正在跑这片（.running 里的进程号还活着）。
    pid_file = os.path.join(base, ".running")
    if os.path.exists(pid_file):
        other = open(pid_file, encoding="ascii").read().strip()
        if other.isdigit() and int(other) != os.getpid() and _alive(int(other)):
            raise SystemExit(f"{name} 正在被进程 {other} 跑，这里不动它。")
    # 上次整段跑完了第一段的话，从第二段接着跑（见 first_segment_complete）。其余情况清掉工作目录：
    # 半截的目录里可能有上一次留下的 restart 文件，不清会从半截续跑。
    # 清理只在这里做，并且先写下"正在运行"的标记，队列驱动见到活的标记就不会碰这片。
    import atexit

    resume = allow_resume and first_segment_complete(workdir)
    before: dict[int, float] = {}
    if resume:
        removed = reset_to_first_segment(workdir)
        print(f"[{name}] 上次已经跑完第一段 {FIRST_SEGMENT_YEARS} 年，从第二段接着跑"
              f"（清掉了第二段留下的 {removed} 个文件）", flush=True)
        save_start_log(workdir, base)
        before = {y: os.path.getmtime(os.path.join(workdir, f"MOST.{y:05d}.nc")) for y in range(FIRST_SEGMENT_YEARS)}
    else:
        shutil.rmtree(workdir, ignore_errors=True)
    os.makedirs(workdir, exist_ok=True)
    with open(pid_file, "w", encoding="ascii") as f:
        f.write(str(os.getpid()))
    atexit.register(lambda: os.path.exists(pid_file) and os.remove(pid_file))

    t0 = time.monotonic()
    m = exo.Model(
        workdir=workdir,
        modelname=f"recon_{name}",
        resolution="T21",
        layers=10,
        ncpus=ncpus,
        outputtype=".nc",
        inityear=FIRST_SEGMENT_YEARS if resume else 0,  # 接着跑时输出的年号从第 10 年数起
    )
    m.configure(
        flux=job["flux"],
        rotationperiod=ROTATION_DAYS,
        landmap=os.path.join(job["bcdir"], f"{name}_surf_0172.sra"),
        topomap=os.path.join(job["bcdir"], f"{name}_surf_0129.sra"),
        seaice=True,
        # 第一段必须纯冷启动（高 CO2 1140 强温室防雪球）：别的片给的 restart 会继承
        # restart 里的地形场（2026-12-04 实测：donor restart 起步的渐降跑陆格仍=674
        # donor 地形），导致用户 sra 全程失效。接着跑用的是这一片自己第一段留下的
        # restart，地形相同，没有这个问题。
        restartfile=os.path.join(workdir, "plasim_restart") if resume else None,
    )
    m._edit_namelist("radmod_namelist", "CO2", "570.0" if resume else "1140.0")
    m.exportcfg()

    # 护栏（2026-12-03 sra 静默回退事故）：run 前断言 workdir 里的掩膜/地形与源文件
    # md5 一致。2026-12-05 它本可以拦下"终点作业的 bcdir 写成 Windows 路径"那次。
    assert_staged_sra_matches(workdir, job["bcdir"], name)

    ramp = [(1140.0, FIRST_SEGMENT_YEARS), (570.0, FIRST_SEGMENT_YEARS)]
    for co2, yrs in ramp[1:] if resume else ramp:
        m._edit_namelist("radmod_namelist", "CO2", str(co2))
        m.exportcfg()
        m.run(years=yrs, crashifbroken=True)
        print(f"[{name}] CO2={co2:.0f} 段 {yrs} 年完成", flush=True)
        if co2 == ramp[0][0]:
            # 实际生效的轨道参数（黄赤交角、偏心率）只在冷启动时往诊断日志里打印一次，
            # 第一段跑完马上拷一份到工作目录外面，收尾时写进输出文件。
            save_start_log(workdir, base)
    if resume and not resumed_continued(workdir, before, t0):
        raise ResumeFailed(f"[{name}] 接着跑没接上：第一段的文件被动过，或者气温接不上。")

    m._edit_namelist("radmod_namelist", "CO2", str(CO2_PPMV))
    m.exportcfg()
    total = spinup + years
    m.run(years=total, crashifbroken=True)

    # 多年平均：ExoPlaSim 的 finalize 只取最后一个年度文件（那只是一年的 12 个月平均），
    # 带当年天气噪声。把最后 years 个年度文件按月平均后写回末年文件，finalize 取到的
    # 才是真正的"末 N 年平均"。2026-12-05 更正：此前所有产物和说明里写的"末 10 年
    # 平均"其实只是最后 1 年。
    # 年度文件从 0 开始编号：取末 years 年做平均（见 final_segment_years）。
    _first, last = final_segment_years(spinup, years)
    average_yearly_files(workdir, last - years + 1, last, note=f"{years}-year mean at CO2={CO2_PPMV} ppmv")

    for y in range(last - years + 1):  # 只保留末 years 年的年度产物
        stem = f"MOST.{y:05d}"
        for suffix in ["", "_SNAP", "_DIAG", "_REST", "_SNOW"]:
            p = os.path.join(workdir, stem + suffix)
            if os.path.exists(p):
                os.remove(p)
        pnc = os.path.join(workdir, stem + ".nc")
        if os.path.exists(pnc):
            os.remove(pnc)
        for suffix in ["_SNAP", "_DIAG", "_REST", "_SNOW"]:
            p2 = os.path.join(workdir, stem + suffix + ".nc")
            if os.path.exists(p2):
                os.remove(p2)

    # 配置快照备查
    for fname in os.listdir(workdir):
        if fname.endswith((".namelist", ".nl", ".cfg")):
            with open(os.path.join(workdir, fname), "rb") as f:
                content = f.read()
            with open(os.path.join(base, fname), "wb") as f:
                f.write(content)

    out = os.path.join(base, "output")
    m.finalize(out)
    print(f"[{name}] CO2 渐降完成（{time.monotonic() - t0:.0f}s）→ {out}", flush=True)
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", required=True)
    parser.add_argument("--years", type=int, default=10)
    parser.add_argument("--spinup", type=int, default=20)
    parser.add_argument("--ncpus", type=int, default=8)
    parser.add_argument("--outroot", default=os.path.expanduser("~/climate_runs"))
    parser.add_argument("--only", default="", help="逗号分隔的名字列表；空=全部")
    parser.add_argument(
        "--warm-restart", default="",
        help="暖态 restart 文件路径。2026-11-30 教训：CO2 285ppm + 本地形下冷启动会随机"
             "落进雪球冷态（ice-albedo 锁死，均温 -5°C、降水 0.17 mm/d），换 modelname 的"
             "编译扰动又落回暖态——双稳态。所有时间点从同一个已平衡的暖态 restart 热启动，"
             "与论文实验 07-09 的做法一致。",
    )
    parser.add_argument(
        "--co2-ramp", action="store_true",
        help="CO2 渐降法：1140→570→285 ppmv 阶梯（同片 restart 续跑）。2026-12-03 发现"
             "热启动会继承 restart 的地形（覆盖用户 sra），故跨片暖态热启动不可用于"
             "变地形系列；本方案在同一片内用强温室暖态起步后渐降 CO2。优先级高于 --warm-restart。",
    )
    parser.add_argument(
        "--finish-only", action="store_true",
        help="不跑模式。年度文件齐全的片直接做多年平均并收尾；不齐的只报告，跳过。",
    )
    args = parser.parse_args()

    jobs = json.loads(open(args.jobs, encoding="utf-8").read())
    only = [s.strip() for s in args.only.split(",") if s.strip()]
    if only:
        jobs = [j for j in jobs if j["name"] in only]
    unfinished: list[str] = []
    for job in jobs:
        print(f"=== {job['name']}（{job['time_ma']} Ma，太阳常数 {job['flux']} W/m²）===", flush=True)
        if args.finish_only:
            base = os.path.abspath(os.path.join(os.path.abspath(args.outroot), job["name"]))
            done = finish_from_yearly_files(base, os.path.join(base, "run"), job["name"], args.spinup, args.years)
            if done:
                _drop_dead_marker(base)  # 上次出错留下的运行标记，进程早已不在
                print(f"[{job['name']}] 已收尾 → {done}", flush=True)
            else:
                unfinished.append(job["name"])
                print(f"[{job['name']}] 年度文件不齐，没有收尾", flush=True)
            continue
        if args.co2_ramp:
            try:
                run_job_ramp(job, args.years, args.spinup, args.ncpus, args.outroot, args.warm_restart)
            except ResumeFailed as exc:
                print(f"{exc} 清掉工作目录，从头冷启动。", flush=True)
                run_job_ramp(job, args.years, args.spinup, args.ncpus, args.outroot, args.warm_restart,
                             allow_resume=False)
        else:
            run_job(job, args.years, args.spinup, args.ncpus, args.outroot, args.warm_restart)
    if unfinished:
        print("没收尾的片：" + "、".join(unfinished), flush=True)
    print("ALL_DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
