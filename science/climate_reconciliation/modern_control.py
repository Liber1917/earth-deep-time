"""现代地球对照片：用现今地形做一块边界条件，和 28 片用同一个模式、同一套做法跑一遍。

用途：检验后处理（柯本分类、降尺度、生物群系）在今天地球上准不准。以前用的对照输出
（E:/Temp/edt/bc/modern_ctrl_output）带着 2026-12-05 以前边界条件的两处错误（偏北一格、
山地高度被海洋占比稀释），已经作废，以这一片重跑的结果为准。

用法（仓库根目录）：
    uv run python -m science.climate_reconciliation.modern_control
然后把它写进队列清单（E:/Temp/edt/bc/q_s2.json），照别的片一样跑和收尾。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from science.climate_reconciliation.make_bc import T21_LAT_DEFAULT, convert_fields, write_sra
from science.pipelines.build_paleomap_frames import modern_grid_1deg

OUT_DIR = Path("E:/Temp/edt/bc/modern_bc")
NAME = "modern_ctrl"
SOLAR_NOW = 1360.67


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    elev = modern_grid_1deg()
    src_lat = 90.0 - (np.arange(180) + 0.5)
    src_lon = -180.0 + (np.arange(360) + 0.5)
    land, topo = convert_fields((elev > 0).astype(float), np.maximum(elev, 0.0), src_lat, src_lon, T21_LAT_DEFAULT)
    job_dir = OUT_DIR / NAME
    job_dir.mkdir(parents=True, exist_ok=True)
    write_sra(job_dir / f"{NAME}_surf_0172.sra", 172, land)
    write_sra(job_dir / f"{NAME}_surf_0129.sra", 129, topo)
    jobs = [{"name": NAME, "time_ma": 0, "flux": SOLAR_NOW, "bcdir": f"/mnt/e/Temp/edt/bc/modern_bc/{NAME}"}]
    (OUT_DIR / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"现代地球：T21 网格陆地格 {int(land.sum())}，最高 {topo.max() / 9.80665:.0f} 米，"
          f"太阳常数 {SOLAR_NOW} W/m²；作业清单 {OUT_DIR / 'jobs.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
