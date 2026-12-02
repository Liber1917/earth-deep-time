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
