"""逐片质量检查：批跑的每一片输出，逐项核对后再拿去收尾。

检查项（任何一项不对都应在收尾前处理）：
- 海陆掩膜：输出里的陆地格数要和这片该用的地形文件对得上（对不上多半是模式没用上指定的地形）。
- 是不是暖态：全球平均降水太低就是落进了雪球。
- 平衡情况：取平均的 10 年里全球平均气温的残余趋势。
- 是不是多年平均：输出文件应带 averaging_note。

用法（仓库根目录）：
    uv run python -m science.climate_reconciliation.qa_runs
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from science.climate_reconciliation.run_notes import RUNS_DIR, bc_land_mask_path, sra_land_cells

JOBC_FILES = [
    Path("E:/Temp/edt/bc/climate_bc/jobs.json"),
    Path("E:/Temp/edt/bc/route_climate_bc/jobs.json"),
]
SNOWBALL_PRECIP = 1.5  # mm/天；暖态一般在 2.7 以上，雪球只有 0.1 左右
DRIFTING = 0.1  # °C/年


def main() -> int:
    import netCDF4

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    jobs: dict[str, dict] = {}
    for f in JOBC_FILES:
        if f.exists():
            for j in json.loads(f.read_text(encoding="utf-8")):
                jobs[j["name"]] = j
    if not RUNS_DIR.exists():
        print(f"还没有 {RUNS_DIR}")
        return 0
    bad = 0
    print(f"{'片名':22s} {'陆地格(输出/应)':>14s} {'全球均温':>8s} {'陆地均温':>8s} {'降水':>6s} {'残余趋势':>8s} 多年平均  问题")
    for d in sorted(RUNS_DIR.iterdir()):
        nc = d / "output" / f"recon_{d.name}.nc"
        if not nc.exists():
            continue
        with netCDF4.Dataset(nc) as ds:
            tas = np.asarray(ds.variables["tas"][:], dtype=float) - 273.15
            pr = np.asarray(ds.variables["pr"][:], dtype=float) * 86400000.0
            lsm = np.asarray(ds.variables["lsm"][:], dtype=float)
            lat = np.asarray(ds.variables["lat"][:], dtype=float)
            trend = float(ds.getncattr("residual_trend_C_per_year")) if "residual_trend_C_per_year" in ds.ncattrs() else float("nan")
            averaged = "averaging_note" in ds.ncattrs()
        if lsm.ndim == 3:
            lsm = lsm[0]
        w = np.cos(np.deg2rad(lat))[:, None] * np.ones((1, tas.shape[2]))
        land = lsm > 0.5
        gm_t = float((tas.mean(axis=0) * w).sum() / w.sum())
        land_t = float((tas.mean(axis=0) * w * land).sum() / (w * land).sum())
        gm_p = float((pr.mean(axis=0) * w).sum() / w.sum())
        got = int(land.sum())
        expected = sra_land_cells(bc_land_mask_path(jobs[d.name])) if d.name in jobs else -1
        problems = []
        if expected >= 0 and abs(got - expected) > max(2, round(expected * 0.02)):
            problems.append("陆地格和地形文件对不上")
        if gm_p < SNOWBALL_PRECIP:
            problems.append("像雪球")
        if abs(trend) > DRIFTING:
            problems.append("还没算稳")
        if not averaged:
            problems.append("不是多年平均")
        bad += bool(problems)
        print(f"{d.name:22s} {got:>6d}/{expected:<6d} {gm_t:>8.2f} {land_t:>8.2f} {gm_p:>6.2f} {trend:>+8.3f} {'是' if averaged else '否':>6s}  {'；'.join(problems)}")
    print(f"\n共检查 {sum(1 for d in RUNS_DIR.iterdir() if (d / 'output' / f'recon_{d.name}.nc').exists())} 片，其中 {bad} 片有问题")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
