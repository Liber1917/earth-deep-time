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
    import exoplasim as exo

    name = job["name"]
    base = os.path.join(outroot, name)
    os.makedirs(base, exist_ok=True)
    workdir = os.path.join(base, "run")
    os.makedirs(workdir, exist_ok=True)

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
    args = parser.parse_args()

    jobs = json.loads(open(args.jobs, encoding="utf-8").read())
    only = [s.strip() for s in args.only.split(",") if s.strip()]
    if only:
        jobs = [j for j in jobs if j["name"] in only]
    for job in jobs:
        print(f"=== {job['name']}（{job['time_ma']} Ma，太阳常数 {job['flux']} W/m²）===", flush=True)
        run_job(job, args.years, args.spinup, args.ncpus, args.outroot, args.warm_restart)
    print("ALL_DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
