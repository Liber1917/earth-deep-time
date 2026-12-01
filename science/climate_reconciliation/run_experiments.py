"""气候对账试验：用 ExoPlaSim 复跑 Way et al. (2021) 的三个实验（T21）。

这个脚本在 WSL2 的 Ubuntu-22.04 发行版里用 ExoPlaSim 自带的 venv 运行
（发行版由 climate-probe 搭建，用户 exo，环境 ~/exoplasim-test/venv）：

    wsl -d Ubuntu-22.04 -u exo -- bash -c \\
      "~/exoplasim-test/venv/bin/python /mnt/e/Reverie\\ Studio/彼岸/设定/未来地球/earth-deep-time/science/climate_reconciliation/run_experiments.py --years 10"

对账实验（边界条件见 docs/science/research-notes-2026-11-29.md 第 3 节）：
- modern_ctrl：现代地形，太阳常数 1360.67 W/m²（论文实验 07）
- aurica_250f：Aurica 250 Ma 地形，1396.4（论文实验 03）
- amasia_200f：Amasia 200 Ma 地形，1391.3（论文实验 06）

与论文 ROCKE-3D 的已知差异（写进假设，见对账报告）：
- ExoPlaSim 辐射方案只有 CO2 和 H2O 吸收，没有 CH4/N2O/O3（论文三者都有）。
- ExoPlaSim 用混合层海洋，论文用动力海洋（ROCKE-3D coupled）。
- T21 64×32 高斯网格，论文 4°×5° 72×46。
- 反照率由 ExoPlaSim 自己的参数化决定，不能复现论文手工初值（0.2/0.3 出入）。

用法（--years 10 是冒烟，全量 100）：
    venv/bin/python run_experiments.py --years 10
    venv/bin/python run_experiments.py --experiments modern_ctrl --years 3   # 单个调试
"""

from __future__ import annotations

import argparse
import os
import time

EXPERIMENTS = {
    # 名字: (太阳常数 W/m², 说明)
    "modern_ctrl": (1360.67, "现代地形对照（论文实验 07）"),
    "aurica_250f": (1396.4, "Aurica 250 Ma（论文实验 03）"),
    "amasia_200f": (1391.3, "Amasia 200 Ma（论文实验 06）"),
}

CO2_PPMV = 285.2  # 论文用 1850 年值（GHG.Mar2009.txt），见调研记录第 3 节
ROTATION_DAYS = 24.5 / 24.0  # 论文统一日长 24.5 小时（配置文件 siderealrotationperiod=88200 s）


def run_one(name: str, flux: float, years: int, spinup: int, ncpus: int, bcdir: str, outroot: str) -> str:
    import exoplasim as exo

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
        flux=flux,
        # 不用 pCO2 参数：ExoPlaSim 3.4.2 的换算有 bug（configure 里 self.pressure
        # 被置成 pCO2 值，CO2ppmv 算成 pCO2/pCO2*1e6=1e6，辐射 namelist 写出
        # CO2=1000000.0 的纯 CO2 大气直接崩，2026-11-30 二分定位）。改为在
        # configure 之后直接把 ppmv 写进辐射 namelist，效果等价。
        rotationperiod=ROTATION_DAYS,
        landmap=os.path.join(bcdir, f"{name}_surf_0172.sra"),
        topomap=os.path.join(bcdir, f"{name}_surf_0129.sra"),
        seaice=True,
    )
    m._edit_namelist("radmod_namelist", "CO2", str(CO2_PPMV))
    m.exportcfg()
    t1 = time.monotonic()
    print(f"[{name}] configure 完成 {t1 - t0:.1f}s（含编译）", flush=True)

    total = spinup + years
    m.run(years=total, crashifbroken=True)
    t2 = time.monotonic()
    per_year = (t2 - t1) / max(total, 1)
    print(f"[{name}] 共 {total} 模式年完成 {t2 - t1:.1f}s（{per_year:.1f}s/年）", flush=True)

    # finalize 合成的是 workdir 里全部年度产物。把 spinup 段的年度文件删掉，
    # 让输出只是末 years 年的平衡气候态（2026-11-30 冒烟：冷启动 10 年还在升温，
    # 均温 -5.7°C 偏差主要来自 spinup 不足，需要先平衡再采样）。
    if spinup > 0:
        for y in range(spinup):
            stem = f"MOST.{y:05d}"
            for suffix in ["", "_SNAP", "_DIAG", "_REST", "_SNOW"]:
                p = os.path.join(workdir, stem + suffix)
                if os.path.exists(p):
                    os.remove(p)
        print(f"[{name}] 已剔除前 {spinup} 年 spinup 产物", flush=True)

    out = os.path.join(base, "output")
    m.finalize(out)
    print(f"[{name}] 输出 {out}（末 {years} 年气候态）", flush=True)
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", type=int, default=10)
    parser.add_argument("--spinup", type=int, default=20)
    parser.add_argument("--ncpus", type=int, default=8)
    parser.add_argument(
        "--experiments", default="modern_ctrl,aurica_250f,amasia_200f",
    )
    parser.add_argument("--bcdir", default="/mnt/e/Temp/edt/bc/sra")
    parser.add_argument("--outroot", default=os.path.expanduser("~/reconciliation"))
    args = parser.parse_args()

    names = [n.strip() for n in args.experiments.split(",") if n.strip()]
    for name in names:
        flux, desc = EXPERIMENTS[name]
        print(f"=== {name}: {desc}，太阳常数 {flux}，spinup {args.spinup} + 采样 {args.years} 年 ===", flush=True)
        run_one(name, flux, args.years, args.spinup, args.ncpus, args.bcdir, args.outroot)
    print("ALL_DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
