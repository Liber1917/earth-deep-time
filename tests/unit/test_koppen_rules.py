"""柯本分类判定规则的测试。样例全部取自 Peel et al. (2007) 原文，不从本仓库的代码里推。

原文第 1637 页表 2 是澳大利亚昆士兰 Herberton 邮局（南纬 17.38 度）的逐月气候，正文拿它举例：
年降水 1146 毫米，超过干旱阈值 678 毫米（10×(2×19.9+28)），不是 B 类；最冷月 15.5 度，是 C 类；
夏半年最干月 25.3 毫米，不到 40、也不到冬半年最湿月 86.0 毫米的三分之一，满足 Cs；
冬半年最干月 16.5 毫米，不到夏半年最湿月 238.4 毫米的十分之一，也满足 Cw。
原文说两个都满足时比夏半年和冬半年的降水，夏半年更多记 Cw，所以这里是 Cwa，"记成 Cs 不对"。
"""

from __future__ import annotations

import inspect

import numpy as np
import pytest

from science.climate_downscaling import koppen

# 表 2：1 月到 12 月
HERBERTON_P = [238.4, 229.7, 214.4, 86.0, 46.9, 33.3, 22.0, 18.2, 16.5, 25.3, 77.3, 137.9]
HERBERTON_T = [23.2, 22.8, 21.9, 20.0, 17.9, 16.0, 15.5, 16.5, 18.6, 21.0, 22.4, 23.3]
SOUTH, NORTH = np.array([-17.38]), np.array([17.38])
# 雨季挪到 4 到 9 月（降水往后挪六个月），气温不动
WET_IN_WINTER = HERBERTON_P[6:] + HERBERTON_P[:6]
WARM_IN_SUMMER = HERBERTON_T[6:] + HERBERTON_T[:6]


def station(tas, pr, lat, aridity="summer_high", half_year="warmer"):
    """一个站的逐月值 → 类别名。"""
    _codes, names = koppen.classify(np.asarray(tas, dtype=float)[:, None, None], np.asarray(pr, dtype=float)[:, None, None],
                                    lat, aridity, half_year)
    return names[0, 0]


def test_paper_example_is_cwa_for_both_ways_of_cutting_the_year():
    """原文的例子。南半球按半球划、按较暖半年划（这里的夏天都是 10 到次年 3 月），结果都该是 Cwa。"""
    assert round(sum(HERBERTON_P), 1) == 1145.9 and round(np.mean(HERBERTON_T), 1) == 19.9, "表 2 的年合计和年均温"
    assert 10 * (2 * 19.9 + 28) == 678, "原文给的干旱阈值"
    assert station(HERBERTON_T, HERBERTON_P, SOUTH, half_year="warmer") == "Cwa"
    assert station(HERBERTON_T, HERBERTON_P, SOUTH, half_year="hemisphere") == "Cwa"


def test_only_one_dry_season_is_taken_as_is():
    """只满足一个条件时不走补充规则。"""
    assert station(HERBERTON_T, WET_IN_WINTER, SOUTH) == "Csa"  # 冬半年最干月 25.3，不比夏半年最湿月的十分之一（8.6）小
    october_wetter = list(HERBERTON_P)
    october_wetter[9] = 45.0  # 夏半年最干月到 40 以上，不再满足 Cs，只剩 Cw
    assert station(HERBERTON_T, october_wetter, SOUTH) == "Cwa"


def test_both_dry_seasons_the_rainier_half_wins():
    """两个条件都满足时比两个半年的降水。WET_IN_WINTER 把 10 月抬到 260 毫米：夏、冬两个最干月的条件都满足。
    南半球这个站冬半年（4 到 9 月，923 毫米）比夏半年（397 毫米）雨水多，记 Cs。
    把气温也挪六个月、放到北纬同样的位置：雨多的半年成了夏半年，记 Cw。"""
    both = list(WET_IN_WINTER)
    both[9] = 260.0
    assert station(HERBERTON_T, both, SOUTH) == "Csa"
    assert station(WARM_IN_SUMMER, both, NORTH) == "Cwa"
    assert station(WARM_IN_SUMMER, both, NORTH, half_year="hemisphere") == "Cwa"


def test_two_ways_of_cutting_the_year_differ_when_the_warmer_half_is_not_the_hemispheric_one():
    """北纬的站、气温却是南半球的年循环（10 到次年 3 月较暖）：按半球夏天是 4 到 9 月，记 Cw；
    按较暖半年夏天是 10 到次年 3 月，那半年雨水少，记 Cs。只有在赤道附近两种划法才会不一样。"""
    both = list(WET_IN_WINTER)
    both[9] = 260.0
    assert station(HERBERTON_T, both, NORTH, half_year="hemisphere") == "Cwa"
    assert station(HERBERTON_T, both, NORTH, half_year="warmer") == "Csa"


def test_arid_threshold_matches_the_paper():
    """干旱阈值：年降水按原文的形状缩放到 670 毫米（低于 678）是热草原，690 毫米（高于 678）不是 B 类。
    同样的降水用 winter_high 的写法，阈值是 398 毫米，就不是 B 类：两种写法的差别就在这里。"""
    low = [p * 670.0 / 1145.9 for p in HERBERTON_P]
    high = [p * 690.0 / 1145.9 for p in HERBERTON_P]
    assert station(HERBERTON_T, low, SOUTH) == "BSh"
    assert station(HERBERTON_T, high, SOUTH) == "Cwa"
    assert station(HERBERTON_T, low, SOUTH, aridity="winter_high") == "Cwa"


def test_half_year_modes():
    """按半球：北纬 4 到 9 月、南半球顺延。按较暖半年：逐格看哪半年暖，赤道附近可以和半球划法相反。"""
    months = np.arange(12)
    north = 15.0 + 12.0 * np.cos(2.0 * np.pi * (months - 6.5) / 12.0)  # 7 月最暖
    south = 15.0 + 12.0 * np.cos(2.0 * np.pi * (months - 0.5) / 12.0)  # 1 月最暖
    tas = np.stack([north, south, np.where(np.isin(months, [3, 4, 5, 6, 7, 8]), 25.0, 27.0)], axis=1)[:, :, None]
    lat = np.array([45.0, -45.0, 0.0])
    by_hemisphere = koppen.summer_half_year(tas, lat, "hemisphere")
    by_warmth = koppen.summer_half_year(tas, lat, "warmer")
    expected_north = np.array([False] * 3 + [True] * 6 + [False] * 3)
    assert (by_hemisphere[:, 0, 0] == expected_north).all()
    assert (by_hemisphere[:, 1, 0] == ~expected_north).all()
    assert (by_hemisphere[:, 2, 0] == expected_north).all(), "赤道上按半球算是北半球"
    assert (by_warmth[:, 0, 0] == expected_north).all(), "北半球 4 到 9 月较暖"
    assert (by_warmth[:, 1, 0] == ~expected_north).all(), "南半球 10 到次年 3 月较暖"
    assert (by_warmth[:, 2, 0] == ~expected_north).all(), "这一格 10 到次年 3 月较暖（27 度对 25 度），夏天就是它"
    with pytest.raises(ValueError):
        koppen.summer_half_year(tas, lat, "quarter")


def test_defaults_follow_the_paper():
    """默认值是 Peel et al. (2007) 原文的写法（ADR-014）：夏半年多雨时干旱阈值加 28、较暖的半年算夏天。"""
    parameters = inspect.signature(koppen.classify).parameters
    assert parameters["aridity"].default == "summer_high"
    assert parameters["half_year"].default == "warmer"
