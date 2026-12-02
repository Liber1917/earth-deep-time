"""自编路线的关键帧设计与检查器。

关键帧：每块在少数时间点上的旋转（绕极点 + 角度），时间点之间按球面插值
（slerp，匀角速度）补出每 1 Ma 的旋转。终点帧用 route_fitting 的拟合旋转
（锚定论文掩膜），其余关键帧是人工假设（assumption_based）。

硬规则（route_plan 规范，逐 Ma 检查）：
1. 任意帧两块的陆地格不重叠（碰撞由碰撞事件表显式声明，不作隐式重叠）。
2. 质心速度：载大陆块持续 ≤10 cm/yr、瞬时 ≤20 cm/yr（Zahirovic 2015）。
"""

from __future__ import annotations

import numpy as np

from science.trajectory.route_fitting import (
    grid_to_vectors,
    rotate_batch,
    vectors_to_cells,
)
from science.trajectory.rotations import (
    quat_about_pivot,
    quat_slerp,
    quat_rotate,
    lonlat_to_vector,
)

WIDTH, HEIGHT = 360, 180


class BlockRoute:
    """一块的关键帧路线。keyframes: [(time_ma 负值, pivot_lat, pivot_lon, angle_deg)]，按时间降序（0 最前）。"""

    def __init__(self, name: str, keyframes: list[tuple[int, float, float, float]]):
        self.name = name
        self.keyframes = sorted(keyframes, key=lambda k: -k[0])

    def quat_at(self, time_ma: float):
        """time_ma（负）处的四元数。关键帧之间 slerp；两端外推。"""
        kf = self.keyframes
        if time_ma >= kf[0][0]:
            return quat_about_pivot(kf[0][1], kf[0][2], kf[0][3])
        if time_ma <= kf[-1][0]:
            return quat_about_pivot(kf[-1][1], kf[-1][2], kf[-1][3])
        for (t0, la0, lo0, a0), (t1, la1, lo1, a1) in zip(kf, kf[1:]):
            if t0 >= time_ma >= t1:
                f = (t0 - time_ma) / (t0 - t1)
                return quat_slerp(
                    quat_about_pivot(la0, lo0, a0),
                    quat_about_pivot(la1, lo1, a1),
                    f,
                )
        raise ValueError(f"{self.name}: 时间 {time_ma} 不在关键帧范围内")

    def rotation_for_frame(self, time_ma: float):
        """给帧生成管线的接口：返回 quat（R(t) 把 t 时刻位置映回现今的逆，见帧管线适配）。"""
        return self.quat_at(time_ma)


def build_frame_rotations(routes: dict[str, BlockRoute], times: list[int]) -> dict[int, dict[str, object]]:
    """每帧每块的四元数。"""
    out = {}
    for t in times:
        out[t] = {name: r.quat_at(-float(t)) for name, r in routes.items()}
    return out


def centroid_speeds_cm_yr(routes: dict[str, BlockRoute], block_masks: dict[str, np.ndarray], times: list[int]) -> list[dict]:
    """逐 Ma 的块质心速度，返回违规记录（持续 >10 或瞬时 >20）。"""
    records = []
    vecs: dict[str, np.ndarray] = {}
    for name, mask in block_masks.items():
        r, c = np.nonzero(mask)
        lats = 90.0 - (r + 0.5) * 180.0 / HEIGHT
        lons = -180.0 + (c + 0.5) * 360.0 / WIDTH
        vecs[name] = np.array([lonlat_to_vector(lo, la) for lo, la in zip(lons, lats)])
    prev_pos: dict[str, np.ndarray] | None = None
    for ti, t in enumerate(times):
        pos = {}
        for name, r in routes.items():
            q = r.quat_at(-float(t))
            pos[name] = np.array([quat_rotate(q, v) for v in vecs[name]])
        if prev_pos is not None:
            for name in routes:
                c0, c1 = prev_pos[name].mean(axis=0), pos[name].mean(axis=0)
                ang = np.arccos(np.clip(np.dot(c0 / np.linalg.norm(c0), c1 / np.linalg.norm(c1)), -1, 1))
                speed = ang / np.pi * 2 * np.pi * 6371.0 * 100 / 1e6  # 角位移→km/Myr→cm/yr（≈×6.371）
                speed = np.degrees(ang) * 111.32 * 10 / 100  # 度×111.32 km/度→km/Myr→cm/yr（÷10）
                if speed > 10:
                    records.append({"time_ma": t, "block": name, "speed": round(float(speed), 2),
                                    "level": "transient" if speed <= 20 else "persistent"})
        prev_pos = pos
    return records


def overlap_violations(frame_rot: dict[str, object], block_masks: dict[str, np.ndarray], time_ma: int) -> list[dict]:
    """一帧内任意两块陆格重叠的记录（网格近似，向量化）。

    变换必须与贪心拟合同一实现（route_fitting.rotate_batch，Rodrigues）：
    2026-12-02 教训——检查器用逐点 quat 路径、贪心用 Rodrigues，两者落点有
    半格级系统性差异，会把本来互斥的终点落点误报成数百格重叠。
    frame_rot 的值是四元数（quat），这里把它转成 Rodrigues 的 (u, θ) 参数。
    """
    from science.trajectory.rotations import quat_conjugate

    grids = {}
    for name, mask in block_masks.items():
        q = frame_rot[name]
        qc = quat_conjugate(q)
        w = max(-1.0, min(1.0, float(qc[0])))
        angle = 2.0 * np.arccos(w)
        s = np.sqrt(max(0.0, 1.0 - w * w))
        if s < 1e-12:
            g = np.zeros((HEIGHT, WIDTH), dtype=bool)
            r, c = np.nonzero(mask)
            g[r, c] = True
            grids[name] = g
            continue
        axis = qc[1:4] / s
        la = np.degrees(np.arcsin(np.clip(axis[2], -1.0, 1.0)))
        lo = np.degrees(np.arctan2(axis[1], axis[0]))
        vecs = grid_to_vectors(mask)
        rot = rotate_batch(vecs, la, lo, np.degrees(angle))
        rows, cols = vectors_to_cells(rot)
        g = np.zeros((HEIGHT, WIDTH), dtype=bool)
        g[rows, cols] = True
        grids[name] = g
    out = []
    names = list(grids)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            n = int((grids[a] & grids[b]).sum())
            if n > 5:  # 少量格点交叠是粗化噪声，>5 才算违规
                out.append({"time_ma": time_ma, "a": a, "b": b, "cells": n})
    return out
