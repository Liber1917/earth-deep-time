"""PALEOMAP 路线气候的边界条件：给 paleomap_v1 的 25~250 Ma（每 25 Ma）生成 T21 的海陆掩膜和地形，写作业清单。

对账试验（docs/science/climate-reconciliation-report.md）通过后，按 ADR-009
的流程，把 paleomap_v1 每个时间点的大陆位置喂给 ExoPlaSim。本脚本只负责第一步（prepare）；
跑模型由 run_climate_jobs.py 做，把输出放上网页由 science/pipelines/publish_climate.py 做
（2026-12-06 起三条路线的气候都从那一个脚本上网，这里原来的 collect 已经并过去了）。

用法（仓库根目录）：
    uv run python -m science.climate_reconciliation.build_intermediate_climate --prepare
    写 jobs.json 和每片的 sra 到 E:/Temp/edt/bc/climate_bc。

2026-12-06（ADR-015，用户的决定）：PALEOMAP 路线的气候只算到了 6 片（25、50、75、125、150、250），
都放上了网；其余 4 片不再算。这个脚本留着，核对脚本 verify_bc 要对这 10 片的边界条件。

边界条件：CO2 285.2 ppmv（与对账一致）、日长 24.5 h、太阳常数按 Gough 公式
S(t)=1360.67/(1-0.4·t/4700)（t 单位 Ma；250 Ma ≈ 1390 W/m²，与论文 1391~1396
的量级一致）。
"""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

import numpy as np

from science.climate_reconciliation.make_bc import (
    T21_LAT_DEFAULT,
    convert_fields,
    write_sra,
)

REPO = Path(__file__).resolve().parents[2]
CLIMATE_TIMES = list(range(25, 251, 25))  # 25..250 共 10 点（0 Ma 是观测的现代，不模拟）

DEFAULT_PREPARE_OUT = Path("E:/Temp/edt/bc/climate_bc")


def solar_constant(time_ma: float) -> float:
    """Gough (1981) 太阳光度演化的线性近似。"""
    return 1360.67 / (1.0 - 0.4 * time_ma / 4700.0)


def prepare(outdir: Path) -> None:
    """重算 paleomap 高程并生成每时间点的 sra + jobs.json。"""
    from science.trajectory.frames import frame_elevation
    from science.trajectory.plates import (
        PlateLookupGrid,
        PlatePolygons,
        load_rotation_model,
        load_terrane_polygons,
    )
    from science.pipelines.build_paleomap_frames import (
        _fill_land_aware,
        modern_grid_1deg,
    )

    outdir.mkdir(parents=True, exist_ok=True)

    print("加载板块路线与多边形…", flush=True)
    z = zipfile.ZipFile(REPO / "datasets/raw/gplates_2.5_geodata/gplates_2.5.0_geodata.zip")
    polys = load_terrane_polygons(z)
    model = load_rotation_model(z)
    print("现代地形 1° 网格…", flush=True)
    modern = modern_grid_1deg()
    raw_grid = PlateLookupGrid.build(PlatePolygons(polys), width=360, height=180, fill=False).grid
    lookup = PlateLookupGrid(360, 180, _fill_land_aware(raw_grid, modern, 360, 180))
    src_lat = 90.0 - (np.arange(180) + 0.5)  # 行 0 最北
    src_lon = -180.0 + (np.arange(360) + 0.5)

    jobs = []
    for t in CLIMATE_TIMES:
        elev = frame_elevation(model, lookup, modern, -float(t))
        land = (elev > 0).astype(float)
        elev_pos = np.maximum(elev, 0.0)
        land_frac, topo = convert_fields(land, elev_pos, src_lat, src_lon, T21_LAT_DEFAULT)
        d = outdir / f"{t}"
        d.mkdir(parents=True, exist_ok=True)
        write_sra(d / f"climate_{t}_surf_0172.sra", 172, land_frac)
        write_sra(d / f"climate_{t}_surf_0129.sra", 129, topo)
        land_pct = float((np.cos(np.deg2rad(src_lat))[:, None] * land).sum() / (np.cos(np.deg2rad(src_lat)).sum() * 360) * 100)
        jobs.append({
            "name": f"climate_{t}",
            "time_ma": t,
            "flux": round(solar_constant(t), 2),
            "land_pct": round(land_pct, 1),
            "bcdir": str(d).replace("\\", "/"),
        })
        print(f"{t:>3} Ma：陆占比 {land_pct:.1f}%，太阳常数 {jobs[-1]['flux']:.1f} W/m²", flush=True)

    (outdir / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"作业清单已写 {outdir / 'jobs.json'}（{len(jobs)} 个时间点）")


def main(argv: list[str] | None = None) -> int:
    # Windows 控制台默认 GBK，打不出 ² 等字符（2026-11-30 实测崩溃）。
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--prepare-out", default=str(DEFAULT_PREPARE_OUT))
    args = parser.parse_args(argv)
    if args.prepare:
        prepare(Path(args.prepare_out))
    else:
        parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
