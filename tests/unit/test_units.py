import numpy as np
import pytest

from science.units import (
    WAY_MISSING,
    WAY_MISSING_THRESHOLD,
    is_missing,
    parse_model_unit,
)


@pytest.mark.parametrize("text, expected", [
    (None, (None, 1.0, 0.0)),
    ("C", ("C", 1.0, 0.0)),
    ("mm/day", ("mm/day", 1.0, 0.0)),
    ("mb-1000", ("mb", 1.0, 1000.0)),
    ("m-1500", ("m", 1.0, 1500.0)),
    ("0.1 C", ("C", 0.1, 0.0)),
    (".01 m/s", ("m/s", 0.01, 0.0)),
    ("1", ("1", 1.0, 0.0)),
    # 下面这些写法解析器不认识：原样保留，比例 1、偏移 0，不偷偷换算
    ("degF days", ("degF days", 1.0, 0.0)),
    ("10^-4 g/g", ("10^-4 g/g", 1.0, 0.0)),
    ("10^10 kg/s", ("10^10 kg/s", 1.0, 0.0)),
    ("mb*m/s", ("mb*m/s", 1.0, 0.0)),
    ("mm H2O", ("mm H2O", 1.0, 0.0)),
])
def test_units(text, expected):
    unit = parse_model_unit(text)
    assert (unit.base, unit.scale, unit.offset) == expected


def test_apply_adds_offset_and_scale():
    assert parse_model_unit("mb-1000").apply(np.array([-22.5, 0.0])).tolist() == [977.5, 1000.0]
    assert parse_model_unit("0.1 C").apply(5) == pytest.approx(0.5)


def test_undeclared_missing_value_is_detected():
    values = np.array([WAY_MISSING, WAY_MISSING_THRESHOLD, -1e28, 0.0, -3.5])
    assert is_missing(values).tolist() == [True, True, False, False, False]
