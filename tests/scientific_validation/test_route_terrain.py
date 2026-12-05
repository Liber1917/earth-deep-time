"""自编路线地形的回归测试。

2026-12-05 一天里这条管线出过三个错，都是"渲染正常、内容不对"，靠人看图才发现：
- 大陆搬走后原地没清成海洋，中间帧里今天的大陆原封不动（陆占比从 29% 涨到 41%）；
- 关键帧存了拟合旋转的反方向，终点大陆在镜像位置（和论文轮廓的重合度只有 0.11）；
- 填缝的写法会无中生有地造出陆地（陆占比涨到 32%）。
这里用物理上必须成立的性质把它们钉住。需要原始数据（ETOPO、Way et al. 2021 存档、
路线拟合结果），缺数据就跳过。
"""

from __future__ import annotations

import zipfile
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

REPO = Path(__file__).resolve().parents[2]
WAY_ZIP = REPO / "datasets/raw/way_2021_osf_4yxnk/The_climates_of_Earths_next_supercontinent.zip"
PAPER_MASK = {
    "aurica": "The_climates_of_Earths_next_supercontinent/INPUT_FILES/Z72X46N_aurica_250f.nc",
    "amasia": "The_climates_of_Earths_next_supercontinent/INPUT_FILES/Z72X46N_amasia_200f2.nc",
}
SAMPLE_TIMES = [1, 50, 125, 200]


def _needs_data() -> None:
    if not (REPO / "datasets/raw/etopo_2022_60s_surface").exists():
        pytest.skip("ETOPO 原始数据还没下载")
    for fit_file, _end in FIT_FILES.values():
        if not fit_file.exists():
            pytest.skip(f"路线拟合结果不在：{fit_file}")


def _area(mask: np.ndarray) -> float:
    lat = 89.5 - np.arange(mask.shape[0])
    weights = np.cos(np.deg2rad(lat))[:, None] * np.ones((1, mask.shape[1]))
    return float((weights * mask).sum())


def _paper_land(scenario: str, workdir: Path) -> np.ndarray:
    """论文终点掩膜（4°×5°）取最近邻放到 1° 网格上，行 0 最北。"""
    xarray = pytest.importorskip("xarray")
    member = PAPER_MASK[scenario]
    with zipfile.ZipFile(WAY_ZIP) as z:
        z.extract(member, workdir)
    with xarray.open_dataset(workdir / member) as ds:  # type: ignore[attr-defined]
        land = (ds["fgrnd"].values > 0.5)
        src_lat = ds["lat"].values.astype(float)
        src_lon = ds["lon"].values.astype(float)
    lat_1 = 89.5 - np.arange(180)
    lon_1 = np.arange(360) - 179.5
    row = np.abs(lat_1[:, None] - src_lat[None, :]).argmin(axis=1)
    dlon = (lon_1[:, None] - src_lon[None, :] + 180.0) % 360.0 - 180.0
    col = np.abs(dlon).argmin(axis=1)
    return land[row][::-1][:, col]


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
            # 也不能丢太多：实测终点保留现代的 83% 到 93%
            assert fraction >= 0.78 * modern_fraction, f"{scenario} {time_ma} Ma 的陆占比 {fraction:.3f} 丢得太多"


def test_endpoint_lands_on_the_published_outline(world, tmp_path_factory):
    """终点的陆地要和论文的超大陆轮廓对得上。旋转方向存反了的话重合度只有 0.11。"""
    _modern, frames = world
    for scenario, by_time in frames.items():
        end_ma = max(by_time)
        land = by_time[end_ma] > 0
        target = _paper_land(scenario, tmp_path_factory.mktemp("paper"))
        union = _area(land | target)
        assert union > 0
        iou = _area(land & target) / union
        assert iou >= 0.65, f"{scenario} 终点和论文轮廓的重合度只有 {iou:.3f}（实测 0.727）"


def test_continents_actually_leave_their_present_positions(world):
    """终点的大陆必须真的搬走了：原地还在的陆地不到现代的六成，中国腹地和华东要变成海。

    "原地没清成海洋"那个错会让终点看起来和今天一模一样。
    """
    modern, frames = world
    for scenario, by_time in frames.items():
        end_ma = max(by_time)
        land = by_time[end_ma] > 0
        stayed = _area(land & (modern > 0)) / _area(modern > 0)
        assert stayed <= 0.6, f"{scenario} 终点还有 {stayed:.0%} 的现代陆地留在原地（实测 41% 和 23%）"
        # 行 0 在最北：35°N 是第 54 行，105°E 是第 285 列；30°N、120°E 是第 59 行、第 300 列
        assert by_time[end_ma][54, 285] < 0, f"{scenario} 终点时中国腹地（35°N，105°E）应该已经是海"
        assert by_time[end_ma][59, 300] < 0, f"{scenario} 终点时华东（30°N，120°E）应该已经是海"
        # 现代这两个地方确实是陆地，否则上面的断言没有意义
        assert modern[54, 285] > 0 and modern[59, 300] > 0
