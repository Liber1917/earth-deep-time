"""在今天的地球上验证地形降尺度：看"用高程给粗气候补细节"能不能让气候分区更接近真实。

对照组是"不补细节"：每个 1° 格直接取它所在粗格（T21）的气温和降水。
真实分区用 Beck et al. (2018) 的图聚合成 1° 格的主类。
只比"粗格是模式陆地、细格是陆地、真实图里一半以上是陆地"的格子，按纬度加权。

用法（仓库根目录）：
    uv run python -m science.climate_downscaling.validate_modern_downscale
"""

from __future__ import annotations

import json
import sys

import numpy as np
import rasterio

from science.climate_downscaling.downscale import (
    coarse_cell_index,
    coarse_land_mean_elevation,
    downscale,
    downscale_bilinear,
    fill_from_land,
    smooth_class_map,
)
from science.climate_downscaling.koppen import PALETTE, classify
from science.climate_downscaling.validate_modern import BECK_TIF, MODERN_NC, OUT_DIR, agreement, beck_on_model_grid, load_model as load_run
from science.pipelines.build_paleomap_frames import modern_grid_1deg


def beck_on_1deg():
    """Beck 的 0.5° 图聚合成 1° 格：主类（众数）和陆地覆盖率。"""
    with rasterio.open(BECK_TIF) as ds:
        beck = ds.read(1)
    patch = beck.reshape(180, 2, 360, 2).transpose(0, 2, 1, 3).reshape(180, 360, 4)
    landv = patch > 0
    coverage = landv.mean(axis=-1)
    dominant = np.zeros((180, 360), dtype=np.uint8)

    def mode_nonzero(values: np.ndarray) -> int:
        v = values[values > 0]
        if v.size == 0:
            return 0
        u, c = np.unique(v, return_counts=True)
        return int(u[c.argmax()])

    dominant = np.apply_along_axis(mode_nonzero, -1, patch).astype(np.uint8)
    return dominant, coverage


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    tas, pr, land21, lat21, lon21 = load_run(MODERN_NC)
    z1 = modern_grid_1deg()
    lat1 = 89.5 - np.arange(180)
    lon1 = np.arange(360) - 179.5
    row, col = coarse_cell_index(lat21, lon21, lat1, lon1)
    mean, _count = coarse_land_mean_elevation(z1, lat1, row, col, len(lat21), len(lon21))
    dominant1, coverage1 = beck_on_1deg()
    w1 = np.cos(np.deg2rad(lat1))
    dominant21, coverage21, _n, _p = beck_on_model_grid(lat21, lon21)
    w21 = np.cos(np.deg2rad(lat21))

    tas_filled = fill_from_land(tas, land21)  # 插值用的副本：海洋格带上最近陆地格的气候
    pr_filled = fill_from_land(pr, land21)

    def run(lapse: float, precip: float, smooth: bool = False):
        if smooth:
            t, p, usable, _r, _c = downscale_bilinear(tas_filled, pr_filled, lat21, lon21, lat1, lon1, z1, lapse, precip)
        else:
            t, p, usable = downscale(tas, pr, row, col, land21, z1, mean, len(lat21), len(lon21), lapse, precip)
        codes, _names = classify(t, p, lat1)  # 干旱界线用 classify 的默认值
        return codes, usable

    base_codes, usable = run(0.0, 0.0)
    mask = usable & (coverage1 >= 0.5)
    print(f"参与比较的 1° 陆地格：{int(mask.sum())}（模式陆地粗格里共有 {int(usable.sum())} 个 1° 陆地格）")

    # 粗格层面：把 1° 的分类结果聚合成粗格主类，和之前的逐粗格比较口径对齐
    def cell_level(codes: np.ndarray) -> dict:
        agg = np.zeros(land21.shape, dtype=np.uint8)
        for i in range(land21.shape[0]):
            for j in range(land21.shape[1]):
                sel = mask & (row == i) & (col == j)
                if sel.any():
                    v = codes[sel]
                    agg[i, j] = np.bincount(v).argmax()
                else:
                    agg[i, j] = dominant21[i, j]  # 这个粗格里没有可比的 1° 格，放真实值，不影响统计
        m21 = land21 & (coverage21 >= 0.5)
        for i in range(land21.shape[0]):
            for j in range(land21.shape[1]):
                if not m21[i, j]:
                    agg[i, j] = dominant21[i, j]
        return agreement(agg, dominant21, m21, w21)

    variants = [
        ("不补细节（直接取粗格）", 0.0, 0.0, 0),
        ("气温递减率 4.5°C/km", 4.5, 0.0, 0),
        ("气温递减率 6.5°C/km", 6.5, 0.0, 0),
        ("气温递减率 9.0°C/km", 9.0, 0.0, 0),
        ("递减率 6.5 + 降水随海拔每公里 +30%", 6.5, 0.3, 0),
        ("递减率 6.5 + 降水随海拔每公里 −30%", 6.5, -0.3, 0),
        ("双线性插值，不补高程", 0.0, 0.0, True, 0),
        ("双线性插值 + 递减率 6.5", 6.5, 0.0, True, 0),
        ("最近邻 + 递减率 6.5，边界抹圆 3 格", 6.5, 0.0, False, 3),
        ("最近邻 + 递减率 6.5，边界抹圆 5 格", 6.5, 0.0, False, 5),
    ]
    rows = []
    print(f"\n{'做法':30s} | 1° 格：{'全同':>6s} {'两位':>6s} {'首字母':>6s} | 粗格主类：{'全同':>6s} {'两位':>6s} {'首字母':>6s} | 类别变了")
    for label, lapse, precip, *rest in variants:
        codes, _u = run(lapse, precip, bool(rest and rest[0]))
        if rest and len(rest) > 1 and rest[1]:
            codes = smooth_class_map(codes, int(rest[1]))
        a1 = agreement(codes, dominant1, mask, w1)
        a21 = cell_level(codes)
        changed = float((w1[:, None] * (mask & (codes != base_codes))).sum() / (w1[:, None] * mask).sum())
        rows.append({"label": label, "lapse": lapse, "precip": precip, "grid_1deg": a1, "cell": a21, "changed": round(changed, 4)})
        print(f"{label:30s} |       {a1['exact30']:6.3f} {a1['two_letters']:6.3f} {a1['first_letter']:6.3f} |"
              f"         {a21['exact30']:6.3f} {a21['two_letters']:6.3f} {a21['first_letter']:6.3f} | {changed:5.1%}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "downscale_modern_validation.json").write_text(
        json.dumps({"cells": int(mask.sum()), "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    best_codes, _u = run(6.5, 0.0)
    ok = np.zeros(z1.shape, dtype=bool)
    ok[mask] = True
    panels = [
        (PALETTE[dominant1], "Beck 2018 real map (dominant class per 1 degree cell)"),
        (np.where(ok[..., None], PALETTE[base_codes], PALETTE[0]), "ExoPlaSim T21, no downscaling (1 degree grid)"),
        (np.where(ok[..., None], PALETTE[best_codes], PALETTE[0]), "ExoPlaSim T21 + elevation lapse rate 6.5 C/km"),
    ]
    fig, axes = plt.subplots(3, 1, figsize=(16, 11))
    for ax, (data, title) in zip(axes, panels):
        ax.pcolormesh(np.arange(361) - 180, np.arange(181) - 90, data[::-1], shading="flat")
        ax.set_title(title)
        ax.set_xlim(-180, 180)
        ax.set_yticks([-60, -30, 0, 30, 60])
    plt.tight_layout()
    plt.savefig(OUT_DIR / "downscale_modern_check.png", dpi=90)
    print(f"\n图已存 {OUT_DIR / 'downscale_modern_check.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
