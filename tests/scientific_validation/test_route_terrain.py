"""自编路线地形的回归测试。

2026-12-05、12-06 这条管线出过几个错，都是"渲染正常、内容不对"，靠人看图或别人独立验证才发现：
- 大陆搬走后原地没清成海洋，中间帧里今天的大陆原封不动（陆占比从 29% 涨到 41%）；
- 关键帧存了拟合旋转的反方向，终点大陆在镜像位置；
- 填缝的写法会无中生有地造出陆地（陆占比涨到 32%）；
- 拟合时把论文掩膜南北翻转了，Amasia 的大陆整个被聚到了南半球；
- 分块把欧洲和亚洲各算一块，终点各转各的，中间裂开一个几百公里宽的海湾（2026-12-06，
  用户在主图上看出"亚欧大陆被切了一刀"）。
- 2026-12-12 往出地形里加了最后一步"填掉模式看不见的被围水面"（trapped_water，ADR-017）。
  这一步不许改变气候模式读进去的地形，这里拿现存的边界条件文件逐格对。
这里用物理上必须成立的性质把它们钉住。轮廓重合度只在论文自己的 46×72 网格上比
（把我们的陆地占比聚合成论文的格子再比），不在放大后的 1° 图上比。
需要原始数据（ETOPO、Way et al. 2021 存档、拟合结果），缺数据就跳过。
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

import science.pipelines.build_route_frames as route_frames
from science.climate_reconciliation.make_bc import T21_LAT_DEFAULT, convert_fields
from science.climate_reconciliation.run_notes import bc_land_mask_path, read_sra_mask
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
    seas_for,
)
from science.trajectory import route_fit
from science.trajectory.route_blocks import rigid_blocks
from science.trajectory.rotations import quat_conjugate

REPO = Path(__file__).resolve().parents[2]
SAMPLE_TIMES = [1, 50, 125, 200]
LAT1 = 89.5 - np.arange(180)  # 行 0 最北
BANDS = [(50, 70), (30, 50), (-50, -30), (-70, -50)]  # 纬度带（度），北纬为正
BC_DIR = Path("E:/Temp/edt/bc/route_climate_bc")  # 路线气候的边界条件文件（2026-12-06 生成）
G = 9.80665  # 边界条件里的地形是位势（米乘以它）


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


def _needs_boundary_conditions() -> None:
    if not (BC_DIR / "jobs.json").exists():
        pytest.skip("路线气候的边界条件文件不在")


def _sra_height(job: dict) -> np.ndarray:
    """边界条件文件里每个模式格的陆地平均高程（米）。"""
    mask_path = bc_land_mask_path(job)
    topo_path = mask_path.with_name(mask_path.name.replace("0172", "0129"))
    lines = topo_path.read_text(encoding="ascii").splitlines()
    return np.array([float(token) for line in lines[1:] for token in line.split()]).reshape(32, 64) / G


def test_filling_trapped_water_leaves_the_climate_model_input_unchanged():
    """出地形的最后一步把被大陆围住、模式看不见的水面填成了陆地。填了以后，气候模式读进去的地形
    必须和算这几片气候的时候一模一样：海陆掩膜逐格相同，每一格陆地的平均高程相同。
    拿现存的边界条件文件来对（它们是加这一步之前生成的）。对不上的话，算过的气候就不能配这版地形。"""
    _needs_data()
    _needs_boundary_conditions()
    modern = modern_grid_1deg()
    owner_code, owner_table = block_owner_table(modern)
    src_lat = 90.0 - (np.arange(180) + 0.5)
    src_lon = -180.0 + (np.arange(360) + 0.5)
    routes = {}
    for job in json.loads((BC_DIR / "jobs.json").read_text(encoding="utf-8")):
        scenario = job["scenario"]
        if scenario not in routes:
            fit_file, end_ma = FIT_FILES[scenario]
            routes[scenario] = build_routes(scenario, load_fits(fit_file)[scenario], end_ma)
        elev = frame_elevation(routes[scenario], owner_code, owner_table, modern, -float(job["time_ma"]),
                               seas_for(scenario, -float(job["time_ma"])))
        land, topo = convert_fields((elev > 0).astype(float), np.maximum(elev, 0.0), src_lat, src_lon, T21_LAT_DEFAULT)
        land = land > 0.5
        np.testing.assert_array_equal(land, read_sra_mask(bc_land_mask_path(job)), f"{job['name']}：模式里的海陆变了")
        height = _sra_height(job)
        assert float(np.abs(topo[land] / G - height[land]).max()) < 0.01, f"{job['name']}：模式里陆地格的平均高程变了"


def test_seas_list_fills_only_water_the_model_cannot_see(monkeypatch):
    """按气候收支定的名单（ADR-018）让两片模式看不见的海（今天的波罗的海、红海，跟着大陆搬进了干旱带）
    在被围死的那些时刻填成陆地。名单只许多填水：原来是陆地的一格不动，气候模式读进去的海陆和平均高程不变；
    名单里没有的时刻，地形和没有名单时逐格相同。"""
    _needs_data()
    modern = modern_grid_1deg()
    owner_code, owner_table = block_owner_table(modern)
    src_lat = 90.0 - (np.arange(180) + 0.5)
    src_lon = -180.0 + (np.arange(360) + 0.5)
    routes = {scenario: build_routes(scenario, load_fits(FIT_FILES[scenario][0])[scenario], FIT_FILES[scenario][1]) for scenario in FIT_FILES}
    filled = 0
    for scenario, times in (("aurica", [189, 190, 195, 200, 208, 209, 250]), ("amasia", [100, 200])):
        for time_ma in times:
            where = f"{scenario} {time_ma} Ma"
            extra = seas_for(scenario, -float(time_ma))
            plain = frame_elevation(routes[scenario], owner_code, owner_table, modern, -float(time_ma))
            listed = frame_elevation(routes[scenario], owner_code, owner_table, modern, -float(time_ma), extra)
            monkeypatch.setattr(route_frames, "fill_trapped_water", lambda elev, *_args, **_kwargs: elev)
            unfilled = frame_elevation(routes[scenario], owner_code, owner_table, modern, -float(time_ma))
            monkeypatch.undo()
            np.testing.assert_array_equal(listed[unfilled > 0], unfilled[unfilled > 0]), f"{where}：原来是陆地的地方动了"
            if extra is None:
                np.testing.assert_array_equal(listed, plain, f"{where}：名单里没有这个时刻，地形不该变")
                continue
            added = (listed > 0) & (plain <= 0)
            assert not ((plain > 0) & (listed <= 0)).any(), f"{where}：名单让陆地变成了水"
            assert not (added & (unfilled > 0)).any(), f"{where}：名单填到了原来是陆地的地方"
            land_plain, topo_plain = convert_fields((plain > 0).astype(float), np.maximum(plain, 0.0), src_lat, src_lon, T21_LAT_DEFAULT)
            land_listed, topo_listed = convert_fields((listed > 0).astype(float), np.maximum(listed, 0.0), src_lat, src_lon, T21_LAT_DEFAULT)
            np.testing.assert_array_equal(land_listed, land_plain, f"{where}：模式里的海陆变了")
            both = land_plain > 0.5
            assert float(np.abs(topo_listed[both] - topo_plain[both]).max()) < 0.01 * G, f"{where}：模式里陆地格的平均高程变了"
            filled += int(added.sum())
    assert filled > 100, f"名单在取样的时刻里只多填了 {filled} 格，这个测试没考到东西"


def test_trapped_water_rule_fills_something_at_the_aurica_endpoint(monkeypatch):
    """上一条只保证"填了等于没填"，这一条保证规则在真实的终点上确实填了东西（不然上一条是空的）。"""
    _needs_data()
    modern = modern_grid_1deg()
    owner_code, owner_table = block_owner_table(modern)
    fit_file, end_ma = FIT_FILES["aurica"]
    routes = build_routes("aurica", load_fits(fit_file)["aurica"], end_ma)
    monkeypatch.setattr(route_frames, "fill_trapped_water", lambda elev, *_args, **_kwargs: elev)
    unfilled = frame_elevation(routes, owner_code, owner_table, modern, -float(end_ma))
    monkeypatch.undo()
    filled = frame_elevation(routes, owner_code, owner_table, modern, -float(end_ma))
    changed = (filled > 0) & (unfilled <= 0)
    assert changed.sum() > 50, f"终点只填了 {int(changed.sum())} 格"
    np.testing.assert_array_equal(filled[unfilled > 0], unfilled[unfilled > 0]), "原来是陆地的地方一格都不能动"
    zero = frame_elevation(routes, owner_code, owner_table, modern, 0.0)
    np.testing.assert_array_equal(zero, modern)


def test_fine_terrain_fill_keeps_each_model_cell_mean():
    """0.1° 的地形（主图用）也做这一步。每个模式格里陆地的平均高程填前填后一样（主图的气温按它订正），
    原来是陆地的地方不动。"""
    _needs_data()
    if not (REPO / "datasets/raw/etopo_2022_60s_surface").exists():
        pytest.skip("ETOPO 原始数据还没下载")
    from science.pipelines.route_fine_terrain import STEP, etopo_0p1, fine_frame
    from science.trajectory.trapped_water import land_mean_by_cell

    modern = modern_grid_1deg()
    owner_code, owner_table = block_owner_table(modern)
    fit_file, end_ma = FIT_FILES["aurica"]
    routes = build_routes("aurica", load_fits(fit_file)["aurica"], end_ma)
    z_fine = etopo_0p1()
    unfilled = fine_frame(routes, owner_code, owner_table, z_fine, -float(end_ma), np.zeros(2048, dtype=bool))
    model_land = route_frames.model_land_cells(frame_elevation(routes, owner_code, owner_table, modern, -float(end_ma)))
    filled = fine_frame(routes, owner_code, owner_table, z_fine, -float(end_ma), model_land)
    changed = (filled > 0) & (unfilled <= 0)
    assert changed.sum() > 100, f"终点只填了 {int(changed.sum())} 个细格"
    np.testing.assert_array_equal(filled[unfilled > 0], unfilled[unfilled > 0])
    before, after = land_mean_by_cell(unfilled, STEP), land_mean_by_cell(filled, STEP)
    assert float(np.abs(after - before).max()) < 0.01, "有的模式格里陆地的平均高程变了"
