"""网页"气候分区（柯本）"图层的测试：图例、贴图、占比、以及只写自己这一层不碰别的。

用户新要求（2026-12-05）：柯本气候区域的颜色要在网页上标注出来。
"""

from __future__ import annotations

import inspect
import json

import numpy as np
import pytest

from science.climate_downscaling import koppen
from science.pipelines import build_koppen_layer as bkl


def test_every_class_has_a_legend_entry_with_a_chinese_name():
    assert set(koppen.NAME_ZH) == set(koppen.NAME_OF.values()), "30 类每一类都要有中文名"
    legend = koppen.legend_zh()
    assert [stop["value"] for stop in legend] == list(range(1, 31))
    for stop, (code, name, color) in zip(legend, koppen.CLASSES):
        assert stop["name_zh"].startswith(f"{name} "), "图例里要带类别字母，看图的人才能对上"
        assert tuple(stop["color"]) == tuple(color)
    assert len({tuple(stop["color"]) for stop in legend}) == 30, "颜色两两不同，界面上才能按颜色反查"
    assert set(koppen.GROUP_ZH) == {name[0] for name in koppen.NAME_OF.values()}


def test_render_is_blocky_and_sea_is_transparent():
    codes = np.zeros((32, 64), dtype=np.uint8)
    codes[5, 7] = koppen.CODE_OF["BWh"]
    codes[10, 40] = koppen.CODE_OF["ET"]
    land = np.zeros((32, 64), dtype=bool)
    land[5, 7] = land[10, 40] = True
    rgba = bkl.render(codes, land)
    assert rgba.shape == (160, 320, 4)
    assert (rgba[25:30, 35:40] == [255, 0, 0, 255]).all(), "第 5 行第 7 列的格铺成 5×5 个像素，位置不挪"
    assert (rgba[50:55, 200:205] == [178, 178, 178, 255]).all()
    assert (rgba[..., 3] == 0).sum() == 160 * 320 - 50, "除了那两个格，其余（海）全透明"


def test_land_share_is_area_weighted_and_sums_to_100():
    lat = np.linspace(85.0, -85.0, 32)
    codes = np.zeros((32, 64), dtype=np.uint8)
    codes[:16] = koppen.CODE_OF["Dfc"]  # 北半球一半
    codes[16:] = koppen.CODE_OF["BWh"]
    land = np.ones((32, 64), dtype=bool)
    share = bkl.land_share(codes, land, lat)
    assert [name for name, _percent in share] == ["BWh", "Dfc"]  # 高纬权重小，南半球那半面积更大
    assert sum(percent for _name, percent in share) == 100
    assert bkl.land_share(codes, ~land, lat) == []


def test_update_touches_only_its_own_layer(tmp_path, monkeypatch):
    import netCDF4

    monkeypatch.setattr(bkl, "WEB", tmp_path)
    (tmp_path / "scenarios/x/250").mkdir(parents=True)
    (tmp_path / "snapshots/x").mkdir(parents=True)
    (tmp_path / "timeline").mkdir()
    (tmp_path / "scenarios/x/250/meta.json").write_text(json.dumps({
        "layers": {"terrain": {"label_zh": "地形"}}, "assumptions": ["气候分区是按柯本（旧版本的说明）", "别的说明"],
    }), encoding="utf-8")
    (tmp_path / "snapshots/x/250.json").write_text(json.dumps({
        "layer_status": {"terrain": "scenario_based"}, "assets": {"terrain": "/scenarios/x/250/terrain.png"},
    }), encoding="utf-8")
    (tmp_path / "timeline/x.json").write_text(json.dumps({
        "points": [{"time_ma": 250, "layers": ["terrain"], "layer_status": {"terrain": "scenario_based"}},
                   {"time_ma": 249, "layers": ["terrain"]}],
    }), encoding="utf-8")
    nc = tmp_path / "run.nc"
    with netCDF4.Dataset(nc, "w") as ds:  # 没有残余趋势属性的输出：平衡情况那句不写
        pass

    bkl.update_meta_snapshot_timeline("x", 250, nc, [("BWh", 60), ("Am", 40)])
    bkl.update_meta_snapshot_timeline("x", 250, nc, [("BWh", 60), ("Am", 40)])  # 再跑一遍不能重复堆说明
    bkl.update_meta_snapshot_timeline("x", 250, nc, [("BWh", 55), ("Am", 45)])  # 换了写法重出，旧的占比说明要被换掉

    meta = json.loads((tmp_path / "scenarios/x/250/meta.json").read_text(encoding="utf-8"))
    assert meta["layers"]["terrain"] == {"label_zh": "地形"}, "别的图层原样保留"
    layer = meta["layers"][bkl.LAYER]
    assert layer["label_zh"] == "气候分区（柯本）" and layer["status"] == "internal_simulation"
    assert layer["asset"] == "/scenarios/x/climate/250/koppen.png"
    assert len(layer["legend"]) == 30 and layer["units"] is None and "units_note" not in layer
    share_lines = [a for a in meta["assumptions"] if a.startswith("这一帧陆地上各类气候的占比")]
    assert share_lines == ["这一帧陆地上各类气候的占比：BWh 55%、Am 45%。"]
    assert meta["assumptions"][0] == "别的说明" and "气候分区是按柯本（旧版本的说明）" not in meta["assumptions"]
    assert bkl.ARIDITY_NOTE in meta["assumptions"]
    snap = json.loads((tmp_path / "snapshots/x/250.json").read_text(encoding="utf-8"))
    assert snap["layer_status"] == {"terrain": "scenario_based", "koppen": "internal_simulation"}
    assert snap["assets"]["koppen"] == "/scenarios/x/climate/250/koppen.png"
    points = json.loads((tmp_path / "timeline/x.json").read_text(encoding="utf-8"))["points"]
    assert points[0]["layers"] == ["terrain", "koppen"] and points[0]["layer_status"]["koppen"] == "internal_simulation"
    assert points[1]["layers"] == ["terrain"], "别的时间点不动"


def test_koppen_notes_go_right_after_the_method_note(tmp_path, monkeypatch):
    """放气候的脚本先运行，已经写了方法说明（后面还带着半句别的话）：气候分区的两句紧跟其后，方法说明不再重复。"""
    import netCDF4

    monkeypatch.setattr(bkl, "WEB", tmp_path)
    written = bkl.METHOD_NOTE + "不是论文的模拟结果。"
    (tmp_path / "scenarios/y/50").mkdir(parents=True)
    (tmp_path / "snapshots/y").mkdir(parents=True)
    (tmp_path / "timeline").mkdir()
    (tmp_path / "scenarios/y/50/meta.json").write_text(json.dumps({
        "layers": {"tsurf": {"label_zh": "地表气温"}}, "assumptions": ["别的说明", written, "太阳常数的一行"],
    }), encoding="utf-8")
    (tmp_path / "snapshots/y/50.json").write_text(json.dumps({"layer_status": {"tsurf": "internal_simulation"}, "assets": {}}),
                                                   encoding="utf-8")
    (tmp_path / "timeline/y.json").write_text(json.dumps({"points": [{"time_ma": 50, "layers": ["tsurf"]}]}), encoding="utf-8")
    nc = tmp_path / "run.nc"
    with netCDF4.Dataset(nc, "w") as ds:
        pass

    bkl.update_meta_snapshot_timeline("y", 50, nc, [("Af", 100)])

    meta = json.loads((tmp_path / "scenarios/y/50/meta.json").read_text(encoding="utf-8"))
    assert meta["assumptions"] == ["别的说明", written, bkl.ARIDITY_NOTE, "这一帧陆地上各类气候的占比：Af 100%。", "太阳常数的一行"]
    assert set(meta["layers"]) == {"tsurf", "koppen"}, "温度那一层原样保留"


def test_aridity_follows_the_classifier_default():
    assert bkl.default_aridity() == "summer_high" == inspect.signature(koppen.classify).parameters["aridity"].default, \
        "干旱界线用 Peel et al. (2007) 原文的写法（ADR-014），网页图层和主图跟着同一个默认值"


# 哪些帧出气候分区（publish_climate.climate_slices，PALEOMAP、Aurica、Amasia 的中间帧，没算完的跳过）
# 和放气候、面板数据的脚本是同一份清单，测试在 test_publish_climate.py 里。
