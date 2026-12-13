"""给设定用的一套成图：同一个地形、同一次气候模拟，出柯本分区、气温、降水、植被几张图（Natural Earth 投影）。

字段的做法和 hero_map.py 完全一样：粗格气候双线性插值到 0.1° 网格，气温按高程差做递减率订正，再分类。
这里只是多出几个图层，出图时做了抗锯齿，图上不写字。气候区的实际分辨率还是粗格的约 600 公里。
只有一点不同：三张气温图的高程订正换成了连续的写法（temperature_smooth），不然图上是一个个模式格的方块；
柯本和生物群系还是原来的做法，所以气温图和柯本图在高山旁边能差几度。

图层：
- koppen：柯本气候分区（和主图一个样子，带山体阴影）。
- veg：生物群系示意（build_vegetation.whittaker，按年平均气温和年降水；带山体阴影）。
- terrain：纯地形图。陆地按高度上色（和网页地形图层同一条色带），不盖气候的颜色；不要气候数据。
- tsurf、prec：年平均气温、年降水。
- tsurf_m01、tsurf_m07、prec_m01、prec_m07：1 月、7 月的气温和降水。
连续图层的色标另存一张 <图层名>_legend.png；分类图层的图例另存一张（只列图里出现过的类）。
海在柯本和植被图里是深蓝（和主图一样），在气温、降水图里是浅灰，免得和图上的颜色混。

出图：地图上每个像素取 3×3 个采样点。分类图（柯本、生物群系）的采样点取最近的一格，再把颜色平均，
边界的锯齿就小；气温、降水是连续量，采样点做双线性插值。两种做法都不增加信息。

用法（仓库根目录；pyproj 用 uv run --with 临时带上）：
    uv run --with pyproj python -m science.climate_downscaling.climate_maps --nc <模拟输出.nc> \
        --terrain E:/Temp/edt/bc/hero/aurica_250Ma_terrain_0p1.npy --width 8192 --out E:/Temp/edt/bc/hero/game_8k
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

from science.climate_downscaling.downscale import fill_from_land
from science.climate_downscaling.hero_map import (
    LAT_F,
    LON_F,
    NLAT,
    NLON,
    NO_DATA,
    OCEAN_DEEP,
    OCEAN_SHALLOW,
    OUT_OF_MAP,
    STEP,
    colorize,
    interp_blocks,
    lightness,
    load_run,
    natural_earth_edge,
)
from science.climate_downscaling.koppen import classify, legend_zh
from science.colormap import LAND_HEIGHT_M
from science.pipelines.build_vegetation import BIOMES, whittaker
from science.pipelines.route_fine_terrain import etopo_0p1

CATEGORICAL = ("koppen", "veg")
CONTINUOUS = ("tsurf", "prec", "tsurf_m01", "tsurf_m07", "prec_m01", "prec_m07")
TERRAIN_ONLY = ("terrain",)  # 不要气候数据的图层
LAYERS = CATEGORICAL + CONTINUOUS + TERRAIN_ONLY
THEMATIC_OCEAN = np.array([198, 207, 214], dtype=np.float32)
# 色标的锚点（数值，RGB），中间线性过渡。气温三张图用同一条色标，可以互相比较。
TEMP_C = [(-70, (8, 8, 48)), (-55, (22, 15, 100)), (-42, (52, 56, 150)), (-30, (72, 118, 181)), (-20, (110, 170, 208)),
          (-12, (165, 214, 232)), (-6, (212, 238, 245)), (0, (240, 248, 246)), (4, (246, 243, 214)), (9, (250, 235, 170)),
          (14, (253, 222, 140)), (19, (253, 200, 110)), (24, (250, 165, 92)), (29, (244, 125, 72)), (34, (228, 80, 52)),
          (39, (205, 42, 38)), (44, (178, 18, 32)), (50, (146, 10, 30)), (55, (112, 8, 28)), (60, (74, 6, 24))]
PRECIP_ANNUAL = [(0, (246, 235, 208)), (100, (233, 216, 172)), (250, (212, 198, 134)), (500, (176, 196, 120)),
                 (1000, (112, 180, 118)), (1500, (70, 155, 140)), (2000, (50, 125, 160)), (3000, (40, 90, 150)),
                 (4000, (28, 55, 110))]
PRECIP_MONTH = [(0, (246, 235, 208)), (10, (236, 220, 180)), (25, (222, 206, 150)), (50, (198, 196, 128)),
                (100, (150, 190, 115)), (200, (96, 172, 120)), (300, (60, 145, 145)), (400, (45, 110, 160)),
                (500, (30, 65, 135))]
LAYER_INFO = {  # 图层 → (色标锚点, 图例上的单位, 图例刻度的步长, 中文名)
    "tsurf": (TEMP_C, "°C", 10, "年平均气温"),
    "tsurf_m01": (TEMP_C, "°C", 10, "1 月平均气温"),
    "tsurf_m07": (TEMP_C, "°C", 10, "7 月平均气温"),
    "prec": (PRECIP_ANNUAL, "毫米每年", 500, "年降水"),
    "prec_m01": (PRECIP_MONTH, "毫米每月", 50, "1 月降水"),
    "prec_m07": (PRECIP_MONTH, "毫米每月", 50, "7 月降水"),
}


def colormap(values: np.ndarray, anchors: list) -> np.ndarray:
    """数值 → RGB（多一个长度是 3 的维度）；超出色标两头的取两头的颜色。"""
    xs = np.array([a[0] for a in anchors], dtype=np.float64)
    cs = np.array([a[1] for a in anchors], dtype=np.float64)
    return np.stack([np.interp(values, xs, cs[:, k]) for k in range(3)], axis=-1).astype(np.float32)


def shade_factor(z: np.ndarray, shade: float) -> np.ndarray:
    """山体阴影要乘的系数（和 hero_map.colorize 里同一条式子）。"""
    light = lightness(z)
    return 1.0 + 2.0 * shade * (light - np.sqrt(0.5)) / (1.0 - np.sqrt(0.5))


def fine_fields(nc_path: Path, z: np.ndarray, lapse: float, aridity: str = "summer_high"):
    """一次模拟 + 0.1° 地形 → 细网格上的逐月气温、逐月降水（毫米每月）、柯本类别、有气候的陆地格。

    返回 (t, t_smooth, p, codes, available)。t 和 hero_map.koppen_0p1 里的是同一个气温：每个模式格里，
    按这格陆地的平均高程做订正，柯本分类用它。t_smooth 是气温图用的，见 temperature_smooth。
    """
    tas, pr, lat21, lon21, land21 = load_run(Path(nc_path))
    tas_filled, pr_filled = fill_from_land(tas, land21), fill_from_land(pr, land21)
    t, p, usable = interp_blocks(tas_filled, pr_filled, lat21, lon21, z, lapse)
    codes, _names = classify(t, p, LAT_F, aridity)
    available = (z > 0) & usable
    codes[~available] = 0
    return t, temperature_smooth(tas_filled, lat21, lon21, z, lapse), p, codes, available


def temperature_smooth(tas: np.ndarray, lat21: np.ndarray, lon21: np.ndarray, z: np.ndarray, lapse: float,
                       block: int = 300) -> np.ndarray:
    """粗格逐月气温 → 0.1° 网格：先把每个模式格的气温换算到海平面，双线性插值，再按细格自己的高程降下来。

    koppen_0p1 的做法是每个模式格里按"这格陆地的平均高程"订正，订正量在模式格的边界上不连续，
    直接画成气温图是一个个方块。这里换成连续的做法，图上就没有方块。两种做法只差在参考高程上，
    地势平的地方几乎一样，高山旁边能差几度。tas 要已经把海洋格补成最近陆地格的值。
    """
    from science.climate_downscaling.downscale import bilinear_weights, coarse_cell_index, coarse_land_mean_elevation, interp_coarse

    nlat, nlon = len(lat21), len(lon21)
    row, col = coarse_cell_index(lat21, lon21, LAT_F, LON_F)
    coarse_mean, _count = coarse_land_mean_elevation(z, LAT_F, row, col, nlat, nlon)
    coarse_mean = coarse_mean.reshape(nlat, nlon)
    sea_level = tas + lapse * np.nan_to_num(coarse_mean)[None] / 1000.0
    sea_level = fill_from_land(sea_level, np.isfinite(coarse_mean)).astype(np.float32)
    out = np.empty((12, NLAT, NLON), dtype=np.float32)
    for start in range(0, NLAT, block):
        stop = min(NLAT, start + block)
        weights = bilinear_weights(lat21, lon21, LAT_F[start:stop], LON_F)
        out[:, start:stop] = interp_coarse(sea_level, weights) - lapse * z[start:stop][None] / 1000.0
    return out


def layer_values(t: np.ndarray, p: np.ndarray) -> dict[str, np.ndarray]:
    """连续图层在细网格上的数值：气温 °C，降水毫米每月（年降水是 12 个月加起来）。"""
    return {"tsurf": t.mean(axis=0), "tsurf_m01": t[0], "tsurf_m07": t[6],
            "prec": p.sum(axis=0), "prec_m01": p[0], "prec_m07": p[6]}


def terrain_field(z: np.ndarray, shade: float) -> np.ndarray:
    """纯地形图：陆地按高度上色（和网页地形图层同一条色带），带山体阴影；海和主图里的一样，按深度上色。"""
    rgb = np.zeros(z.shape + (3,), dtype=np.float32)
    land = z > 0
    factor = shade_factor(z, shade)
    rgb[land] = np.clip(colormap(z[land], list(LAND_HEIGHT_M.stops)) * factor[land][:, None], 0, 255)
    depth = np.clip(-z / 6000.0, 0.0, 1.0)[..., None]
    rgb[~land] = (OCEAN_SHALLOW * (1.0 - depth) + OCEAN_DEEP * depth)[~land]
    return rgb


def layer_fields(t: np.ndarray, t_smooth: np.ndarray, p: np.ndarray, codes: np.ndarray, available: np.ndarray,
                 z: np.ndarray, shade: float, layers: tuple[str, ...]) -> dict[str, np.ndarray]:
    """每个图层在 0.1° 网格上的 RGB（纬度数, 经度数, 3）。生物群系按 t（和柯本一致）算，气温图按 t_smooth 画。"""
    ocean = z <= 0
    depth = np.clip(-z / 6000.0, 0.0, 1.0)[..., None]
    ocean_rgb = OCEAN_SHALLOW * (1.0 - depth) + OCEAN_DEEP * depth
    values = layer_values(t_smooth, p)
    out = {}
    for name in layers:
        if name == "koppen":
            out[name] = colorize(z, codes, shade).astype(np.float32)
        elif name == "terrain":
            out[name] = terrain_field(z, shade)
        elif name == "veg":
            by_cell = layer_values(t, p)
            grid = whittaker(by_cell["tsurf"], by_cell["prec"], available)
            colors = np.array([b[2] for b in BIOMES], dtype=np.float32)
            rgb = np.zeros(z.shape + (3,), dtype=np.float32)
            land = available & (grid > 0)
            factor = shade_factor(z, shade)
            rgb[land] = np.clip(colors[grid[land] - 1] * factor[land][:, None], 0, 255)
            rgb[(z > 0) & ~land] = NO_DATA
            rgb[ocean] = ocean_rgb[ocean]
            out[name] = rgb
        elif name in LAYER_INFO:
            rgb = colormap(values[name], LAYER_INFO[name][0])
            rgb[ocean] = THEMATIC_OCEAN
            rgb[(z > 0) & ~available] = NO_DATA
            out[name] = rgb
    return out


def render(fields: dict[str, np.ndarray], width: int, supersample: int = 3, band_rows: int = 40,
           progress=None) -> tuple[dict[str, np.ndarray], tuple[int, int]]:
    """把 0.1° 网格上的 RGB 画到 Natural Earth 投影的画布上。返回 (每个图层的画布, (宽, 高))。

    一行一行带状地算（每个像素 supersample×supersample 个采样点），内存不随图的大小暴涨。
    """
    import pyproj

    proj = pyproj.Proj(proj="natearth")
    x_max = float(proj(180.0, 0.0)[0])
    y_max = float(proj(0.0, 90.0)[1])
    height = int(round(width * y_max / x_max))
    xs = np.linspace(-x_max, x_max, width)
    ys = np.linspace(y_max, -y_max, height)
    dx, dy = xs[1] - xs[0], ys[1] - ys[0]
    off = ((np.arange(supersample) + 0.5) / supersample - 0.5).astype(np.float64)
    n_sub = supersample * supersample
    edge_x, edge_y = natural_earth_edge(proj)
    half_pixel = 0.5 * min(abs(dx), abs(dy)) / supersample
    shape = (0, width, supersample, supersample)
    canvases = {name: np.zeros((height, width, 3), dtype=np.uint8) for name in fields}
    for r0 in range(0, height, band_rows):
        rows = np.arange(r0, min(height, r0 + band_rows))
        xx = xs[None, :, None, None] + off[None, None, None, :] * dx
        yy = ys[rows][:, None, None, None] + off[None, None, :, None] * dy
        xx, yy = np.broadcast_to(xx, (rows.size,) + shape[1:]), np.broadcast_to(yy, (rows.size,) + shape[1:])
        lon, lat = proj(xx.ravel(), yy.ravel(), inverse=True)
        # 在不在地图里按外轮廓判断：PROJ 的反算在轮廓外不报错，会把点折到极点那一行上（见 hero_map.to_natural_earth）
        inside = (np.isfinite(lat) & np.isfinite(lon)
                  & (np.abs(xx.ravel()) <= np.interp(yy.ravel(), edge_y, edge_x) + half_pixel)).astype(np.float32)
        lat0, lon0 = np.nan_to_num(lat), np.nan_to_num(lon)
        count = inside.reshape(-1, n_sub).sum(axis=1)
        where = (count > 0)[:, None]
        near_r = np.clip(((90.0 - lat0) / STEP).astype(np.int32), 0, NLAT - 1)  # 分类图用最近的一格
        near_c = ((lon0 + 180.0) / STEP).astype(np.int32) % NLON
        fr = (90.0 - lat0) / STEP - 0.5  # 连续量用双线性插值
        fc = (lon0 + 180.0) / STEP - 0.5
        r_a = np.clip(np.floor(fr).astype(np.int32), 0, NLAT - 2)
        c_a = np.floor(fc).astype(np.int32) % NLON
        c_b = (c_a + 1) % NLON
        w_r = np.clip(fr - r_a, 0.0, 1.0).astype(np.float32)[:, None]
        w_c = (fc - np.floor(fc)).astype(np.float32)[:, None]
        for name, field in fields.items():
            if name in CATEGORICAL:
                rgb = field[near_r, near_c]
            else:
                top = field[r_a, c_a] * (1.0 - w_c) + field[r_a, c_b] * w_c
                bottom = field[r_a + 1, c_a] * (1.0 - w_c) + field[r_a + 1, c_b] * w_c
                rgb = top * (1.0 - w_r) + bottom * w_r
            rgb = rgb.reshape(-1, n_sub, 3) * inside.reshape(-1, n_sub, 1)
            out = np.where(where, rgb.sum(axis=1) / np.maximum(count, 1.0)[:, None], OUT_OF_MAP)
            canvases[name][r0:r0 + rows.size] = np.clip(out + 0.5, 0, 255).astype(np.uint8).reshape(rows.size, width, 3)
        if progress is not None:
            progress(r0 + rows.size, height)
    return canvases, (width, height)


def _font(size: int):
    from PIL import ImageFont

    try:
        return ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", size)
    except OSError:
        return ImageFont.load_default()


def continuous_legend(path: Path, anchors: list, unit: str, step: int, title: str) -> None:
    """一条横向色标，带刻度。"""
    from PIL import Image, ImageDraw

    width, bar_h, pad = 1800, 56, 40
    lo, hi = float(anchors[0][0]), float(anchors[-1][0])
    image = Image.new("RGB", (width, bar_h + 150), (245, 245, 245))
    draw = ImageDraw.Draw(image)
    font = _font(30)
    draw.text((pad, 14), f"{title}（{unit}）", fill=(30, 30, 30), font=font)
    values = lo + (hi - lo) * np.arange(width - 2 * pad) / (width - 2 * pad - 1)
    bar = np.clip(colormap(values, anchors) + 0.5, 0, 255).astype(np.uint8)
    image.paste(Image.fromarray(np.repeat(bar[None, :, :], bar_h, axis=0), "RGB"), (pad, 66))
    tick = float(np.ceil(lo / step) * step)
    while tick <= hi:
        x = pad + (tick - lo) / (hi - lo) * (width - 2 * pad - 1)
        draw.line([(x, 66 + bar_h), (x, 66 + bar_h + 12)], fill=(60, 60, 60), width=2)
        text = f"{tick:g}"
        draw.text((x - draw.textlength(text, font=font) / 2, 66 + bar_h + 16), text, fill=(30, 30, 30), font=font)
        tick += step
    draw.rectangle([pad, 66, pad + width - 2 * pad - 1, 66 + bar_h - 1], outline=(120, 120, 120))
    image.save(path)


def class_legend(path: Path, grid: np.ndarray, weights: np.ndarray, land: np.ndarray, title: str, biome: bool) -> None:
    """分类图层的图例：只列图里出现过的类，按面积从大到小，带上占陆地的比例。"""
    from PIL import Image, ImageDraw

    if biome:
        names = {i + 1: b[1] for i, b in enumerate(BIOMES)}
        colors = {i + 1: tuple(int(x) for x in b[2]) for i, b in enumerate(BIOMES)}
    else:
        names = {entry["value"]: entry["name_zh"] for entry in legend_zh()}
        colors = {entry["value"]: tuple(int(x) for x in entry["color"]) for entry in legend_zh()}
    totals = np.bincount(grid.ravel(), weights=(weights * land).ravel(), minlength=64)
    order = [int(c) for c in np.argsort(-totals) if c > 0 and totals[c] > 0]
    columns, cell_h, cell_w, swatch = 2, 54, 560, 38
    per_column = (len(order) + columns - 1) // columns
    image = Image.new("RGB", (40 + columns * cell_w, 90 + per_column * cell_h), (245, 245, 245))
    draw = ImageDraw.Draw(image)
    font = _font(28)
    draw.text((40, 18), title, fill=(30, 30, 30), font=font)
    total = float(totals[1:].sum())
    for i, code in enumerate(order):
        x = 40 + (i // per_column) * cell_w
        y = 80 + (i % per_column) * cell_h
        draw.rectangle([x, y, x + swatch, y + swatch], fill=colors[code], outline=(110, 110, 110))
        draw.text((x + swatch + 16, y + 2), f"{names[code]}  {totals[code] / total:.1%}", fill=(30, 30, 30), font=font)
    image.save(path)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--nc", default="", help="模拟输出；只出地形图（--layers terrain）的时候可以不给")
    parser.add_argument("--terrain", default="", help="route_fine_terrain.py 输出的 .npy")
    parser.add_argument("--modern", action="store_true", help="用现今地形（验证出图流程用）")
    parser.add_argument("--layers", default=",".join(LAYERS), help="逗号分隔，见文件开头")
    parser.add_argument("--out", default="E:/Temp/edt/bc/hero/game_8k")
    parser.add_argument("--width", type=int, default=8192)
    parser.add_argument("--lapse", type=float, default=6.5)
    parser.add_argument("--shade", type=float, default=0.3)
    parser.add_argument("--supersample", type=int, default=3, help="每个像素取几乘几个采样点")
    args = parser.parse_args(argv)
    if args.modern == bool(args.terrain):
        parser.error("--terrain 和 --modern 二选一")
    layers = tuple(x for x in args.layers.split(",") if x)
    unknown = [x for x in layers if x not in LAYERS]
    if unknown:
        parser.error(f"不认识的图层：{unknown}")

    from PIL import Image

    z = etopo_0p1() if args.modern else np.load(args.terrain).astype(np.float32)
    climate_layers = tuple(name for name in layers if name not in TERRAIN_ONLY)
    if climate_layers and not args.nc:
        parser.error("地形图以外的图层都要 --nc")
    codes = available = veg_grid = None
    fields = {name: terrain_field(z, args.shade) for name in layers if name in TERRAIN_ONLY}
    if climate_layers:
        t, t_smooth, p, codes, available = fine_fields(Path(args.nc), z, args.lapse)
        values, by_cell = layer_values(t_smooth, p), layer_values(t, p)
        for name in climate_layers:
            if name in LAYER_INFO:
                unit = LAYER_INFO[name][1]
                print(f"{LAYER_INFO[name][3]}：陆地上 {values[name][available].min():.0f} 到 {values[name][available].max():.0f} {unit}")
        fields.update(layer_fields(t, t_smooth, p, codes, available, z, args.shade, climate_layers))
        veg_grid = whittaker(by_cell["tsurf"], by_cell["prec"], available)
        del t, t_smooth, p
    start, tick = time.monotonic(), [0]

    def progress(done: int, total: int) -> None:
        if done == total or done - tick[0] >= 400:
            tick[0] = done
            print(f"  出图 {done}/{total} 行，用时 {time.monotonic() - start:.0f} 秒", flush=True)

    canvases, (width, height) = render(fields, args.width, args.supersample, progress=progress)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    weights = np.cos(np.deg2rad(LAT_F))[:, None] * np.ones((1, NLON))
    for name in layers:
        path = out_dir / f"{name}.png"
        Image.fromarray(canvases[name], "RGB").save(path)
        print(f"已存 {path}（{width}×{height}）", flush=True)
        if name in LAYER_INFO:
            anchors, unit, step, title = LAYER_INFO[name]
            continuous_legend(out_dir / f"{name}_legend.png", anchors, unit, step, title)
        elif name == "terrain":
            continuous_legend(out_dir / "terrain_legend.png", list(LAND_HEIGHT_M.stops), "米", 1000, "陆地高度")
        elif name == "koppen":
            class_legend(out_dir / "koppen_legend.png", codes, weights, available, "柯本气候分区", biome=False)
        elif name == "veg":
            class_legend(out_dir / "veg_legend.png", veg_grid, weights, available, "生物群系（示意）", biome=True)
    print(f"全部完成，用时 {time.monotonic() - start:.0f} 秒")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
