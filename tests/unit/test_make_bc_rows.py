"""边界条件转换的回归测试（2026-12-05 查出的两个错）。

一、纬度行对应。convert_fields 以前把每个源行放到偏北一格的 T21 行里（1° 网格 180 行
错了 173 行），最南那一行永远是海：所有本地模拟用的大陆整体偏北约 600 公里，南极极点
那里是一片海，气候叠到网页地形上就错开一格。

二、陆地高程。以前陆地格的高程除的是整格的面积（陆地加海洋），陆地占 60% 的格，
山地只写了真实高度的 60%（现代地球的安第斯山 2900 米写成 1600 米）。

对它以前只查陆占比、二值、单位和文件格式，这两样错了都不变，所以一直没发现。
这里用必须成立的性质钉住。高斯纬度和对照算法都在测试里自己写，不用被测模块的常数和函数。
现代地球的核对需要 ETOPO 原始数据，缺数据就跳过。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from science.climate_reconciliation.make_bc import convert_fields

_x, _w = np.polynomial.legendre.leggauss(32)
LAT = np.degrees(np.arcsin(_x[::-1]))  # T21 的 32 个高斯纬度，从北到南
EDGES = np.concatenate([[90.0], (LAT[:-1] + LAT[1:]) / 2.0, [-90.0]])  # 每行的上下界
SRC_LAT = 90.0 - (np.arange(180) + 0.5)
SRC_LON = -180.0 + (np.arange(360) + 0.5)
DLON = 360.0 / 64.0
G = 9.80665  # .sra 里的地形是位势（米 × g）
REPO = Path(__file__).resolve().parents[2]


def row_of(lat: float) -> int:
    """含这个纬度的 T21 行：上界 >= 纬度 > 下界。"""
    return int(np.flatnonzero((lat <= EDGES[:-1]) & (lat > EDGES[1:]))[0])


def col_of(lon: float) -> int:
    return int(np.floor((lon + 180.0) / DLON)) % 64


def convert(land: np.ndarray, elevation: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    return convert_fields(land.astype(float), land * 100.0 if elevation is None else elevation,
                          SRC_LAT, SRC_LON, LAT)


def by_centres(land: np.ndarray) -> np.ndarray:
    """对照算法：每个源行整个算进含它格心的那一行，源列算进含它格心的那一列，权重 cos(纬度)。"""
    row = np.array([row_of(lat) for lat in SRC_LAT])
    col = np.array([col_of(lon) for lon in SRC_LON])
    weight = np.cos(np.deg2rad(SRC_LAT))[:, None] * np.ones((1, 360))
    part = np.zeros((32, 64))
    total = np.zeros((32, 64))
    np.add.at(part, (row[:, None], col[None, :]), weight * land)
    np.add.at(total, (row[:, None], col[None, :]), weight)
    return np.where(total > 0, part / total, 0.0) > 0.5


def by_exact_overlap(land: np.ndarray) -> np.ndarray:
    """另一种对照：1° 格和 T21 格按面积精确交叠（行边界取高斯行中心的中点）。"""
    top = np.sin(np.deg2rad(SRC_LAT + 0.5))
    bottom = np.sin(np.deg2rad(SRC_LAT - 0.5))
    rows = np.maximum(0.0, np.minimum(top[:, None], np.sin(np.deg2rad(EDGES[:-1]))[None, :])
                      - np.maximum(bottom[:, None], np.sin(np.deg2rad(EDGES[1:]))[None, :]))
    start = np.arange(360) * 1.0
    first = np.floor(start / DLON).astype(int)
    cols = np.zeros((360, 64))
    cols[np.arange(360), first] = np.minimum(start + 1.0, (first + 1) * DLON) - start
    rest = start + 1.0 - (first + 1) * DLON
    split = rest > 1e-9
    cols[np.arange(360)[split], (first + 1)[split] % 64] = rest[split]
    part = rows.T @ (land @ cols)
    total = (rows.sum(axis=0))[:, None] * (np.ones((1, 360)) @ cols)
    return part / total > 0.5


@pytest.mark.parametrize("k", [0, 1, 2, 5, 15, 16, 25, 30, 31])
def test_band_of_land_lands_in_its_own_row(k):
    """只在高斯第 k 行的纬度范围内放陆地：这一行必须全是陆地，别的行一点都不能有。"""
    land = (np.array([row_of(lat) == k for lat in SRC_LAT])[:, None] * np.ones((1, 360)))
    frac = convert(land)[0]
    assert frac[k].min() > 0.5, f"纬度 {EDGES[k + 1]:.1f} 到 {EDGES[k]:.1f} 度的陆地没有落到第 {k} 行"
    assert np.delete(frac, k, axis=0).max() < 0.5, "陆地串到了别的行"


def test_polar_caps_are_land_down_to_both_poles():
    """两极都是大陆的对称地理，掩膜必须上下对称，极点上的两行都是陆地。
    以前最北一行混进了旁边一行的海，最南一行永远是海。"""
    land = (np.abs(SRC_LAT) > 78.0)[:, None] * np.ones((1, 360))
    frac = convert(land)[0]
    assert frac[0].min() > 0.5 and frac[31].min() > 0.5
    np.testing.assert_array_equal(frac, frac[::-1])
    assert frac[2].max() < 0.5 and frac[29].max() < 0.5


def test_whole_sphere():
    ones = np.ones((180, 360))
    assert convert(ones)[0].min() > 0.5
    assert convert(np.zeros((180, 360)))[0].max() < 0.5


def test_matches_independent_implementations_on_random_geography():
    """大块随机的地理，和两种独立写法逐格一致（按格心的那种应该完全相同）。"""
    rng = np.random.default_rng(7)
    coarse = rng.random((12, 36)) > 0.5
    land = np.kron(coarse, np.ones((15, 10)))
    frac = convert(land)[0]
    np.testing.assert_array_equal(frac > 0.5, by_centres(land))
    exact = by_exact_overlap(land)
    assert (frac > 0.5).sum() > 100, "这块随机地理的陆地太少，考不出问题"
    assert ((frac > 0.5) == exact).mean() >= 0.97


def test_land_elevation_is_not_scaled_by_the_sea_in_the_same_cell():
    """隔一列放一列陆地（每个 T21 格里陆地只占一半多），陆地高程处处 2000 米：
    陆地格写进模式的高度应该就是 2000 米，海格是 0。以前只写了一半多。"""
    land = (np.arange(360) % 2 == 0)[None, :] * np.ones((180, 1))
    frac, topo = convert_fields(land.astype(float), land * 2000.0, SRC_LAT, SRC_LON, LAT)
    assert frac.sum() > 500, "陆地格太少，考不出问题"
    np.testing.assert_allclose(topo[frac > 0.5], 2000.0 * G)
    assert topo[frac < 0.5].max() == 0.0


@pytest.fixture(scope="module")
def modern() -> np.ndarray:
    """现代 1° 高程；没有 ETOPO 原始数据就跳过。"""
    if not (REPO / "datasets/raw/etopo_2022_60s_surface").exists():
        pytest.skip("ETOPO 原始数据还没下载")
    from science.pipelines.build_paleomap_frames import modern_grid_1deg

    return modern_grid_1deg()


def test_modern_earth(modern):
    """现代地球：和两种独立写法对得上，南极极点那一行整行是陆地，北极极点那一行是海。"""
    land = (modern > 0).astype(float)
    frac = convert(land)[0]
    np.testing.assert_array_equal(frac > 0.5, by_centres(land))
    exact = by_exact_overlap(land)
    assert ((frac > 0.5) == exact).mean() >= 0.97, "和按面积精确交叠的算法差得太多"
    assert frac[31].min() > 0.5, "南极极点那一行（南纬 83 度以南）整行都是陆地"
    assert frac[0].max() < 0.5, "北极极点那一行（北纬 83 度以北）是北冰洋"


def test_modern_earth_elevation_is_the_land_mean(modern):
    """现代地球：每个陆地格写进模式的高度，就是落在这格里的陆地格的平均高程。
    安第斯山中段那一格（南纬 30 度、西经 70 度附近）陆地只占六成，平均高程约 2470 米；
    以前按整格面积除，只写了 1480 米。"""
    land = modern > 0
    frac, topo = convert_fields(land.astype(float), np.maximum(modern, 0.0), SRC_LAT, SRC_LON, LAT)
    row = np.array([row_of(lat) for lat in SRC_LAT])
    col = np.array([col_of(lon) for lon in SRC_LON])
    weight = np.cos(np.deg2rad(SRC_LAT))[:, None] * np.ones((1, 360))
    part = np.zeros((32, 64))
    total = np.zeros((32, 64))
    area = np.zeros((32, 64))
    np.add.at(part, (row[:, None], col[None, :]), weight * np.where(land, modern, 0.0))
    np.add.at(total, (row[:, None], col[None, :]), weight * land)
    np.add.at(area, (row[:, None], col[None, :]), weight)
    cells = frac > 0.5
    np.testing.assert_allclose(topo[cells] / G, (part / total)[cells], rtol=1e-6)

    andes = (row_of(-30.5), col_of(-70.0))
    assert cells[andes], "安第斯山中段这一格应该是陆地"
    assert 0.5 < total[andes] / area[andes] < 0.7, "这一格里海洋应该占到三四成，不然考不出稀释的问题"
    assert topo[andes] / G > 2300.0, f"安第斯山中段这一格只写了 {topo[andes] / G:.0f} 米"
