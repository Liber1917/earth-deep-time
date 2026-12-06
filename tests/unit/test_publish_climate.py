"""把算完的本地气候放到网页上的测试：哪些帧在清单里、每一帧往 meta/snapshot/timeline 里写什么、只动自己的东西。

2026-12-06 用户定：算完的内容全部放上网页，面板上的附加功能跟着 Aurica 走（ADR-015）。
所以 publish_climate、build_koppen_layer、build_panel_derived 三个脚本看的是同一份帧清单。
"""

from __future__ import annotations

import json

import netCDF4
import numpy as np
import pytest

from science.pipelines import build_koppen_layer as bkl
from science.pipelines import build_panel_derived as bpd
from science.pipelines import publish_climate as pc

CLIMATE_LAYERS = ("tsurf", "prec", "snowice", "vegetation")


def write_json(path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_climate_slices_cover_every_route_and_skip_endpoints(tmp_path):
    paleomap = tmp_path / "climate_jobs.json"
    write_json(paleomap, [{"name": "climate_25", "time_ma": 25}, {"name": "climate_50", "time_ma": 50}])
    routes = tmp_path / "route_jobs.json"
    write_json(routes, [
        {"name": "route_aurica_25", "time_ma": 25}, {"name": "route_aurica_250_end", "time_ma": 250},
        {"name": "route_amasia_25", "time_ma": 25}, {"name": "route_amasia_200_end", "time_ma": 200},
    ])
    slices = pc.climate_slices({"paleomap_v1": paleomap, "routes": routes})
    assert [(web, t, job) for web, t, job, _ in slices] == [
        ("paleomap_v1", 25, "climate_25"), ("paleomap_v1", 50, "climate_50"),
        ("aurica_v1", 25, "route_aurica_25"), ("amasia_v1", 25, "route_amasia_25"),
    ], "终点片不在里面：那一帧默认显示论文的已发表模拟"
    # 作业清单文件不在就当没有，不报错
    assert [job for _w, _t, job, _ in pc.climate_slices({"paleomap_v1": tmp_path / "没有这个文件.json", "routes": routes})] == [
        "route_aurica_25", "route_amasia_25"]


def test_real_job_lists_match_the_web_frames():
    slices = pc.climate_slices()
    if not slices:
        pytest.skip("作业清单不在（E:\\Temp\\edt\\bc 被清理过）")
    by_web: dict[str, set[int]] = {}
    for web, t, _job_name, _job in slices:
        by_web.setdefault(web, set()).add(t)
    assert by_web == {
        "paleomap_v1": set(range(25, 251, 25)),
        "aurica_v1": set(range(25, 250, 25)),
        "amasia_v1": set(range(25, 200, 25)),
    }
    assert not any(job.endswith("_end") for _w, _t, job, _ in slices)
    # 三个脚本看同一份清单：放上去的气候和由它推出来的图层不会错位
    assert bkl.climate_slices is pc.climate_slices and bpd.climate_slices is pc.climate_slices


def test_update_writes_four_layers_and_only_its_own_notes(tmp_path, monkeypatch):
    monkeypatch.setattr(pc, "WEB", tmp_path)
    for web, t, terrain_status in (("aurica_v1", 150, "assumption_based"), ("paleomap_v1", 50, "scenario_based")):
        write_json(tmp_path / f"scenarios/{web}/{t}/meta.json", {
            "layers": {"terrain": {"label_zh": "地形"}},
            "assumptions": [
                "别的说明",
                "气候是本地轻量模式（旧版本的说明）",
                "本地模拟较论文（ROCKE-3D）系统性偏冷约 2.7 °C（作废的对账里的数）",
                "生物群系是由本地模拟的年均温（旧版本的植被说明）",
                "太阳常数按 Gough 公式内插：旧的一行",
            ],
        })
        write_json(tmp_path / f"snapshots/{web}/{t}.json",
                   {"layer_status": {"terrain": terrain_status}, "assets": {"terrain": "/x.png"}})
    write_json(tmp_path / "timeline/aurica_v1.json", {"points": [
        {"time_ma": 150, "layers": ["terrain"], "status": "assumption_based"},
        {"time_ma": 125, "layers": ["terrain"], "status": "assumption_based"},
    ]})
    write_json(tmp_path / "timeline/paleomap_v1.json",
               {"points": [{"time_ma": 50, "layers": ["terrain"], "status": "scenario_based"}]})
    nc = tmp_path / "run.nc"
    with netCDF4.Dataset(nc, "w") as ds:  # 没有残余趋势属性的输出：平衡情况那句不写
        pass

    gms = {"gm_tsurf": 20.0, "gm_prec": 3.0, "gm_snowice": 10.0}
    pc.update_meta_snapshot_timeline("aurica_v1", 150, gms, 1390.0, nc)
    pc.update_meta_snapshot_timeline("aurica_v1", 150, gms, 1390.0, nc)  # 再跑一遍不能重复堆说明
    pc.update_meta_snapshot_timeline("paleomap_v1", 50, gms, 1364.0, nc)

    meta = read_json(tmp_path / "scenarios/aurica_v1/150/meta.json")
    assert meta["layers"]["terrain"] == {"label_zh": "地形"}, "别的图层原样保留"
    assert set(meta["layers"]) == {"terrain", *CLIMATE_LAYERS}
    tsurf = meta["layers"]["tsurf"]
    assert tsurf["asset"] == "/scenarios/aurica_v1/climate/150/tsurf.png"
    assert tsurf["status"] == "internal_simulation" and tsurf["units"] == "C"
    assert tsurf["months"] == list(range(1, 13)) and tsurf["global_mean"] == 20.0, "asset 是年平均，逐月贴图另列"
    assert meta["layers"]["snowice"]["global_mean"] == 10.0 and "透明" in meta["layers"]["snowice"]["legend_note"]
    vegetation = meta["layers"]["vegetation"]
    assert vegetation["units"] is None and len(vegetation["legend"]) == 10
    notes = meta["assumptions"]
    assert notes[0] == "别的说明"
    assert sum(n.startswith("气候是本地轻量模式") for n in notes) == 1, "旧说明被换成当前的，不重复"
    assert not any("2.7" in n for n in notes), "作废的对账里的数字不能再出现在页面上"
    assert sum(n.startswith("生物群系是由本地模拟的年均温") for n in notes) == 1
    assert any(n.startswith("太阳常数按 Gough 公式内插：150 Ma 用 1390.0 W/m²") for n in notes)
    assert any(n.startswith("本地模式和论文里的模拟不是同一个模式") for n in notes)

    snap = read_json(tmp_path / "snapshots/aurica_v1/150.json")
    assert snap["layer_status"] == {"terrain": "assumption_based", **dict.fromkeys(CLIMATE_LAYERS, "internal_simulation")}
    assert snap["assets"]["terrain"] == "/x.png" and snap["assets"]["vegetation"] == "/scenarios/aurica_v1/climate/150/vegetation.png"

    points = read_json(tmp_path / "timeline/aurica_v1.json")["points"]
    assert points[0]["layers"] == ["terrain", *CLIMATE_LAYERS] and points[0]["status"] == "assumption_based"
    assert points[0]["layer_status"] == {"terrain": "assumption_based", **dict.fromkeys(CLIMATE_LAYERS, "internal_simulation")}
    assert points[1] == {"time_ma": 125, "layers": ["terrain"], "status": "assumption_based"}, "别的时间点不动"

    # PALEOMAP 的地形是按已发表路线推演的，状态和自编路线不一样
    paleomap_point = read_json(tmp_path / "timeline/paleomap_v1.json")["points"][0]
    assert paleomap_point["layer_status"]["terrain"] == "scenario_based"
    assert read_json(tmp_path / "scenarios/paleomap_v1/50/meta.json")["layers"]["tsurf"]["asset"] == "/scenarios/paleomap_v1/climate/50/tsurf.png"


def test_to_web_and_global_mean():
    field = np.arange(32 * 64, dtype=float).reshape(32, 64)
    web = pc.to_web(field)
    assert web.shape == (160, 320) and web[5, 10] == field[1, 2], "每格重复成 5×5 个像素"
    lat = 90.0 - (np.arange(32) + 0.5) * 180.0 / 32
    # 全球平均在模式自己的网格上算，权重要铺满每一列：整场常数时就是那个常数
    assert pc.global_mean(np.full((32, 64), 7.0), lat) == pytest.approx(7.0)
    # 只有一行有值：平均值就是这一行的值乘上它在全球面积里的占比 cos(纬度) / 所有行的 cos 之和
    field = np.zeros((32, 64))
    field[5] = 20.0
    w = np.cos(np.deg2rad(lat))
    assert pc.global_mean(field, lat) == pytest.approx(20.0 * w[5] / w.sum())


def test_zonal_mean_is_the_average_along_each_latitude():
    ann = np.tile(np.array([[15.0], [-5.0], [30.0]]), (1, 64))
    np.testing.assert_allclose(bpd.zonal_mean(ann), [15.0, -5.0, 30.0])  # 每一行是一个常数，剖线就是这几个常数
    # 旧公式 (ann * w[:, None]).sum(axis=1) / (w.sum() * 64) 的分母用错了：在模式的 32 个纬度上，
    # 整场都是 20 度时它算出来还不到 1 度
    lat = np.deg2rad(90.0 - (np.arange(32) + 0.5) * 180.0 / 32)
    w = np.cos(lat)
    field = np.full((32, 64), 20.0)
    old = (field * w[:, None]).sum(axis=1) / (w.sum() * 64)
    assert old.max() < 20.0 / 10
    np.testing.assert_allclose(bpd.zonal_mean(field), np.full(32, 20.0))


def test_panel_data_follows_every_scenario_that_has_climate(tmp_path, monkeypatch):
    monkeypatch.setattr(bpd, "WEB", tmp_path)
    monkeypatch.setattr(bpd, "DERIVED", tmp_path / "derived")
    monkeypatch.setattr(bpd, "climate_slices", lambda: [
        ("aurica_v1", 150, "route_aurica_150", {}), ("aurica_v1", 125, "route_aurica_125", {}),
        ("paleomap_v1", 50, "climate_50", {}), ("amasia_v1", 25, "route_amasia_25", {}),
    ])
    runs = tmp_path / "runs"
    for web, t, job in (("aurica_v1", 150, "route_aurica_150"), ("aurica_v1", 125, "route_aurica_125"),
                        ("paleomap_v1", 50, "climate_50")):
        (runs / job / "output").mkdir(parents=True)
        (runs / job / "output" / f"recon_{job}.nc").write_bytes(b"")
        # 125 那一帧模拟算完了，但网页上还没放气候（meta 里没有地表气温）；Amasia 的片根本没算
        layers = {"terrain": {}, "tsurf": {}} if t != 125 else {"terrain": {}}
        write_json(tmp_path / f"scenarios/{web}/{t}/meta.json", {"layers": layers})
    lat = np.linspace(85.0, -85.0, 32)
    calls = []

    def fake_read(nc_path):
        calls.append(nc_path.name)
        tas_m = np.full((12, 32, 64), 10.0) + np.arange(12)[:, None, None] * 4.0  # 逐月 10 到 54 度
        return tas_m, lat

    monkeypatch.setattr(bpd, "read_monthly_tas", fake_read)
    monkeypatch.setattr(bpd, "MODERN_NC", runs / "modern.nc")
    (runs / "modern.nc").write_bytes(b"")

    bpd.build_range_and_profile(runs)
    bpd.build_delta(runs)

    assert sorted(calls) == sorted(["recon_route_aurica_150.nc", "recon_climate_50.nc", "modern.nc", "recon_climate_50.nc", "recon_route_aurica_150.nc"])
    for web, t in (("aurica_v1", 150), ("paleomap_v1", 50)):
        assert (tmp_path / f"scenarios/{web}/climate/{t}/tsurf_range.png").exists()
        assert (tmp_path / f"scenarios/{web}/climate/{t}/tsurf_delta.png").exists()
        tsurf = read_json(tmp_path / f"scenarios/{web}/{t}/meta.json")["layers"]["tsurf"]
        assert tsurf["range_asset"] == f"/scenarios/{web}/climate/{t}/tsurf_range.png"
        assert tsurf["delta_asset"] == f"/scenarios/{web}/climate/{t}/tsurf_delta.png"
    assert not (tmp_path / "scenarios/aurica_v1/125/climate").exists(), "网页上还没放气候的帧不出面板数据"
    assert not (tmp_path / "scenarios/amasia_v1").exists(), "没算的片不碰"
    zonal = read_json(tmp_path / "derived/zonal_profile.json")
    assert set(zonal["scenarios"]) == {"aurica_v1", "paleomap_v1"}, "按情景分开放，没有本地气候的情景不在里面"
    assert [e["time_ma"] for e in zonal["scenarios"]["aurica_v1"]["profile"]] == [150]
    entry = zonal["scenarios"]["paleomap_v1"]["profile"][0]
    np.testing.assert_allclose(entry["tsurf"], np.full(32, 32.0)), "逐月 10 到 54 度，年平均是 32 度"
    assert entry["lat"][0] == 85.0 and len(entry["lat"]) == 32


def test_build_koppen_layer_reads_the_same_frame_list():
    assert bkl.climate_slices is pc.climate_slices
