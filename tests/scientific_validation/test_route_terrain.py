"""自编路线地形的回归测试。

2026-12-05、12-06 这条管线出过几个错，都是"渲染正常、内容不对"，靠人看图或别人独立验证才发现：
- 大陆搬走后原地没清成海洋，中间帧里今天的大陆原封不动（陆占比从 29% 涨到 41%）；
- 关键帧存了拟合旋转的反方向，终点大陆在镜像位置；
- 填缝的写法会无中生有地造出陆地（陆占比涨到 32%）；
- 拟合时把论文掩膜南北翻转了，Amasia 的大陆整个被聚到了南半球；
- 分块把欧洲和亚洲各算一块，终点各转各的，中间裂开一个几百公里宽的海湾（2026-12-06，
  用户在主图上看出"亚欧大陆被切了一刀"）。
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
    cell_vectors,
    frame_elevation,
    land_fraction,
    load_fits,
    rotate_many,
)
from science.trajectory import route_fit
from science.trajectory.route_blocks import rigid_blocks
from science.trajectory.rotations import quat_conjugate

REPO = Path(__file__).resolve().parents[2]
SAMPLE_TIMES = [1, 50, 125, 200]
LAT1 = 89.5 - np.arange(180)  # 行 0 最北
BANDS = [(50, 70), (30, 50), (-50, -30), (-70, -50)]  # 纬度带（度），北纬为正


def _needs_etopo() -> None:
    if not (REPO / "datasets/raw/etopo_2022_60s_surface").exists():
        pytest.skip("ETOPO 原始数据还没下载")


def _needs_data() -> None:
    _needs_etopo()
    if not route_fit.WAY_ZIP.exists():
        pytest.skip("Way et al. 2021 的存档还没下载")
    for fit_file, _end in FIT_FILES.values():
        if not fit_file.exists():
            pytest.skip(f"拟合结果不在：{fit_file}")


def _weights() -> np.ndarray:
    return np.cos(np.deg2rad(LAT1))[:, None] * np.ones((1, 360))


def _where_at(cell: tuple[int, int], route, time_ma: float) -> np.ndarray:
    """现代的某一格在 time_ma 时的位置（单位向量）。路线存的是把那一时刻转回现今的旋转，这里反过来转。"""
    vec = cell_vectors(np.array([cell[0]]), np.array([cell[1]]))
    return rotate_many(vec, quat_conjugate(route.quat_at(-float(time_ma))))[0]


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
            f"{scenario} 终点和论文轮廓的重合度只有 {result['iou']:.3f}（2026-12-06 实测 0.73 和 0.79）"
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


def test_eurasia_is_one_rigid_block():
    """欧洲和亚洲并成一块，每格陆地只属于一块。"""
    _needs_etopo()
    modern = modern_grid_1deg() > 0
    blocks = rigid_blocks(modern)
    assert len(blocks) == 8 and "欧亚" in blocks and not ({"欧洲", "亚洲"} & set(blocks))
    layers = np.zeros(modern.shape, dtype=np.int16)
    for mask in blocks.values():
        layers += mask
    assert layers.max() == 1


def test_land_across_the_old_europe_asia_boundary_stays_joined(world):
    """今天隔着东经 42 度线紧挨着的两格陆地，终点还紧挨着。那条线是原来欧洲块和亚洲块的分界：
    两块各转各的，终点中间就裂开一个海湾。"""
    modern, frames = world
    end_ma = max(frames["aurica"])
    fit_file, _end = FIT_FILES["aurica"]
    routes = build_routes("aurica", load_fits(fit_file)["aurica"], end_ma)
    owner_code, owner_table = block_owner_table(modern)
    checked = 0
    for row in np.flatnonzero((LAT1 >= 40) & (LAT1 < 66)):  # 东经 41.5 度是第 221 列，42.5 度是第 222 列
        west, east = (row, 221), (row, 222)
        if not (modern[west] > 0 and modern[east] > 0):
            continue
        assert owner_table[west] == owner_table[east] == owner_code["欧亚"], "分界线两边的格子属于同一块"
        now = cell_vectors(np.array([row, row]), np.array([221, 222]))
        then = np.array([_where_at(west, routes["欧亚"], end_ma), _where_at(east, routes["欧亚"], end_ma)])
        assert float(then[0] @ then[1]) == pytest.approx(float(now[0] @ now[1]), abs=1e-9)
        checked += 1
    assert checked >= 15, "取样点太少，这个测试没考到东西"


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
