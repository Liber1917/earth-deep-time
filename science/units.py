"""ModelE 的输出里单位写法不统一，这里统一解析成"基数、比例、偏移"。

Way et al. 的存档是 ModelE 的输出。里面有的变量单位是 "mb-1000"（存的是气压减 1000），
有的是 "0.1 C"（存的是十分之一摄氏度），而且填充值 -1e30 没有写进文件属性。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

WAY_MISSING = -1e30  # 存档里实际使用的填充值，文件属性里没有声明
WAY_MISSING_THRESHOLD = -1e29  # 不大于这个数的值一律当作缺失

# 形如 "0.1 C"、".01 m/s"：开头是比例，后面是单位
_SCALED = re.compile(r"^\s*(\d*\.?\d+)\s*([a-zA-Z][^\s]*)\s*$")
# 形如 "mb-1000"、"m-1500"：前面是单位，结尾是减去的数
_OFFSET = re.compile(r"^\s*(.+?)\s*-\s*(\d+(?:\.\d+)?)\s*$")


@dataclass(frozen=True)
class Unit:
    base: str | None  # 单位的文字写法，去掉了比例和偏移
    scale: float  # 物理值 = 存储值 * scale + offset
    offset: float

    @property
    def is_identity(self) -> bool:
        return self.scale == 1.0 and self.offset == 0.0

    def apply(self, values):
        return np.asarray(values, dtype=float) * self.scale + self.offset


def parse_model_unit(unit: str | None) -> Unit:
    """解析一个单位字符串。认不出的写法原样返回，比例 1、偏移 0。"""
    if unit is None:
        return Unit(None, 1.0, 0.0)
    text = str(unit).strip()
    scaled = _SCALED.match(text)
    if scaled:
        return Unit(scaled.group(2), float(scaled.group(1)), 0.0)
    offset = _OFFSET.match(text)
    if offset:
        return Unit(offset.group(1), 1.0, float(offset.group(2)))
    return Unit(text, 1.0, 0.0)


def is_missing(values):
    """哪些格子是缺失值。"""
    return np.asarray(values, dtype=float) <= WAY_MISSING_THRESHOLD
