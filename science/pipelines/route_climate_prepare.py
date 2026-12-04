"""Aurica/Amasia 中间气候补片的边界条件准备。

从自编路线（build_route_frames 的 frame_elevation）取中间时间点的高程场，
转成 ExoPlaSim T21 边界条件（与 paleomap 情景气候同法），写 jobs.json
供 run_climate_jobs.py 批跑（暖态 restart 热启动，防雪球态）。

时间片：Aurica 25~225 每 25（9 片）；Amasia 25~175 每 25（7 片）。
终点（250/200）用论文已发表气候，不模拟。

用法（仓库根目录）：
    uv run python -m science.pipelines.route_climate_prepare
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from science.trajectory.route_blocks import MODERN_BLOCKS
from science.pipelines.build_route_frames import FIT_FILES, build_routes
from science.pipelines.build_paleomap_frames import modern_grid_1deg
from science.climate_reconciliation.make_bc import T21_LAT_DEFAULT, convert_fields, write_sra

REPO = Path(__file__).resolve().parents[2]
SIM_DIR = Path("E:/Temp/edt/bc")
OUT_DIR = SIM_DIR / "route_climate_bc"
JOBS = {
    "aurica": (250, list(range(25, 226, 25))),
    "amasia": (200, list(range(25, 176, 25))),
}
SOLAR = {t: round(1360.67 / (1.0 - 0.4 * t / 4700.0), 2) for t in range(0, 251, 25)}  # Gough


def log(msg: str) -> None:
    print(msg, flush=True)


def main() -> int:
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    from science.pipelines.build_route_frames import frame_elevation
    from science.pipelines.build_paleomap_frames import _fill_land_aware  # noqa: F401 未用但保持一致性
    from science.trajectory.route_blocks import MODERN_BLOCKS as _B  # noqa: F401

    modern = modern_grid_1deg()
    src_lat = 90.0 - (np.arange(180) + 0.5)
    src_lon = -180.0 + (np.arange(360) + 0.5)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    jobs = []
    for scen, (end_ma, times) in JOBS.items():
        fit_file, _ = FIT_FILES[scen]
        fits = json.loads(fit_file.read_bytes().decode("gbk"))[scen]
        routes = build_routes(scen, fits, end_ma)
        block_masks = {n: np.nonzero(make(modern > 0)) for n, make in MODERN_BLOCKS.items()}
        for t in times:
            elev = frame_elevation(routes, block_masks, modern, -float(t))
            land = (elev > 0).astype(float)
            elev_pos = np.maximum(elev, 0.0)
            land_frac_t21, topo_t21 = convert_fields(land, elev_pos, src_lat, src_lon, T21_LAT_DEFAULT)
            d = OUT_DIR / f"{scen}_{t}"
            d.mkdir(parents=True, exist_ok=True)
            write_sra(d / f"route_{scen}_{t}_surf_0172.sra", 172, land_frac_t21)
            write_sra(d / f"route_{scen}_{t}_surf_0129.sra", 129, topo_t21)
            jobs.append({
                "name": f"route_{scen}_{t}",
                "time_ma": t,
                "flux": SOLAR.get(t, SOLAR[250]),
                "bcdir": str(d).replace("\\", "/"),
            })
            log(f"{scen} {t:>3} Ma 边界条件完成（太阳常数 {jobs[-1]['flux']}）")

    (OUT_DIR / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"作业清单 {OUT_DIR / 'jobs.json'}（{len(jobs)} 片）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
