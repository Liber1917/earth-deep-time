"""PALEOMAP 逐帧管线的支撑模块。

- rotations：球面有限旋转（四元数），含合成、插值、角速度。
- plates：解析 GPlates 的旋转文件和 GPML 多边形，按板块归属把任意经纬度挂到板块上。
"""

from science.trajectory.plates import (
    PlateLookupGrid,
    PlatePolygons,
    RotationModel,
    load_rotation_model,
    load_terrane_polygons,
)
from science.trajectory.rotations import (
    Quat,
    angular_velocity_rad_per_myr,
    quat_about_pivot,
    quat_compose,
    quat_conjugate,
    quat_from_axis_angle,
    quat_normalize,
    quat_rotate,
    quat_slerp,
)

__all__ = [
    "PlateLookupGrid",
    "PlatePolygons",
    "Quat",
    "RotationModel",
    "angular_velocity_rad_per_myr",
    "load_rotation_model",
    "load_terrane_polygons",
    "quat_about_pivot",
    "quat_compose",
    "quat_conjugate",
    "quat_from_axis_angle",
    "quat_normalize",
    "quat_rotate",
    "quat_slerp",
]
