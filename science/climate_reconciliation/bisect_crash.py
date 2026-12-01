"""二分定位 ExoPlaSim 崩溃参数：以 aquaplanet 成功基线为参照，每次只加一个改动。

基线（climate-probe 测速通过）：configure(aquaplanet=True)。
对照实验已证明：官方 Example sra + 我们的完整参数 = 崩。
所以问题在参数而不是 sra 内容。这里逐个加回参数，找到第一个崩溃点。
每个用例 1 模式年，输出判定 PASS/CRASH。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import exoplasim as exo

BASE = os.path.expanduser("~/recon_bisect")
SRA_DIR = "/home/exo/bc_example"

CASES = [
    # (名字, configure 额外参数)
    ("A_landmap_only", dict(landmap=f"{SRA_DIR}/modern_ctrl_surf_0172.sra",
                            topomap=f"{SRA_DIR}/modern_ctrl_surf_0129.sra")),
    ("B_plus_rot", dict(landmap=f"{SRA_DIR}/modern_ctrl_surf_0172.sra",
                        topomap=f"{SRA_DIR}/modern_ctrl_surf_0129.sra",
                        rotationperiod=24.5 / 24.0)),
    ("C_plus_flux", dict(landmap=f"{SRA_DIR}/modern_ctrl_surf_0172.sra",
                         topomap=f"{SRA_DIR}/modern_ctrl_surf_0129.sra",
                         flux=1360.67)),
    ("D_plus_co2", dict(landmap=f"{SRA_DIR}/modern_ctrl_surf_0172.sra",
                        topomap=f"{SRA_DIR}/modern_ctrl_surf_0129.sra",
                        pCO2=285.2e-6)),
]


def main() -> int:
    only = sys.argv[1] if len(sys.argv) > 1 else None
    for name, extra in CASES:
        if only and only not in name:
            continue
        workdir = os.path.join(BASE, name, "run")
        os.makedirs(workdir, exist_ok=True)
        print(f"=== {name}: {extra}", flush=True)
        try:
            m = exo.Model(workdir=workdir, modelname=name, resolution="T21",
                          layers=10, ncpus=8, outputtype=".nc")
            m.configure(aquaplanet=False, **extra)
            m.run(years=1, crashifbroken=True)
            print(f"=== {name}: PASS", flush=True)
        except Exception as e:  # noqa: BLE001 —— 诊断脚本，记录所有失败
            print(f"=== {name}: CRASH ({type(e).__name__})", flush=True)
    print("BISECT_DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
