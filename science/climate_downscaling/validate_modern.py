"""柯本分类的现代地球验证：把同一套分类用到 ExoPlaSim 的现代对照试验上，
和 Beck et al. (2018) 的真实分区图比重合度。数字如实报告，包括不好看的。

做法：
1. 读现代地球对照片的逐月气温、降水（现今地形，和 28 片同一个模式、同一套做法；
   见 science/climate_reconciliation/modern_control.py）。
   2026-12-05 以前报的数字全部作废：当时对照输出用的地形偏北一格、山地被稀释，
   比较时模式的经度错了 177 度，月份也错了两个月。
2. 把 Beck 的 0.5° 真实分区图聚合到模式的 64×32 格：每格取众数为主类，
   同时记下陆地覆盖率和格内有几个类别。
3. 只比"模式是陆地、且该格一半以上是真实陆地"的格子，按纬度加权。
   报三个口径：30 类全同、前两位字母相同、首字母相同。
4. 再试气温整体加温、降水整体放大对重合度的影响（模式偏冷、偏干）。

用法（仓库根目录）：
    uv run python -m science.climate_downscaling.validate_modern
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import netCDF4
import numpy as np
import rasterio

from science.climate_downscaling.koppen import NAME_OF, PALETTE, classify
from science.climate_reconciliation.run_notes import RUNS_DIR, read_months, true_longitudes

REPO = Path(__file__).resolve().parents[2]
BECK_TIF = REPO / "datasets/raw/koppen_geiger_beck2018/Beck_KG_V1_present_0p5.tif"
# 现代地球对照片（modern_control.py 生成边界条件，和 28 片同一个模式、同一套做法跑的）。
# 2026-12-05 以前用的是 modern_ctrl_output 里那份：地形偏北一格、山地被稀释，作废。
MODERN_NC = RUNS_DIR / "modern_ctrl" / "output" / "recon_modern_ctrl.nc"
OUT_DIR = Path("E:/Temp/edt/bc/ready")


def load_model(nc_path: Path):
    """读一次输出：月份排成日历顺序（下标 0 是 1 月），经度用各列真实的经度。

    2026-12-05 以前这里直接用文件里的 lon 坐标（从 0 度起）去对真实地图，等于把模式地图
    转了半圈再比；月份也没排，第 1 个月被当成 1 月（其实是 3 月）。那以前报的重合度都作废。
    """
    ds = netCDF4.Dataset(nc_path)
    tas = read_months(ds, "tas") - 273.15
    pr = read_months(ds, "pr") * 86400.0 * 1000.0 * 30.0  # 米/秒 → 毫米/月（30 天）
    lsm = read_months(ds, "lsm")
    lat = np.asarray(ds.variables["lat"][:], dtype=float)
    ds.close()
    if lsm.ndim == 3:
        lsm = lsm[0]
    return tas, pr, lsm > 0.5, lat, true_longitudes(lsm.shape[1])


def beck_on_model_grid(lat: np.ndarray, lon: np.ndarray):
    """Beck 0.5° 图聚合到模式网格：主类（众数）、陆地覆盖率、格内类别数、主类占陆地比例。"""
    with rasterio.open(BECK_TIF) as ds:
        beck = ds.read(1)
    beck_lat = 89.75 - 0.5 * np.arange(beck.shape[0])
    beck_lon = -179.75 + 0.5 * np.arange(beck.shape[1])
    edges = np.concatenate([[90.0], (lat[:-1] + lat[1:]) / 2.0, [-90.0]])  # 降序
    dlon = 360.0 / len(lon)
    shape = (len(lat), len(lon))
    dominant = np.zeros(shape, dtype=np.uint8)
    coverage = np.zeros(shape)
    n_classes = np.zeros(shape)
    purity = np.zeros(shape)
    for i in range(len(lat)):
        rows = np.nonzero((beck_lat < edges[i]) & (beck_lat >= edges[i + 1]))[0]
        for j in range(len(lon)):
            rel = (beck_lon - (lon[j] - dlon / 2.0)) % 360.0
            cols = np.nonzero(rel < dlon)[0]
            patch = beck[np.ix_(rows, cols)].ravel()
            landv = patch[patch > 0]
            coverage[i, j] = landv.size / patch.size
            if landv.size:
                vals, cnt = np.unique(landv, return_counts=True)
                dominant[i, j] = vals[cnt.argmax()]
                n_classes[i, j] = vals.size
                purity[i, j] = cnt.max() / landv.size
    return dominant, coverage, n_classes, purity


def chars(codes: np.ndarray) -> np.ndarray:
    """编号数组 → 形状 (…, 3) 的单字符数组（不足三位补空字符）。"""
    names = np.vectorize(lambda c: NAME_OF.get(int(c), ""))(codes)
    out = np.full(codes.shape + (3,), "", dtype="<U1")
    flat = names.ravel()
    for k in range(3):
        out[..., k] = np.array([s[k] if len(s) > k else "" for s in flat]).reshape(codes.shape)
    return out


def agreement(model: np.ndarray, beck: np.ndarray, mask: np.ndarray, w: np.ndarray) -> dict:
    a, b = chars(model), chars(beck)
    sel = mask
    den = float((w[:, None] * sel).sum())

    def rate(eq: np.ndarray) -> float:
        return float((w[:, None] * (eq & sel)).sum() / den)

    return {
        "cells": int(sel.sum()),
        "exact30": round(rate(np.all(a == b, axis=-1)), 4),
        "two_letters": round(rate((a[..., 0] == b[..., 0]) & (a[..., 1] == b[..., 1])), 4),
        "first_letter": round(rate(a[..., 0] == b[..., 0]), 4),
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    tas, pr, land, lat, lon = load_model(MODERN_NC)
    dominant, coverage, n_classes, purity = beck_on_model_grid(lat, lon)
    w = np.cos(np.deg2rad(lat))
    mask = land & (coverage >= 0.5)
    mask_pure = mask & (purity >= 0.8) & (n_classes <= 3)

    print(f"参与比较的格子：全部 {int(mask.sum())}，其中真实类别较单一的 {int(mask_pure.sum())}")
    print("真实图在这些格子里的类别数（主类口径）：", len(set(np.asarray(dominant[mask]).ravel())))

    print(f"\n{'干旱判法':12s} {'加温°C':>6s} {'降水倍数':>8s} | {'全同':>6s} {'两位':>6s} {'首字母':>6s} | 单一格子：{'全同':>5s} {'两位':>5s} {'首字母':>5s}")
    rows = []
    best = None
    for aridity in ("winter_high", "summer_high", "thornthwaite"):
        for dt in (0.0, 1.5, 2.7, 3.5):
            for fp in (1.0, 1.3):
                codes, _ = classify(tas + dt, pr * fp, lat, aridity)
                a_all = agreement(codes, dominant, mask, w)
                a_pure = agreement(codes, dominant, mask_pure, w)
                rows.append({"aridity": aridity, "dt": dt, "fp": fp, **{f"all_{k}": v for k, v in a_all.items() if k != "cells"},
                             **{f"pure_{k}": v for k, v in a_pure.items() if k != "cells"}})
                print(f"{aridity:12s} {dt:6.1f} {fp:8.1f} | {a_all['exact30']:6.3f} {a_all['two_letters']:6.3f} {a_all['first_letter']:6.3f} |"
                      f"{'':11s}{a_pure['exact30']:5.3f} {a_pure['two_letters']:5.3f} {a_pure['first_letter']:5.3f}")
                if best is None or a_all["exact30"] > best[0]:
                    best = (a_all["exact30"], aridity, dt, fp, codes)

    _, aridity, dt, fp, codes = best
    print(f"\n重合度最高的一组：{aridity}，加温 {dt}°C，降水 ×{fp}")
    model_classes = sorted(set(np.asarray(codes[mask]).ravel().tolist()))
    beck_classes = sorted(set(np.asarray(dominant[mask]).ravel().tolist()))
    print("模式画出的类别：", [NAME_OF[c] for c in model_classes])
    print("真实图里有的类别：", [NAME_OF[c] for c in beck_classes])
    print("模式没画出来的：", [NAME_OF[c] for c in beck_classes if c not in model_classes])

    # 首字母混淆表：行是真实，列是模式
    a, b = chars(codes), chars(dominant)
    letters = ["A", "B", "C", "D", "E"]
    print("\n首字母对照（行=真实，列=模式，格子数）：")
    print("      " + "".join(f"{x:>6s}" for x in letters))
    for rl in letters:
        line = f"{rl:>4s}  "
        for cl in letters:
            line += f"{int(((b[..., 0] == rl) & (a[..., 0] == cl) & mask).sum()):6d}"
        print(line)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "koppen_modern_validation.json").write_text(
        json.dumps({"mask_cells": int(mask.sum()), "rows": rows, "best": {"aridity": aridity, "dt": dt, "fp": fp}}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )

    # 出图：真实主类、模式分类、逐格对错。
    # 模式的高斯纬度不是等间距，必须用格边界画（imshow 会把纬度画歪）。
    # 第 j 列本来就画在 -180 度往东的第 j 条带上，不用再滚（以前按文件里的 lon 坐标滚了半圈）。
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    dlon = 360.0 / len(lon)
    lon_edges = -180.0 + dlon * np.arange(len(lon) + 1)
    lat_edges = np.concatenate([[90.0], (lat[:-1] + lat[1:]) / 2.0, [-90.0]])[::-1]

    def world(data: np.ndarray):
        return data[::-1]

    wrong = ~np.all(chars(codes) == chars(dominant), axis=-1)
    ok_img = np.zeros(land.shape + (3,), dtype=np.uint8)
    ok_img[mask & wrong] = (220, 70, 60)
    ok_img[mask & ~wrong] = (70, 200, 110)
    panels = [
        (PALETTE[dominant], "Beck et al. 2018 real map (dominant class per model cell)"),
        (PALETTE[codes], f"ExoPlaSim modern control + Koppen ({aridity}, T{dt:+.1f}C, P x{fp})"),
        (ok_img, f"green = all 3 letters match, red = differs ({int((mask & ~wrong).sum())} / {int(mask.sum())} cells match)"),
    ]
    fig, axes = plt.subplots(3, 1, figsize=(16, 11))
    for ax, (data, title) in zip(axes, panels):
        ax.pcolormesh(lon_edges, lat_edges, world(data), shading="flat")
        ax.set_title(title)
        ax.set_xlim(-180, 180)
        ax.set_yticks([-60, -30, 0, 30, 60])
    plt.tight_layout()
    plt.savefig(OUT_DIR / "koppen_modern_check.png", dpi=90)
    print(f"\n图已存 {OUT_DIR / 'koppen_modern_check.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
