"""被大陆围住、气候模式又看不见的水面（trapped_water）：挑得对不对，填了以后气候模式读进去的地形变没变。

2026-12-12 调研（ADR-017）：模式看得见的内海在给周围陆地供水汽，不能填；模式看不见的可以只为好看填掉。
这里用一张人造的地图考四条规则和"填了等于没填"：
- 两块陆地拼到一起才围住、模式看不见的水面才填；
- 一块陆地自己的湖、占到了模式海洋格的海、碰到不动的块（南极洲）的、今天就是这个样子的两块陆地之间的海，都不填；
- 填前填后，每个模式格里陆地的面积平均高程完全一样。
2026-12-13（ADR-018）：按气候收支定的名单让一块陆地自己的湖也填（养不住的），或者留下来（养得住的）。
名单只动模式看不见、不碰南极洲的水面；名单里的不受第 3、4 条约束。
"""

from __future__ import annotations

import numpy as np
import pytest

from science.trajectory import trapped_water as tw

STEP = 1.0
# 人造的世界：一大块陆地从第 60 行到第 110 行。西边一半是第 1 块（高 100 米），东边一半是第 2 块（1000 米），
# 再往东贴着一条第 3 块（当作不动的南极洲）。中间挖四个水坑：
#   甲：第 1、2 块之间，模式看不见（要填）
#   乙：第 1、2 块之间，模式看不见，当作"今天的波斯湾"（今天是这个样子，不填）
#   丙：第 2 块自己的大湖，占到了模式的海洋格（不填）
#   丁：第 2、3 块之间，模式看不见（碰到不动的块，不填）
#   戊：第 2 块自己的小湖，模式看不见（四条规则不填；名单里让它填才填）
POCKETS = {
    "甲": (slice(95, 100), slice(178, 182)),
    "乙": (slice(80, 85), slice(179, 181)),
    "丙": (slice(100, 107), slice(200, 220)),
    "丁": (slice(80, 85), slice(259, 261)),
    "戊": (slice(64, 67), slice(221, 224)),
}


def _centre(pocket: tuple[slice, slice]) -> list[float]:
    """水坑中心那一格中心的纬度、经度（名单里记的就是这个）。"""
    rows, cols = POCKETS[pocket]
    return [90.0 - (rows.start + rows.stop) / 2.0, (cols.start + cols.stop) / 2.0 - 180.0]


def _world() -> tuple[np.ndarray, np.ndarray]:
    elev = np.full((180, 360), -3000.0)
    origin = np.zeros((180, 360), dtype=np.int16)
    for rows, cols, height, block in ((slice(60, 111), slice(100, 180), 100.0, 1), (slice(60, 111), slice(180, 260), 1000.0, 2),
                                      (slice(60, 111), slice(260, 267), 300.0, 3)):
        elev[rows, cols] = height
        origin[rows, cols] = block
    for rows, cols in POCKETS.values():
        elev[rows, cols] = -2000.0
        origin[rows, cols] = 0
    return elev, origin


def _back(dest: tuple[float, float], keep: tuple[slice, slice] | None = None):
    """一个"转回现今"的函数：把水坑 keep 以外的点都转到 dest（纬度、经度，单位度）；keep 里的点原地不动。"""
    def rotate(la: np.ndarray, lo: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        here = np.zeros(la.shape, dtype=bool)
        if keep is not None:
            rows, cols = keep
            here = (la <= 90.0 - rows.start - 0.5) & (la > 90.0 - rows.stop - 0.5) & (lo >= cols.start - 180.0) & (lo < cols.stop - 180.0)
        return np.where(here, la, dest[0]), np.where(here, lo, dest[1])
    return rotate


OPEN = (40.0, -150.0)  # 人造世界里的开阔洋面


def _selected(elev, origin, rotators, **kwargs) -> set[str]:
    mask = tw.trapped_water(elev, origin, rotators, elev, origin, STEP, **kwargs)
    return {name for name, (rows, cols) in POCKETS.items() if mask[rows, cols].all()}


def test_enclosed_water_is_what_a_narrow_strait_cuts_off():
    land = np.zeros((180, 360), dtype=bool)
    land[20:120, 100:260] = True  # 一块方方正正的大陆，纬度 20 度到 70 度
    land[20:70, 140:160] = False  # 北边缺了一个角：一个湾，20 度宽的口子朝北敞开
    land[80:96, 200:220] = False  # 大陆里的一个大湖，中间离岸五六百公里
    water = tw.enclosed_water(land, STEP)
    assert water[80:96, 200:220].all(), "湖四面都是陆地，整片都是被围住的，中间很宽也是"
    assert not water[20:70, 140:160].any(), "口子很宽的湾连着外海，不算被围住"
    assert not water[0:19, :].any(), "外海不是被围住的"
    land[19, 140:158] = True  # 在湾的口子上架一道坝，只留 2 度宽（一百多公里）的口子
    water = tw.enclosed_water(land, STEP)
    assert water[30:70, 140:160].all() and not water[0:15, :].any(), "海峡很窄，湾就被围住了；外海还是外海"
    land[19, 146:158] = False  # 把口子放宽到 14 度（五百多公里）
    water = tw.enclosed_water(land, STEP)
    assert not water[20:70, 140:160].any(), "海峡够宽，湾就不算被围住了"


def test_model_cells_are_land_where_land_covers_more_than_half():
    elev, _origin = _world()
    _cell, is_land = tw.model_cells(elev, STEP)
    lat = 90.0 - (np.arange(180) + 0.5)
    lon = -180.0 + (np.arange(360) + 0.5)

    def cell_of(r: int, c: int) -> int:
        edges = tw.gaussian_edges(tw.T21_LAT_DEFAULT)
        row = int(np.flatnonzero((lat[r] <= edges[:-1]) & (lat[r] > edges[1:]))[0])
        return row * 64 + int(np.floor((lon[c] + 180.0) / 5.625))

    assert is_land[cell_of(97, 179)] and is_land[cell_of(97, 180)], "水坑甲所在的两个模式格里，陆地都过半"
    assert not is_land[cell_of(103, 210)], "水坑丙把它所在的模式格占去了大半，那一格在模式里是海"


def test_only_water_trapped_by_two_blocks_that_the_model_cannot_see_is_filled():
    elev, origin = _world()
    nowhere = {1: _back(OPEN), 2: _back(OPEN), 3: _back(OPEN)}  # 转回现今都是开阔洋面：今天没有这些海
    assert _selected(elev, origin, nowhere, locked_codes=(3,)) == {"甲", "乙"}, "两块拼到一起围住、模式又看不见的甲和乙都填"
    assert _selected(elev, origin, nowhere, locked_codes=()) == {"甲", "乙", "丁"}, "不锁第 3 块的话，第 2、3 块之间的丁也算"


def test_seas_that_look_the_same_today_are_left_alone():
    elev, origin = _world()
    identity = {code: (lambda la, lo: (la, lo)) for code in (1, 2, 3)}
    assert _selected(elev, origin, identity) == set(), "0 Ma：转回现今就是原地，每一片今天都是这个样子，一片都不填"
    # 乙转回现今还在原地，今天围着它的也是这两块（像波斯湾）：不填。甲转回现今是开阔洋面：填
    persian_gulf = {code: _back(OPEN, keep=POCKETS["乙"]) for code in (1, 2, 3)}
    assert _selected(elev, origin, persian_gulf, locked_codes=(3,)) == {"甲"}
    # 按第 1 块转回现今落在丙上：丙今天只有第 2 块围着，和围住甲的那两块不一样，甲还是要填
    other_shore = {1: _back((-13.5, 30.5), keep=POCKETS["乙"]), 2: _back(OPEN, keep=POCKETS["乙"]), 3: _back(OPEN)}
    assert _selected(elev, origin, other_shore, locked_codes=(3,)) == {"甲"}


def test_filling_changes_nothing_the_climate_model_reads():
    elev, origin = _world()
    mask = tw.trapped_water(elev, origin, {c: _back(OPEN) for c in (1, 2, 3)}, elev, origin, STEP, locked_codes=(3,))
    filled = tw.fill_water(elev, mask, STEP)
    np.testing.assert_array_equal(filled[~mask], elev[~mask]), "没填的格子一个数都不变"
    assert (filled[mask] >= 1.0).all(), "填出来的是陆地"
    before = tw.land_mean_by_cell(elev, STEP)
    after = tw.land_mean_by_cell(filled, STEP)
    assert (before > 0).sum() == (after > 0).sum(), "模式里是陆地的格还是那些"
    np.testing.assert_allclose(after, before, rtol=0.0, atol=1e-9), "每个模式格里陆地的面积平均高程完全一样"
    _cell, is_land = tw.model_cells(filled, STEP)
    _c2, was_land = tw.model_cells(elev, STEP)
    np.testing.assert_array_equal(is_land, was_land), "模式里的海陆分布不变"
    # 甲的西半边在第 1 块的模式格里（那一格陆地平均 100 米），东半边在第 2 块的格里（1000 米）
    rows, cols = POCKETS["甲"]
    assert float(np.median(filled[rows, 178:180])) == pytest.approx(100.0, abs=1.0)
    assert float(np.median(filled[rows, 180:182])) == pytest.approx(1000.0, abs=10.0)


def test_filling_a_frame_with_nothing_to_fill_returns_it_unchanged():
    elev, origin = _world()
    identity = {code: (lambda la, lo: (la, lo)) for code in (1, 2, 3)}
    out = tw.fill_trapped_water(elev, origin, identity, elev, origin, STEP)
    assert out is elev


NOWHERE = {1: _back(OPEN), 2: _back(OPEN), 3: _back(OPEN)}  # 转回现今都是开阔洋面：今天没有这些海


def test_the_list_fills_a_one_block_lake_and_keeps_a_listed_one():
    """名单（ADR-018）：只有一块陆地围着的湖，四条规则不填，名单让填才填；名单让留的，四条都满足也不填。
    名单里的水面哪怕今天就是这个样子（跟着大陆搬走的海）也填，因为名单是按气候收支定的。
    名单让填模式看得见的海也可以（ADR-019：这是故意的，填了那个时刻的气候要重算）；
    碰到不动的块的，名单也填不了。"""
    elev, origin = _world()
    cell, is_land = tw.model_cells(elev, STEP)
    rows, cols = POCKETS["戊"]
    assert is_land[cell[rows, cols]].all(), "人造地图改了：戊不再整片在模式的陆地格里"
    by_rules = tw.trapped_water(elev, origin, NOWHERE, elev, origin, STEP, locked_codes=(3,))
    assert not by_rules[rows, cols].any()
    listed = tw.trapped_water(elev, origin, NOWHERE, elev, origin, STEP, locked_codes=(3,), extra={"fill": [_centre("戊")]})
    extra_cells = listed & ~by_rules
    assert extra_cells[rows, cols].all() and int(extra_cells.sum()) == 9, "名单只多填了戊"
    assert listed[by_rules].all(), "原来按规则要填的还在"
    kept = tw.trapped_water(elev, origin, NOWHERE, elev, origin, STEP, locked_codes=(3,), extra={"keep": [_centre("甲")]})
    assert not kept[POCKETS["甲"]].any() and kept[POCKETS["乙"]].all(), "名单让留作水的甲不填了，乙照填"
    seen_rows, seen_cols = POCKETS["丙"]
    _cell_c, was_land_c = tw.model_cells(elev, STEP)
    assert not was_land_c[cell[seen_rows, seen_cols]].all(), "人造地图改了：丙不再占模式的海洋格"
    seen = tw.trapped_water(elev, origin, NOWHERE, elev, origin, STEP, locked_codes=(3,), extra={"fill": [_centre("丙"), _centre("戊")]})
    assert seen[seen_rows, seen_cols].all() and seen[rows, cols].all() and seen[by_rules].all(), "名单让填模式看得见的丙和看不见的戊都填了"
    filled = tw.fill_trapped_water(elev, origin, NOWHERE, elev, origin, STEP, locked_codes=(3,), extra={"fill": [_centre("丙"), _centre("戊")]})
    _c2, now_land = tw.model_cells(filled, STEP)
    assert now_land[cell[seen_rows, seen_cols]].all(), "填了丙以后，模式里那些格变成了陆地（这正是 ADR-019 要的，气候得重算）"
    locked_touching = tw.trapped_water(elev, origin, NOWHERE, elev, origin, STEP, locked_codes=(3,), extra={"fill": [_centre("丁")]})
    assert not locked_touching[POCKETS["丁"]].any(), "丁碰到不动的第 3 块，名单也填不了"
    identity = {code: (lambda la, lo: (la, lo)) for code in (1, 2, 3)}
    listed_today = tw.trapped_water(elev, origin, identity, elev, origin, STEP, locked_codes=(3,), extra={"fill": [_centre("戊")]})
    assert listed_today[rows, cols].all() and int(listed_today.sum()) == 9, "名单里的戊今天就是这个样子，也按名单填；别的照旧不填"
    gone = tw.trapped_water(elev, origin, NOWHERE, elev, origin, STEP, locked_codes=(3,), extra={"fill": [(-89.5, 0.5)]})
    assert (gone == by_rules).all(), "名单点落在南边的外海上，那里没有水面，等于没点名（其余照四条规则）"


def test_filling_from_the_list_changes_nothing_the_climate_model_reads():
    """名单只填模式看不见的水面时（ADR-018），模式读进去的海陆和高程都不变。"""
    elev, origin = _world()
    out = tw.fill_trapped_water(elev, origin, NOWHERE, elev, origin, STEP, locked_codes=(3,), extra={"fill": [_centre("戊")]})
    before, after = tw.land_mean_by_cell(elev, STEP), tw.land_mean_by_cell(out, STEP)
    np.testing.assert_allclose(after, before, rtol=0.0, atol=1e-9)
    _cell, was_land = tw.model_cells(elev, STEP)
    _c2, is_land = tw.model_cells(out, STEP)
    np.testing.assert_array_equal(is_land, was_land)
