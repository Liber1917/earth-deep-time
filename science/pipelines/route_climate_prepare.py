"""Aurica/Amasia 路线情景的气候边界条件：从修正后的地形管线取各时间点的高程场，
转成 ExoPlaSim T21 的边界条件，并写作业清单供队列驱动使用。

时间片：Aurica 25~225 每 25 Ma（9 片）加终点 250；Amasia 25~175 每 25 Ma（7 片）加终点 200。
终点也算，是为了让整条时间序列出自同一个模型（论文的终点气候和本地模拟之间
有约 5°C 的系统差，混排会出现跳变）。

太阳常数统一用 Gough 公式按时间内插（250 Ma 约 1390 W/m²），全序列一致。

用法（仓库根目录）：
    uv run python -m science.pipelines.route_climate_prepare
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from science.climate_reconciliation.make_bc import T21_LAT_DEFAULT, convert_fields, write_sra
from science.pipelines.build_paleomap_frames import modern_grid_1deg
from science.pipelines.build_route_frames import FIT_FILES, block_owner_table, build_routes, frame_elevation, load_fits, seas_for

SIM_DIR = Path("E:/Temp/edt/bc")
OUT_DIR = SIM_DIR / "route_climate_bc"
WSL_PREFIX = "/mnt/e/Temp/edt/bc"  # 清单里的路径给 WSL 里的批跑用，必须是 Linux 路径
SOLAR_NOW = 1360.67


def solar_constant(time_ma: float) -> float:
    """Gough (1981) 太阳常数随时间的变化。"""
    return round(SOLAR_NOW / (1.0 - 0.4 * time_ma / 4700.0), 2)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    modern = modern_grid_1deg()
    owner_code, owner_table = block_owner_table(modern)
    src_lat = 90.0 - (np.arange(180) + 0.5)
    src_lon = -180.0 + (np.arange(360) + 0.5)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    jobs = []
    for scen, (fit_file, end_ma) in FIT_FILES.items():
        routes = build_routes(scen, load_fits(fit_file)[scen], end_ma)
        times = list(range(25, end_ma, 25)) + [end_ma]
        for t in times:
            name = f"route_{scen}_{t}" + ("_end" if t == end_ma else "")
            elev = frame_elevation(routes, owner_code, owner_table, modern, -float(t), seas_for(scen, -float(t)))
            land_frac_t21, topo_t21 = convert_fields((elev > 0).astype(float), np.maximum(elev, 0.0), src_lat, src_lon, T21_LAT_DEFAULT)
            job_dir = OUT_DIR / name
            job_dir.mkdir(parents=True, exist_ok=True)
            write_sra(job_dir / f"{name}_surf_0172.sra", 172, land_frac_t21)
            write_sra(job_dir / f"{name}_surf_0129.sra", 129, topo_t21)
            jobs.append({"name": name, "scenario": scen, "time_ma": t, "flux": solar_constant(t),
                         "bcdir": f"{WSL_PREFIX}/route_climate_bc/{name}"})
            print(f"{scen} {t:>3} Ma：T21 网格陆地格 {int(land_frac_t21.sum())}，太阳常数 {jobs[-1]['flux']} W/m²")

    (OUT_DIR / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"作业清单 {OUT_DIR / 'jobs.json'}，共 {len(jobs)} 片")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
