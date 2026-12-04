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
import time

CO2_PPMV = 285.2
ROTATION_DAYS = 24.5 / 24.0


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


def run_job_ramp(job: dict, years: int, spinup: int, ncpus: int, outroot: str, warm_restart: str = "") -> str:
    """CO2 渐降法：高 CO2 冷启动防雪球 → 同片 restart 续跑逐步降到目标 CO2。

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
        # 第一段必须纯冷启动（高 CO2 1140 强温室防雪球）：任何 restart 都会继承
        # restart 里的地形场（2026-12-04 实测：donor restart 起步的渐降跑陆格仍=674
        # donor 地形），导致用户 sra 全程失效。
        restartfile=None,
    )
    m._edit_namelist("radmod_namelist", "CO2", "1140.0")
    m.exportcfg()

    ramp = [(1140.0, 10), (570.0, 10)]
    for co2, yrs in ramp:
        m._edit_namelist("radmod_namelist", "CO2", str(co2))
        m.exportcfg()
        m.run(years=yrs, crashifbroken=True)
        print(f"[{name}] CO2={co2:.0f} 段 {yrs} 年完成", flush=True)

    m._edit_namelist("radmod_namelist", "CO2", str(CO2_PPMV))
    m.exportcfg()
    total = spinup + years
    m.run(years=total, crashifbroken=True)

    for y in range(total):  # 只保留最终 285 ppmv 段的年度产物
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
    args = parser.parse_args()

    jobs = json.loads(open(args.jobs, encoding="utf-8").read())
    only = [s.strip() for s in args.only.split(",") if s.strip()]
    if only:
        jobs = [j for j in jobs if j["name"] in only]
    for job in jobs:
        print(f"=== {job['name']}（{job['time_ma']} Ma，太阳常数 {job['flux']} W/m²）===", flush=True)
        if args.co2_ramp:
            run_job_ramp(job, args.years, args.spinup, args.ncpus, args.outroot, args.warm_restart)
        else:
            run_job(job, args.years, args.spinup, args.ncpus, args.outroot, args.warm_restart)
    print("ALL_DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
