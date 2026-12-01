"""逐帧生成器：把现代地球的地形沿板块路线搬到 0 到 -250 Ma 的每一帧。

约定（与交叉验证一致，见 tests/scientific_validation/test_rotation_crosscheck.py）：
- model.absolute(plate, t) 把 "t 时刻的位置" 映回 "现今"。
- 生成 t 时刻的帧 = 对每个目标格（现今坐标），用逆旋转求出它当时在哪，再去现代
  地形上取那一点的高程（双线性，经度环绕、纬度截断）。刚性搬运，无侵蚀。
"""

from __future__ import annotations

import collections
import math

import numpy as np

from science.trajectory.plates import PlateLookupGrid, RotationModel
from science.trajectory.rotations import (
    lonlat_to_vector,
    quat_conjugate,
    quat_rotate,
    vector_to_lonlat,
)


def bilinear_sample(grid: np.ndarray, lon: float, lat: float) -> float:
    """在现代网格（格中心约定，第 0 行最北、第 0 列 -180°）上**最近邻**取值。

    不用双线性：海岸线附近，陆地(约 +100 m)和海洋(约 -3000 m)的插值会把海边点
    拉成负值（海洋值大两个量级），陆地面积逐帧系统性收缩——2026-11-29 冒烟实测
    陆地占比从 34% 掉到 25%。改用最近邻后陆地面积守恒；海岸线成台阶状，与
    "粗网格用色块铺满，不做平滑"的贴图约定一致（docs/architecture/web-assets.md）。
    """
    height, width = grid.shape
    x = (lon + 180.0) / 360.0 * width - 0.5
    y = (90.0 - lat) / 180.0 * height - 0.5
    x0 = min(width - 1, max(0, round(x) % width))
    y0 = min(height - 1, max(0, round(y)))
    return float(grid[y0, x0])


def frame_elevation(
    model: RotationModel,
    lookup: PlateLookupGrid,
    modern_grid: np.ndarray,
    time_ma: float,
) -> np.ndarray:
    """生成 time_ma（负数或 0，GPlates 惯例）时刻的高程场，形状同 modern_grid。

    time_ma=0 返回现代网格本身（恒等）。

    用"散射"而不是"逐格回查"：每块现代地壳带着自己的高程飞到 t 时刻的位置
    （p = conj(q)·m），写进最近的目标格。2026-11-29 教训：按"目标格的现代板块
    归属"回查会沿着现代板块边界把运动中的大陆裁断，地块看起来一块块消失。
    同一目标格被多个板块写入时，保留地势高的一方（陆地不被海洋覆盖，
    碰撞带并成一片高地）。
    无人写入的格（理论上只有极端压缩的缝隙）用最近的已写入格回填。
    """
    height, width = modern_grid.shape
    if time_ma == 0:
        return modern_grid.copy()

    best_dist = np.full((height, width), np.inf)
    out = np.full((height, width), np.nan)

    cells_by_plate: dict[int, list[tuple[int, int]]] = collections.defaultdict(list)
    for row in range(height):
        for col in range(width):
            plate = lookup.grid[row][col]
            if plate is not None:
                cells_by_plate[plate].append((row, col))

    lat_center = 90.0 - (np.arange(height) + 0.5) * 180.0 / height
    for plate, cells in cells_by_plate.items():
        q = model.absolute(plate, time_ma)
        qc = quat_conjugate(q)
        for row, col in cells:
            value = modern_grid[row, col]
            v = lonlat_to_vector(-180.0 + (col + 0.5) * 360.0 / width, lat_center[row])
            p_lon, p_lat = vector_to_lonlat(quat_rotate(qc, v))
            x = (p_lon + 180.0) / 360.0 * width - 0.5
            y = (90.0 - p_lat) / 180.0 * height - 0.5
            tx = min(width - 1, max(0, int(round(x)))) % width
            ty = min(height - 1, max(0, int(round(y))))
            # 球面角距离的近似：经度差按 cos(纬度) 收缩
            dlon = abs((x - tx) if abs(x - tx) <= width / 2 else width - abs(x - tx))
            dist = math.hypot(dlon, y - ty)
            # 碰撞规则：目标格已被写入时，保留地势高的一方（陆地不被海洋覆盖，
            # 碰撞带并成一片高地——现实中的大陆碰撞是褶皱合并，不是隐没）。
            if np.isnan(out[ty, tx]) or value > out[ty, tx]:
                best_dist[ty, tx] = dist
                out[ty, tx] = value

    _fill_unwritten(out)
    return out


def _fill_unwritten(out: np.ndarray) -> None:
    """NaN 格取最近的已写入格（逐圈扩散，多数投票）。"""
    height, width = out.shape
    for _pass in range(max(height, width)):
        pending = [(r, c) for r in range(height) for c in range(width) if np.isnan(out[r, c])]
        if not pending:
            return
        updates: dict[tuple[int, int], float] = {}
        for r, c in pending:
            votes = []
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue
                    rr, cc = r + dr, (c + dc) % width
                    if 0 <= rr < height and not np.isnan(out[rr, cc]):
                        votes.append(float(out[rr, cc]))
            if votes:
                votes.sort()
                updates[(r, c)] = votes[len(votes) // 2]
        if not updates:
            return
        for (r, c), v in updates.items():
            out[r, c] = v


def land_fraction(elevation: np.ndarray, sea_level_m: float = 0.0, area_weighted: bool = True) -> float:
    """陆地占比（高程 > 海平面）。

    面积加权（默认）：1° 格的实际面积 ∝ cos(纬度)，不加权的话，大陆向赤道汇聚时
    覆盖的格点数变少，陆地面积看起来会"缩水"——2026-11-29 冒烟实测 34%→25% 的假漂移。
    """
    land = elevation > sea_level_m
    if not area_weighted:
        return float(land.mean())
    height = elevation.shape[0]
    lat = 90.0 - (np.arange(height) + 0.5) * 180.0 / height
    weights = np.cos(np.deg2rad(lat))[:, None] * np.ones((1, elevation.shape[1]))
    return float((weights * land).sum() / weights.sum())


def plate_centroids(lookup: PlateLookupGrid) -> dict[int, tuple[float, float]]:
    """每个板块的质心（其覆盖格的球面平均位置），给速度检查用。"""
    vectors: dict[int, list[np.ndarray]] = collections.defaultdict(list)
    height, width = lookup.height, lookup.width
    for row in range(height):
        lat = 90.0 - (row + 0.5) * 180.0 / height
        for col in range(width):
            plate = lookup.grid[row][col]
            if plate is not None:
                vectors[plate].append(lonlat_to_vector(-180.0 + (col + 0.5) * 360.0 / width, lat))
    out: dict[int, tuple[float, float]] = {}
    for plate, vecs in vectors.items():
        mean = np.mean(np.array(vecs), axis=0)
        out[plate] = vector_to_lonlat(mean)
    return out
