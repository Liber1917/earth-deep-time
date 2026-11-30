"""球面有限旋转：四元数表示，支持合成、插值、角速度。

约定（写代码前定死，和 pygplates 的交叉验证就是核对这套约定）：
- 经纬度单位是"度"。旋转的"轴"用 (lat, lon) 纬度在前表示，角度是度。
- 四元数 q 作用在单位向量上：p' = q p q*（右手系，x=lon0/lat0, y=lon90, z=北极）。
- compose(A, B) 表示"先按 B 转，再按 A 转"。
- 时间：GPlates 惯例，Ma 为单位，未来是负数。R(t) 把"t 时刻的位置"映回"现今的位置"。
"""

from __future__ import annotations

import math

import numpy as np

EARTH_RADIUS_KM = 6371.0
DEG2RAD = math.pi / 180.0
RAD2DEG = 180.0 / math.pi

# 四元数是 [w, x, y, z]
Quat = np.ndarray


def quat_normalize(q: Quat) -> Quat:
    n = math.sqrt(float(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]))
    if n == 0.0:
        raise ValueError("零四元数无法归一化")
    return q / n


def quat_from_axis_angle(axis: np.ndarray, angle_rad: float) -> Quat:
    n = float(np.linalg.norm(axis))
    if n == 0.0:
        return np.array([1.0, 0.0, 0.0, 0.0])
    s = math.sin(angle_rad / 2.0)
    return np.array([math.cos(angle_rad / 2.0), *(axis / n * s)])


def lonlat_to_vector(lon_deg: float, lat_deg: float) -> np.ndarray:
    """经纬度 → 单位向量。经度 0 在 +x，东经 90 在 +y，北极 +z。"""
    lon = lon_deg * DEG2RAD
    lat = lat_deg * DEG2RAD
    return np.array([math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)])


def vector_to_lonlat(v: np.ndarray) -> tuple[float, float]:
    n = float(np.linalg.norm(v))
    if n == 0.0:
        raise ValueError("零向量没有经纬度")
    v = v / n
    lon = math.atan2(v[1], v[0]) * RAD2DEG
    lat = math.asin(max(-1.0, min(1.0, float(v[2])))) * RAD2DEG
    return lon, lat


def quat_about_pivot(lat_deg: float, lon_deg: float, angle_deg: float) -> Quat:
    """绕 (lat, lon) 处的极点按 angle（度，右手方向）旋转。角度 0 是恒等。"""
    lat = lat_deg * DEG2RAD
    lon = lon_deg * DEG2RAD
    # 轴向量：先在赤道上指向 lon，再抬到纬度 lat。
    axis = np.array([math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)])
    return quat_from_axis_angle(axis, angle_deg * DEG2RAD)


def quat_compose(outer: Quat, inner: Quat) -> Quat:
    """先按 inner 转，再按 outer 转。"""
    w1, x1, y1, z1 = outer
    w2, x2, y2, z2 = inner
    return np.array(
        [
            w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
            w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
            w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
            w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
        ]
    )


def quat_conjugate(q: Quat) -> Quat:
    return np.array([q[0], -q[1], -q[2], -q[3]])


def quat_rotate(q: Quat, v: np.ndarray) -> np.ndarray:
    """把单位向量 v 按 q 旋转（v 也可以是任意长度的向量，长度不变）。"""
    qc = quat_conjugate(q)
    # 展开四元数乘法：v 当成纯四元数 [0, vx, vy, vz]
    w, x, y, z = q
    vx, vy, vz = v
    # t = q * v_quat
    tw = -x * vx - y * vy - z * vz
    tx = w * vx + y * vz - z * vy
    ty = w * vy + z * vx - x * vz
    tz = w * vz + x * vy - y * vx
    # result = t * q*
    return np.array(
        [
            tx * qc[0] + tw * qc[1] + (ty * qc[3] - tz * qc[2]),
            ty * qc[0] + tw * qc[2] + (tz * qc[1] - tx * qc[3]),
            tz * qc[0] + tw * qc[3] + (tx * qc[2] - ty * qc[1]),
        ]
    )


def quat_slerp(a: Quat, b: Quat, fraction: float) -> Quat:
    """两个旋转之间的球面插值。fraction=0 得 a，1 得 b。走的是短弧。"""
    dot = float(a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3])
    # 走短弧：点积为负时把 b 取反。
    if dot < 0.0:
        b = -b
        dot = -dot
    dot = min(1.0, dot)
    theta = math.acos(dot)
    if theta < 1e-12:
        return quat_normalize(a + (b - a) * fraction)
    s = math.sin(theta)
    return quat_normalize((math.sin((1.0 - fraction) * theta) / s) * a + (math.sin(fraction * theta) / s) * b)


def angular_velocity_rad_per_myr(q_younger: Quat, q_older: Quat, dt_myr: float) -> np.ndarray:
    """两个时刻的有限旋转之差 → 角速度向量（弧度/百万年，地固系下）。

    q 把"过去的位置"映回"现今"。 younger 比 older 离现今更近（时间值更大，如 -50 比 -100 大）。
    """
    if dt_myr <= 0:
        raise ValueError("dt_myr 必须为正")
    # 从 older 到 younger 又转了多少：dq = q_younger ∘ conj(q_older)
    dq = quat_compose(q_younger, quat_conjugate(q_older))
    w = min(1.0, max(-1.0, float(dq[0])))
    angle = 2.0 * math.acos(w)
    s = math.sqrt(max(0.0, 1.0 - w * w))
    if s < 1e-15:
        return np.zeros(3)
    axis = dq[1:4] / s
    return axis * (angle / dt_myr)


def velocity_cm_per_yr(omega_rad_per_myr: np.ndarray, lat_deg: float, lon_deg: float) -> float:
    """角速度在给定点产生的线速度（厘米/年）。"""
    r = lonlat_to_vector(lon_deg, lat_deg) * EARTH_RADIUS_KM
    v = np.cross(omega_rad_per_myr, r)  # 千米/百万年
    speed_km_per_myr = float(np.linalg.norm(v))
    return speed_km_per_myr * 100.0 * 1e3 / 1e6  # km/Myr → cm/yr
