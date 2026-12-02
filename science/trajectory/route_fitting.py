"""自编路线的终点拟合：给定一个现代大陆块的格点集和一个终点陆海掩膜，
用 scipy 优化求一个欧拉旋转，让该块转到终点上时落在终点陆地内的格点最多。

科学性质：终点帧与已发表情景锚定（论文掩膜），中间关键帧是人工假设
（assumption_based）。拟合得到的旋转是"块级近似"，块内部形状保持刚体。

约定：
- 时间用 GPlates 惯例（未来为负）：Aurica 终点 -250，Amasia 终点 -200。
- 旋转用四元数（与 science/trajectory/rotations.py 一致）。
- 格点均在 1° 全球网格上（360×180，行 0 最北，列 0 在 -180°）。

实现注记：得分函数必须向量化。差分进化一次拟合要做数万次评估，纯 Python
逐点循环（quat_rotate 单点版）慢一个数量级以上（2026-12-02 原型实测教训）。
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import differential_evolution

WIDTH, HEIGHT = 360, 180
DEG2RAD = np.pi / 180.0


def grid_to_vectors(mask: np.ndarray) -> np.ndarray:
    """掩膜为 True 的格心 → 单位向量数组 (N,3)。"""
    rows, cols = np.nonzero(mask)
    lats = (90.0 - (rows + 0.5) * 180.0 / HEIGHT) * DEG2RAD
    lons = (-180.0 + (cols + 0.5) * 360.0 / WIDTH) * DEG2RAD
    cl = np.cos(lats)
    return np.column_stack([cl * np.cos(lons), cl * np.sin(lons), np.sin(lats)])


def rotate_batch(vecs: np.ndarray, lat0_deg: float, lon0_deg: float, angle_deg: float) -> np.ndarray:
    """批量 Rodrigues 旋转：r = v·cosθ + (u×v)·sinθ + u(u·v)(1-cosθ)。

    用 Rodrigues 而不是手写四元数展开：2026-12-02 实测四元数展开 ty 项符号写错
    （应为 -ty·z）且被"Aurica 终点覆盖现代非洲位置"的巧合掩盖（恒等高分），
    澳洲块被映射到终点外。Rodrigues 三项结构一目了然。
    """
    la, lo, th = lat0_deg * DEG2RAD, lon0_deg * DEG2RAD, angle_deg * DEG2RAD
    u = np.array([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])
    c, s = np.cos(th), np.sin(th)
    cross = np.cross(u, vecs)  # (N,3)
    dot = vecs @ u  # (N,)
    return vecs * c + cross * s + np.outer(dot * (1.0 - c), u)


def vectors_to_cells(rotated: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """旋转后的单位向量 → 格点 (row, col) 数组。"""
    v = rotated
    lat = np.arcsin(np.clip(v[:, 2], -1.0, 1.0))
    lon = np.arctan2(v[:, 1], v[:, 0])
    cols = np.floor((lon / DEG2RAD + 180.0) / 360.0 * WIDTH).astype(int) % WIDTH
    rows = np.floor((90.0 - lat / DEG2RAD) / 180.0 * HEIGHT).astype(int)
    rows = np.clip(rows, 0, HEIGHT - 1)
    return rows, cols


def hit_fraction(params: tuple[float, float, float], vecs: np.ndarray, target: np.ndarray) -> float:
    """绕极点 (lat0, lon0) 转 angle 后，块格点落在终点陆地内的比例。"""
    rows, cols = vectors_to_cells(rotate_batch(vecs, *params))
    return float(target[rows, cols].mean())


def fit_score_with_penalty(
    params: tuple[float, float, float],
    vecs: np.ndarray,
    target: np.ndarray,
    centroid_now: np.ndarray,
    lambda_disp: float = 0.15,
) -> float:
    """得分 = 命中率 − 位移惩罚（质心角位移的归一化）。

    2026-12-02 关键发现：只最大化命中率会让差分进化找到"最小位移解"（终点
    掩膜覆盖现代大陆位置时，原地不动也满分），地质叙事错误。加位移惩罚后，
    块会走最短路径进入终点陆地内最近的位置（就近聚拢=最小工作假设）。
    """
    hit = hit_fraction(params, vecs, target)
    rotated = rotate_batch(vecs, *params)
    c_new = rotated.mean(axis=0)
    c_new /= np.linalg.norm(c_new)
    ang = np.arccos(np.clip(float(np.dot(centroid_now, c_new)), -1.0, 1.0))  # 0~π
    return hit - lambda_disp * (ang / np.pi)


def fit_block_greedy(
    block_mask: np.ndarray,
    available_mask: np.ndarray,
    lambda_disp: float = 0.15,
    seed: int = 42,
    maxiter: int = 120,
    popsize: int = 30,
) -> dict:
    """贪心占用拟合：在 available（剩余终点陆地）内找命中率×位移惩罚最优的旋转。

    返回旋转参数、命中率和"块落点掩膜"（调用方负责把它从 available 里剔除）。
    """
    vecs = grid_to_vectors(block_mask)
    c_now = vecs.mean(axis=0)
    c_now /= np.linalg.norm(c_now)

    def neg(params):
        return -fit_score_with_penalty(tuple(params), vecs, available_mask, c_now, lambda_disp)

    result = differential_evolution(
        neg,
        bounds=[(-90.0, 90.0), (-180.0, 180.0), (-180.0, 180.0)],
        seed=seed,
        maxiter=maxiter,
        popsize=popsize,
        tol=0.001,
        polish=True,
    )
    params = (float(result.x[0]), float(result.x[1]), float(result.x[2]))
    rows, cols = vectors_to_cells(rotate_batch(vecs, *params))
    occupied = np.zeros((HEIGHT, WIDTH), dtype=bool)
    occupied[rows, cols] = True
    return {
        "pivot_lat": params[0],
        "pivot_lon": params[1],
        "angle_deg": params[2],
        "hit_fraction": hit_fraction(params, vecs, available_mask),
        "occupied": occupied,
    }


def fit_block_to_target(
    block_mask: np.ndarray,
    target_mask: np.ndarray,
    pivot_lat_bounds: tuple[float, float] = (-90.0, 90.0),
    pivot_lon_bounds: tuple[float, float] = (-180.0, 180.0),
    angle_bounds: tuple[float, float] = (-180.0, 180.0),
    seed: int = 42,
    maxiter: int = 120,
    popsize: int = 30,
) -> dict:
    """差分进化拟合单块终点旋转（全局搜索，polish 收尾）。"""
    vecs = grid_to_vectors(block_mask)

    def neg_score(params):
        return -hit_fraction(tuple(params), vecs, target_mask)

    result = differential_evolution(
        neg_score,
        bounds=[pivot_lat_bounds, pivot_lon_bounds, angle_bounds],
        seed=seed,
        maxiter=maxiter,
        popsize=popsize,
        tol=0.001,
        polish=True,
    )
    return {
        "pivot_lat": float(result.x[0]),
        "pivot_lon": float(result.x[1]),
        "angle_deg": float(result.x[2]),
        "score": float(-result.fun),
    }
