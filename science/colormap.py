"""把数值变成颜色。色带是显示上的选择，不是科学数据；数值和单位都来自数据本身。"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise

import numpy as np


@dataclass(frozen=True)
class ColorRamp:
    """一条色带。stops 是 (数值, (r, g, b)) 的列表，数值必须严格递增。

    超出两端的数值用端点的颜色。NaN 和被标记为无效的格子完全透明。
    """

    stops: tuple

    def __post_init__(self) -> None:
        values = [s[0] for s in self.stops]
        if len(values) < 2 or any(b <= a for a, b in pairwise(values)):
            raise ValueError("色带的数值必须至少两个，并且严格递增")
        for _, rgb in self.stops:
            if len(rgb) != 3:
                raise ValueError("颜色必须是 (r, g, b)")

    def __call__(self, values, valid=None) -> np.ndarray:
        v = np.asarray(values, dtype=float)
        xs = np.array([s[0] for s in self.stops], dtype=float)
        colours = np.array([s[1] for s in self.stops], dtype=float)
        ok = np.isfinite(v)
        if valid is not None:
            ok &= np.asarray(valid, dtype=bool)
        # np.interp 会把 NaN 带进结果，先换成一个有限值，反正这些格子最后是透明的
        filled = np.where(ok, v, xs[0])
        rgb = np.stack([np.interp(filled, xs, colours[:, i]) for i in range(3)], axis=-1)
        alpha = np.where(ok, 255, 0).astype(np.uint8)[..., None]
        return np.concatenate([np.rint(rgb).astype(np.uint8), alpha], axis=-1)

    def legend(self) -> list[dict]:
        """给界面画图例用：数值和对应颜色。"""
        return [{"value": s[0], "color": [int(c) for c in s[1]]} for s in self.stops]


OCEAN_DEPTH_M = ColorRamp((
    (-8000.0, (0, 6, 40)),
    (-4000.0, (8, 40, 96)),
    (-1000.0, (24, 96, 150)),
    (-200.0, (70, 160, 190)),
    (0.0, (150, 205, 215)),
))
LAND_HEIGHT_M = ColorRamp((
    (0.0, (46, 125, 62)),
    (250.0, (92, 150, 70)),
    (1000.0, (168, 152, 86)),
    (2500.0, (140, 104, 70)),
    (4500.0, (160, 150, 140)),
    (8848.0, (250, 250, 250)),
))
SURFACE_AIR_TEMPERATURE_C = ColorRamp((
    (-35.0, (58, 30, 110)),
    (-20.0, (70, 100, 190)),
    (-10.0, (120, 175, 225)),
    (-0.001, (225, 238, 245)),
    (0.0, (238, 235, 190)),
    (10.0, (170, 205, 110)),
    (20.0, (235, 190, 70)),
    (30.0, (215, 100, 45)),
    (40.0, (150, 30, 30)),
))
PRECIPITATION_MM_DAY = ColorRamp((
    (0.0, (250, 246, 236)),
    (1.0, (214, 236, 226)),
    (2.0, (168, 208, 228)),
    (4.0, (96, 165, 218)),
    (7.0, (44, 95, 185)),
    (10.0, (22, 30, 100)),
))


def terrain_rgb(elevation_m, valid=None) -> np.ndarray:
    """地形配色：海面以下用海洋色带，以上用陆地色带，0 米处颜色明显不同。"""
    v = np.asarray(elevation_m, dtype=float)
    ok = np.isfinite(v)
    if valid is not None:
        ok &= np.asarray(valid, dtype=bool)
    sea = OCEAN_DEPTH_M(v, ok)
    land = LAND_HEIGHT_M(v, ok)
    return np.where((v < 0)[..., None], sea, land).astype(np.uint8)


def terrain_legend() -> list[dict]:
    return OCEAN_DEPTH_M.legend() + LAND_HEIGHT_M.legend()[1:]
