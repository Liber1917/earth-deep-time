"""现代大陆的分块定义（自编路线用）。

每块是"现代 1° 陆地掩膜 × 经纬范围"的布尔掩膜。分块是人工假设（块边界
本来就没有严格定义），页面的假设清单会写明。范围按地理常识手写，边界处
允许同一格属于多块（生成帧时按"每格最高分"处理，重叠不影响最终地形）。
"""

from __future__ import annotations

import numpy as np

WIDTH, HEIGHT = 360, 180


def _box(lona: float, lonb: float, lata: float, latb: float):
    """生成 (现代陆地掩膜) → 块掩膜的函数。经度按 [-180,180)。"""

    def make(land: np.ndarray) -> np.ndarray:
        rows = np.arange(HEIGHT)
        cols = np.arange(WIDTH)
        lats = 90.0 - (rows + 0.5) * 180.0 / HEIGHT
        lons = -180.0 + (cols + 0.5) * 360.0 / WIDTH
        m_lat = (lats >= lata) & (lats < latb)
        if lona <= lonb:
            m_lon = (lons >= lona) & (lons < lonb)
        else:  # 跨 180°
            m_lon = (lons >= lona) | (lons < lonb)
        return land & m_lat[:, None] & m_lon[None, :]

    return make


# 十一块划分：边界是人工假设，页面的假设清单会写明。
# 经纬框允许交叠（0 Ma 原始分块）；mutually_exclusive() 生成检查用的互斥版。
MODERN_BLOCKS: dict[str, object] = {
    "北美": _box(-170, -52, 14, 72),
    "格陵兰": _box(-58, -18, 58, 84),
    "南美": _box(-82, -33, -56, 13),
    "欧洲": _box(-12, 42, 35, 72),
    "非洲": _box(-19, 52, -36, 36),
    "亚洲": _box(42, 180, 5, 78),
    "中东与南亚": _box(40, 92, 4, 40),
    "印度": _box(66, 92, 6, 32),
    "东南亚群岛": _box(92, 180, -12, 22),
    "澳洲": _box(110, 155, -50, -8),
    "南极洲": _box(-180, 180, -90, -58),
}


def mutually_exclusive(land: np.ndarray) -> dict[str, np.ndarray]:
    """交叠分块 → 每格只归一块（按字典顺序 first-wins）。

    帧地形管线用散射（多块写同格取高地），不受交叠影响；重叠检查器必须用
    互斥版，否则分块交叠会被误报为路线穿插（2026-12-02 实测亚洲-中东 1100 格
    恒定"重叠"即是此假象）。
    """
    out: dict[str, np.ndarray] = {}
    taken = np.zeros((HEIGHT, WIDTH), dtype=bool)
    for name, make in MODERN_BLOCKS.items():
        m = make(land) & ~taken
        out[name] = m
        taken |= m
    return out


# 连在一起的大陆要作为一整块刚体移动："并成一块以后的名字 → 并哪几块"。
# 2026-12-06 之前没有这一步，上面的分块各转各的。欧洲和亚洲在终点各奔东西，中间裂开一个
# 几百公里宽的海湾，看上去像亚欧大陆被切了一刀（用户在主图上看出来的）。
# 拟合终点和出地形都用 rigid_blocks，不用 mutually_exclusive。
RIGID_GROUPS = {"欧亚": ("欧洲", "亚洲")}


def rigid_blocks(land: np.ndarray) -> dict[str, np.ndarray]:
    """互斥分块 → 刚体块：RIGID_GROUPS 里的几块并成一块，没有陆地的块去掉。"""
    merged: dict[str, np.ndarray] = {}
    for name, mask in mutually_exclusive(land).items():
        group = next((g for g, members in RIGID_GROUPS.items() if name in members), name)
        merged[group] = merged[group] | mask if group in merged else mask
    return {name: mask for name, mask in merged.items() if mask.any()}
