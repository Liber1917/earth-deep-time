"""逐片质量检查：批跑的每一片输出，逐项核对后再拿去收尾。

检查项（任何一项不对都应在收尾前处理）：
- 海陆掩膜：输出里的掩膜要和这片该用的地形文件逐格相同（对不上多半是模式没用上指定的地形，
  或者读进去时错了位）。只数陆地格不够：镜像、错开一格、默认地球（674 格）都查不出来。
- 月份：从太阳天顶角反推，第 10 个输出月应该是 12 月（模式的一年从春分开始，第 1 个输出月是 3 月）。
  不对的话，按 run_notes.read_months 排出来的季节就是错的。
- 生效配置：太阳常数应该等于作业清单里的值。模式配置文件里写的轨道参数不一定是它实际用的
  （写的是 0，实际按公元 1 年的地球轨道算），所以要从输出里记下的属性看。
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

from science.climate_reconciliation.run_notes import (
    RUNS_DIR,
    bc_land_mask_path,
    december_month_index,
    read_months,
    read_sra_mask,
)

JOBC_FILES = [
    Path("E:/Temp/edt/bc/climate_bc/jobs.json"),
    Path("E:/Temp/edt/bc/route_climate_bc/jobs.json"),
    Path("E:/Temp/edt/bc/modern_bc/jobs.json"),
    Path("E:/Temp/edt/bc/paper_bc/jobs.json"),  # 论文自己地形的三个终点（重做对账报告用）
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
    print(f"{'片名':22s} {'陆地格(输出/应)':>14s} {'掩膜':>4s} {'12月':>4s} {'太阳常数(记/应)':>14s} {'全球均温':>8s} {'陆地均温':>8s} {'降水':>6s} {'残余趋势':>8s} 多年平均  问题")
    n = 0
    for d in sorted(RUNS_DIR.iterdir()):
        nc = d / "output" / f"recon_{d.name}.nc"
        if not nc.exists():
            continue
        job = jobs.get(d.name)
        with netCDF4.Dataset(nc) as ds:
            tas = read_months(ds, "tas") - 273.15
            pr = read_months(ds, "pr") * 86400000.0
            lsm = read_months(ds, "lsm")
            czen = ds.variables["czen"][:] if "czen" in ds.variables else None
            lat = np.asarray(ds.variables["lat"][:], dtype=float)
            attrs = {k: ds.getncattr(k) for k in ds.ncattrs()}
        if lsm.ndim == 3:
            lsm = lsm[0]
        w = np.cos(np.deg2rad(lat))[:, None] * np.ones((1, tas.shape[2]))
        land = lsm > 0.5
        gm_t = float((tas.mean(axis=0) * w).sum() / w.sum())
        land_t = float((tas.mean(axis=0) * w * land).sum() / (w * land).sum())
        gm_p = float((pr.mean(axis=0) * w).sum() / w.sum())
        got = int(land.sum())
        problems = []

        if job is None:
            expected, mask_diff = -1, -1
            problems.append("作业清单里没有这片")
        else:
            expected_mask = read_sra_mask(bc_land_mask_path(job))
            mask_diff = int((land != expected_mask).sum())
            expected = int(expected_mask.sum())
            if mask_diff > 2:
                problems.append("海陆掩膜和地形文件对不上")

        if czen is None:
            december = "没有"
            problems.append("没有 czen，查不了月份")
        else:
            czen = np.asarray(czen, dtype=float)
            december = str(december_month_index(czen) + 1)
            if december != "10":
                problems.append("12 月不在第 10 个输出月")

        flux_attr = attrs.get("solar_constant_wm2")
        if job is None:
            flux = "没有清单"
        elif flux_attr is None:
            flux = "没记"
            problems.append("输出里没记生效的太阳常数")
        else:
            flux = f"{float(flux_attr):.1f}/{job['flux']:.1f}"
            if abs(float(flux_attr) - float(job["flux"])) > 0.05:
                problems.append("太阳常数和作业清单不一致")

        trend = float(attrs["residual_trend_C_per_year"]) if "residual_trend_C_per_year" in attrs else float("nan")
        averaged = "averaging_note" in attrs
        if gm_p < SNOWBALL_PRECIP:
            problems.append("像雪球")
        if abs(trend) > DRIFTING:
            problems.append("还没算稳")
        if not averaged:
            problems.append("不是多年平均")
        bad += bool(problems)
        n += 1
        print(f"{d.name:22s} {got:>6d}/{expected:<6d} {mask_diff:>4d} {december:>4s} {flux:>14s} {gm_t:>8.2f} {land_t:>8.2f} {gm_p:>6.2f} {trend:>+8.3f} {'是' if averaged else '否':>6s}  {'；'.join(problems)}")
    print(f"\n共检查 {n} 片，其中 {bad} 片有问题")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
