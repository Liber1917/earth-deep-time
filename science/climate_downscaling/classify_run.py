"""给一次 ExoPlaSim 输出做柯本分类：陆地上海洋遮掉，统计各大类占陆地面积的比例，出图。

用法（仓库根目录）：
    uv run python -m science.climate_downscaling.classify_run --nc <路径.nc> [--png 输出.png] [--label 名字]
可以给多组 --nc/--label/--png，会拼在一张图里。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import netCDF4
import numpy as np

from science.climate_downscaling.koppen import NAME_OF, PALETTE, classify

MONTH_SECONDS = 86400.0 * 30.0  # 模式日历每月 30 天


def load_run(nc_path: Path):
    ds = netCDF4.Dataset(nc_path)
    tas = np.asarray(ds.variables["tas"][:], dtype=float) - 273.15
    pr = np.asarray(ds.variables["pr"][:], dtype=float) * 1000.0 * MONTH_SECONDS  # 米/秒 → 毫米/月
    lsm = np.asarray(ds.variables["lsm"][:], dtype=float)
    lat = np.asarray(ds.variables["lat"][:], dtype=float)
    lon = np.asarray(ds.variables["lon"][:], dtype=float)
    ds.close()
    if lsm.ndim == 3:
        lsm = lsm[0]
    return tas, pr, lat, lon, lsm > 0.5


def land_fractions(codes: np.ndarray, names: np.ndarray, land: np.ndarray, lat: np.ndarray, level: int) -> dict:
    """陆地面积占比（按纬度加权，从大到小）。level=1 按首字母五大类，level=3 按 30 类。"""
    w = np.cos(np.deg2rad(lat))[:, None] * np.ones((1, codes.shape[1]))
    total = float((w * land).sum())
    chars = names.view("U1").reshape(names.shape + (3,))
    key = chars[..., 0] if level == 1 else np.char.add(np.char.add(chars[..., 0], chars[..., 1]), chars[..., 2])
    out = {}
    for k in np.unique(key[land]):
        out[str(k)] = float((w * (land & (key == k))).sum()) / total
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def rgba_land(codes: np.ndarray, land: np.ndarray) -> np.ndarray:
    """只画陆地的 RGBA 贴图（海洋透明）。"""
    rgba = np.zeros(codes.shape + (4,), dtype=np.uint8)
    rgba[..., :3] = PALETTE[codes]
    rgba[..., 3] = np.where(land, 255, 0)
    return rgba


def draw(ax, lon: np.ndarray, lat: np.ndarray, data: np.ndarray, ocean: tuple[int, int, int] = (12, 30, 60)) -> None:
    """在 ax 上画一张世界图：经度滚到从 -180 起，纬度用高斯格边界。"""
    dlon = 360.0 / len(lon)
    shift = int(round(180.0 / dlon))
    lon_edges = -180.0 + dlon * np.arange(len(lon) + 1)
    lat_edges = np.concatenate([[90.0], (lat[:-1] + lat[1:]) / 2.0, [-90.0]])[::-1]
    bg = np.zeros(data.shape[:2] + (3,), dtype=np.uint8)
    bg[...] = ocean
    rgb = data[..., :3].copy()
    alpha = data[..., 3:4].astype(float) / 255.0
    shown = (rgb * alpha + bg * (1.0 - alpha)).astype(np.uint8)
    ax.pcolormesh(lon_edges, lat_edges, np.roll(shown, shift, axis=1)[::-1], shading="flat")
    ax.set_xlim(-180, 180)
    ax.set_yticks([-60, -30, 0, 30, 60])


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--nc", action="append", required=True)
    parser.add_argument("--label", action="append", default=[])
    parser.add_argument("--png", default="")
    parser.add_argument("--aridity", default="winter_high", choices=("winter_high", "summer_high", "thornthwaite"))
    parser.add_argument("--json", default="")
    args = parser.parse_args(argv)
    labels = args.label or [Path(p).stem for p in args.nc]

    rows = []
    panels = []
    for path, label in zip(args.nc, labels):
        tas, pr, lat, lon, land = load_run(Path(path))
        codes, names = classify(tas, pr, lat, args.aridity)
        main5 = land_fractions(codes, names, land, lat, level=1)
        full = land_fractions(codes, names, land, lat, level=3)
        gm_t = float((tas.mean(axis=0) * np.cos(np.deg2rad(lat))[:, None] * land).sum() / (np.cos(np.deg2rad(lat))[:, None] * land).sum())
        gm_p = float((pr.sum(axis=0) * np.cos(np.deg2rad(lat))[:, None] * land).sum() / (np.cos(np.deg2rad(lat))[:, None] * land).sum())
        rows.append({"label": label, "land_mean_t_C": round(gm_t, 2), "land_mean_p_mm_yr": round(gm_p, 0),
                     "main_classes": {k: round(v, 3) for k, v in main5.items()},
                     "classes": {k: round(v, 3) for k, v in full.items()}})
        pretty = "  ".join(f"{k} {v:.0%}" for k, v in main5.items())
        print(f"{label:24s} 陆地均温 {gm_t:5.1f}°C  年降水 {gm_p:5.0f} mm | {pretty}")
        print(f"{'':24s} 30 类里出现 {len(full)} 种：" + "、".join(f"{k} {v:.0%}" for k, v in full.items() if v >= 0.01))
        panels.append((label, lat, lon, rgba_land(codes, land)))

    if args.png:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        n = len(panels)
        ncol = 2 if n > 1 else 1
        nrow = (n + ncol - 1) // ncol
        fig, axes = plt.subplots(nrow, ncol, figsize=(16, 3.6 * nrow), squeeze=False)
        for ax, (label, lat, lon, data) in zip(axes.ravel(), panels):
            draw(ax, lon, lat, data)
            ax.set_title(label)
        for ax in axes.ravel()[n:]:
            ax.axis("off")
        plt.tight_layout()
        plt.savefig(args.png, dpi=90)
        print(f"图已存 {args.png}")
    if args.json:
        Path(args.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
