"""从头生成一遍网页资产，再检查产物。需要先下载数据。"""

import json
from pathlib import Path

import jsonschema
import numpy as np
import pytest
from PIL import Image

from science import snapshots
from science.pipelines import build_web_assets

REPO = Path(__file__).resolve().parents[2]
SNAPSHOT_SCHEMA = json.loads((REPO / "schemas" / "snapshot.schema.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def web():
    """在临时目录里从头生成一遍网页资产，再让各个测试去检查。

    2026-12-05 之前这个测试直接写真实的 datasets/web/：每跑一次 pytest，Aurica 和
    Amasia 的时间轴就被改回只有两个点的第一版，后来管线补上去的中间帧全部丢失，
    而且没有任何报错。

    临时目录必须放在仓库的 datasets/ 下面：管线用"相对 datasets 的路径"给资产编地址，
    放到仓库外面会报错。目录名以 web-test- 开头，用完即删，.gitignore 里也忽略了。
    """
    import shutil
    import tempfile

    if not (build_web_assets.RAW / "etopo_2022_60s_surface").exists():
        pytest.skip("原始数据还没下载，先运行 science/ingestion/fetch_sources.py")
    out = Path(tempfile.mkdtemp(prefix="web-test-", dir=REPO / "datasets"))
    original = build_web_assets.WEB
    build_web_assets.WEB = out
    try:
        build_web_assets.main()
        yield out
    finally:
        build_web_assets.WEB = original
        shutil.rmtree(out, ignore_errors=True)


def _rgba(path: Path) -> np.ndarray:
    with Image.open(path) as image:
        assert image.mode == "RGBA"
        return np.asarray(image)


def test_texture_sizes(web):
    assert _rgba(web / "modern" / "terrain.png").shape == (2048, 4096, 4)
    for relative in ("scenarios/aurica_v1/250", "scenarios/amasia_v1/200"):
        for name in ("terrain", "tsurf", "prec", "snowice"):
            assert _rgba(web / relative / f"{name}.png").shape == (720, 1440, 4), f"{relative}/{name}"


def test_modern_texture_is_north_up(web):
    """第 0 行是北纬 90 度附近的北冰洋，最后一行是南极冰盖。上下颠倒了这两个断言就会失败。"""
    image = _rgba(web / "modern" / "terrain.png").astype(int)
    top, bottom = image[:40, :, :3].mean(axis=(0, 1)), image[-40:, :, :3].mean(axis=(0, 1))
    assert top[2] > top[0] + 30, "顶行应该是海洋的蓝色"
    assert bottom[0] > bottom[2], "底行应该是陆地的颜色"


def test_modern_texture_closes_the_longitude_seam(web):
    """第一列和最后一列是同一条经线（180 度），颜色应该一样，贴到球上才不留缝。"""
    image = _rgba(web / "modern" / "terrain.png")
    np.testing.assert_array_equal(image[:, 0], image[:, -1])


def test_modern_land_fraction_is_about_29_percent(web):
    meta = json.loads((web / "modern" / "terrain_meta.json").read_text(encoding="utf-8"))
    assert meta["layers"]["terrain"]["land_fraction"] == pytest.approx(0.291, abs=0.002)


def test_endpoint_texture_keeps_the_real_band_heights(web):
    """纬度带两头各 2 度、中间各 4 度，在 720 行的贴图上就是 8 行和 16 行。色块的边界应该正好落在这些行上。"""
    image = _rgba(web / "scenarios" / "aurica_v1" / "250" / "tsurf.png")
    block_boundaries = np.flatnonzero(np.any(image[1:] != image[:-1], axis=(1, 2))) + 1
    assert block_boundaries.tolist() == list(range(8, 713, 16))


def test_metas_expose_units_legends_and_provenance(web):
    for relative in ("modern", "scenarios/aurica_v1/250", "scenarios/amasia_v1/200"):
        meta_name = "terrain_meta.json" if relative == "modern" else "meta.json"
        meta = json.loads((web / relative / meta_name).read_text(encoding="utf-8"))
        assert meta["provenance"]["citation"] and meta["provenance"]["license"] and meta["provenance"]["source_sha256"]
        for name, layer in meta["layers"].items():
            assert layer["asset"] == f"{name}.png" and (web / relative / layer["asset"]).exists()
            assert layer["label_zh"] and layer["status"]
            assert len(layer["legend"]) >= 2
            assert "units" in layer  # 可以是 null（文件里没写），但这个字段必须在
            if layer["units"] is None:
                assert layer.get("units_note"), "没写单位就要有一句说明"


def test_endpoint_meta_reports_the_paper_values(web):
    meta = json.loads((web / "scenarios" / "aurica_v1" / "250" / "meta.json").read_text(encoding="utf-8"))
    assert meta["layers"]["tsurf"]["global_mean"] == pytest.approx(20.56, abs=0.01)
    assert meta["layers"]["tsurf"]["units"] == "C"
    assert meta["layers"]["prec"]["units"] == "mm/day"
    assert meta["provenance"]["archive_experiment"] == "F_AURICA_250f_01"
    assert any("不是预测" in warning for warning in meta["warnings"])


def test_running_the_endpoint_pipeline_twice_gives_identical_files(web):
    """交接规格要求处理过程可复现：同样的输入跑两遍，每一个字节都应该一样。"""
    import hashlib

    out = web / "scenarios" / "aurica_v1" / "250"

    def digests():
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir())}

    before = digests()
    registry = build_web_assets.safe_load((REPO / "scenarios" / "registry.yaml").read_text(encoding="utf-8"))
    build_web_assets.build_endpoint("aurica_v1", registry["scenarios"]["aurica_v1"], snapshots.load_scenario(REPO / "scenarios" / "aurica_v1.yaml"))
    assert before and before == digests()


def test_timeline_and_snapshots_agree_with_each_other(web):
    for scenario_id, endpoint in (("aurica_v1", 250), ("amasia_v1", 200)):
        timeline = json.loads((web / "timeline" / f"{scenario_id}.json").read_text(encoding="utf-8"))
        assert [p["time_ma"] for p in timeline["points"]] == [0, endpoint]
        assert timeline["max_time_ma"] == 250
        for point in timeline["points"]:
            snapshot = json.loads((web / "snapshots" / scenario_id / f"{point['time_ma']:g}.json").read_text(encoding="utf-8"))
            jsonschema.validate(snapshot, SNAPSHOT_SCHEMA)
            assert snapshot["scenario_id"] == scenario_id
            available = sorted(k for k, v in snapshot["layer_status"].items() if v != "data_unavailable")
            assert available == sorted(set(point["layers"]) - {"plate_boundaries"})
            assert sorted(snapshot["assets"]) == available
            for asset in snapshot["assets"].values():
                assert (web / asset.lstrip("/")).exists(), asset
