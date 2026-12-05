"""自编路线地形的回归测试。

2026-12-05 这条管线出过四个错，都是"渲染正常、内容不对"，靠人看图或别人独立验证才发现：
- 大陆搬走后原地没清成海洋，中间帧里今天的大陆原封不动（陆占比从 29% 涨到 41%）；
- 关键帧存了拟合旋转的反方向，终点大陆在镜像位置；
- 填缝的写法会无中生有地造出陆地（陆占比涨到 32%）；
- 拟合时把论文掩膜南北翻转了，Amasia 的大陆整个被聚到了南半球。
这里用物理上必须成立的性质把它们钉住。轮廓重合度只在论文自己的 46×72 网格上比
（把我们的陆地占比聚合成论文的格子再比），不在放大后的 1° 图上比。
需要原始数据（ETOPO、Way et al. 2021 存档、拟合结果），缺数据就跳过。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from science.pipelines.build_paleomap_frames import modern_grid_1deg
from science.pipelines.build_route_frames import (
    FIT_FILES,
    block_owner_table,
    build_routes,
    frame_elevation,
    land_fraction,
    load_fits,
)
from science.trajectory import route_fit

REPO = Path(__file__).resolve().parents[2]
SAMPLE_TIMES = [1, 50, 125, 200]
LAT1 = 89.5 - np.arange(180)  # 行 0 最北
BANDS = [(50, 70), (30, 50), (-50, -30), (-70, -50)]  # 纬度带（度），北纬为正


def _needs_data() -> None:
    if not (REPO / "datasets/raw/etopo_2022_60s_surface").exists():
        pytest.skip("ETOPO 原始数据还没下载")
    if not route_fit.WAY_ZIP.exists():
        pytest.skip("Way et al. 2021 的存档还没下载")
    for fit_file, _end in FIT_FILES.values():
        if not fit_file.exists():
            pytest.skip(f"拟合结果不在：{fit_file}")


def _weights() -> np.ndarray:
    return np.cos(np.deg2rad(LAT1))[:, None] * np.ones((1, 360))


def _band_fraction(mask: np.ndarray, low: int, high: int) -> float:
    """某个纬度带里陆地占的面积比例。"""
    rows = (LAT1 >= low) & (LAT1 < high)
    weights = _weights()
    return float((weights[rows] * mask[rows]).sum() / weights[rows].sum())


@pytest.fixture(scope="module")
def world():
    _needs_data()
    modern = modern_grid_1deg()
    owner_code, owner_table = block_owner_table(modern)
    frames = {}
    for scenario, (fit_file, end_ma) in FIT_FILES.items():
        routes = build_routes(scenario, load_fits(fit_file)[scenario], end_ma)
        frames[scenario] = {
            0: frame_elevation(routes, owner_code, owner_table, modern, 0.0),
            **{t: frame_elevation(routes, owner_code, owner_table, modern, -float(t)) for t in SAMPLE_TIMES},
            end_ma: frame_elevation(routes, owner_code, owner_table, modern, -float(end_ma)),
        }
    return modern, frames


def test_zero_ma_is_exactly_the_modern_map(world):
    modern, frames = world
    for scenario, by_time in frames.items():
        np.testing.assert_allclose(by_time[0], modern, err_msg=f"{scenario}：0 Ma 应该和现代地图逐格相同")


def test_rigid_transport_never_creates_land(world):
    """刚体搬运只会让陆地变少或不变（板块重叠会吃掉一些），变多就是管线出了错。"""
    modern, frames = world
    modern_fraction = land_fraction(modern)
    for scenario, by_time in frames.items():
        for time_ma, elev in by_time.items():
            fraction = land_fraction(elev)
            assert fraction <= modern_fraction + 0.03, f"{scenario} {time_ma} Ma 的陆占比 {fraction:.3f} 高于现代"
            # 也不能丢太多：实测各帧保留现代的 82% 到 100%
            assert fraction >= 0.78 * modern_fraction, f"{scenario} {time_ma} Ma 的陆占比 {fraction:.3f} 丢得太多"


def test_endpoint_lands_on_the_published_outline(world):
    """终点的陆地要和论文的超大陆轮廓对得上，在论文自己的网格上比。

    旋转方向存反了的话重合度只有 0.11；对着南北翻转的轮廓拟合的话 Amasia 只有 0.15。
    """
    _modern, frames = world
    for scenario, (member, _end_ma) in route_fit.PAPER.items():
        end_ma = max(frames[scenario])
        paper = route_fit.load_paper(member)
        result = route_fit.score((frames[scenario][end_ma] > 0).ravel(), paper, route_fit.paper_grid(paper))
        assert result["iou"] >= 0.70, (
            f"{scenario} 终点和论文轮廓的重合度只有 {result['iou']:.3f}（实测 0.74 和 0.83）"
        )


def test_land_is_in_the_same_latitude_bands_as_the_published_outline(world):
    """逐个纬度带比终点帧和论文轮廓的陆地占比。这一条对南北镜像最敏感：
    Amasia 的轮廓在北半球，翻转之后北纬 50 到 70 度几乎没有陆地，南纬 30 到 50 度却有大片陆地。"""
    _modern, frames = world
    for scenario, (member, _end_ma) in route_fit.PAPER.items():
        end_ma = max(frames[scenario])
        paper = route_fit.load_paper(member)
        index, _weights = route_fit.paper_grid(paper)
        outline = (paper["fraction"] > 0.5).ravel()[index].reshape(180, 360)
        land = frames[scenario][end_ma] > 0
        for low, high in BANDS:
            ours = _band_fraction(land, low, high)
            theirs = _band_fraction(outline, low, high)
            assert abs(ours - theirs) <= 0.15, (
                f"{scenario} 终点在纬度 {low} 到 {high} 度的陆地占比是 {ours:.2f}，论文轮廓是 {theirs:.2f}"
            )


def test_continents_actually_leave_their_present_positions(world):
    """终点时中国腹地和华东要变成海。这两处现代都是陆地。

    "原地没清成海洋"那个错会让终点看起来和今天一模一样。
    """
    modern, frames = world
    # 行 0 在最北：35°N 是第 54 行，105°E 是第 285 列；30°N、120°E 是第 59 行、第 300 列
    assert modern[54, 285] > 0 and modern[59, 300] > 0
    for scenario, by_time in frames.items():
        end_ma = max(by_time)
        assert by_time[end_ma][54, 285] < 0, f"{scenario} 终点时中国腹地（35°N，105°E）应该已经是海"
        assert by_time[end_ma][59, 300] < 0, f"{scenario} 终点时华东（30°N，120°E）应该已经是海"
