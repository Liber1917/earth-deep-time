"""用存档里的数据对照论文，核对坐标约定和实验身份。需要先下载数据。"""

import zipfile
from pathlib import Path

import numpy as np
import pytest

from science.climate import way

WAY_ZIP = Path(__file__).resolve().parents[2] / "datasets" / "raw" / "way_2021_osf_4yxnk" / "The_climates_of_Earths_next_supercontinent.zip"


@pytest.fixture(scope="module")
def archive():
    if not WAY_ZIP.exists():
        pytest.skip("原始数据还没下载，先运行 science/ingestion/fetch_sources.py")
    with zipfile.ZipFile(WAY_ZIP) as handle:
        yield handle


def test_latitude_bands_reproduce_the_cell_areas_stored_in_the_files(archive):
    """格点面积 axyp 是模式自己记下来的。按我们认定的纬度带算出的球面面积要和它成比例。"""
    expected = np.diff(np.sin(np.deg2rad(way.LAT_EDGES_DEG)))
    for entry in way.WAY_EXPERIMENTS:
        area = np.asarray(way.read_member(archive, entry["aij_annual_member"])["axyp"].values).reshape(way.N_LAT, way.N_LON)
        np.testing.assert_allclose(area, np.broadcast_to(area[:, :1], area.shape), rtol=1e-6)  # 同一条纬度带上面积相同
        np.testing.assert_allclose(area[:, 0] / area[1, 0], expected / expected[1], rtol=1e-4, err_msg=entry["archive_name"])


@pytest.mark.parametrize("n", range(1, 10))
def test_global_mean_surface_temperature_matches_paper_table_1(archive, n):
    """论文表 1 的 Tc 是最后 10 年的全球平均地表气温。用 tsurf 按格点面积加权重算，应该对得上。"""
    entry = way.experiment(n)
    climate = way.read_member(archive, entry["aij_annual_member"])
    computed = way.area_weighted_mean(way.physical_values(climate, "tsurf"), climate["axyp"].values)
    assert computed == pytest.approx(entry["recomputed_tc_c"], abs=0.01)
    assert computed == pytest.approx(entry["paper_tc_c"], abs=0.1)


def _land_weight(archive, member):
    topo = way.read_member(archive, member)
    land = way.physical_values(topo, "fgrnd") + np.nan_to_num(way.physical_values(topo, "fgice"))
    return land * np.diff(np.sin(np.deg2rad(way.LAT_EDGES_DEG)))[:, None]


def test_continent_positions_match_the_paper_descriptions(archive):
    """论文说 Aurica 在低纬度，Amasia 在高北纬、南极留下一块。如果纬度被弄反，这两个比例会对不上。"""
    lat = way.LAT_CENTRES_DEG
    aurica = _land_weight(archive, "INPUT_FILES/Z72X46N_aurica_250f.nc")
    amasia = _land_weight(archive, "INPUT_FILES/Z72X46N_amasia_200f2.nc")
    assert aurica[np.abs(lat) < 30].sum() / aurica.sum() > 0.6
    assert amasia[lat > 0].sum() / amasia.sum() > 0.8
    assert amasia[np.abs(lat) < 30].sum() / amasia.sum() < 0.2


@pytest.mark.parametrize("member, name", [
    ("INPUT_FILES/Z72X46N_aurica_rand_ctrl.nc", "CTRL"),
    ("INPUT_FILES/Z72X46N_aurica_rand_PD.nc", "PD"),
    ("INPUT_FILES/Z72X46N_aurica_250f.nc", "250f"),
    ("INPUT_FILES/Z72X46N_amasia_rand_PD4.nc", "PD4"),
    ("INPUT_FILES/Z72X46N_amasia_200f2.nc", "200f2"),
])
def test_elevation_ranges_of_the_topography_variants(archive, member, name):
    """论文：平原版 1–200 米，平均高度版 1–4000 米，带山版有 2000–7000 米的山。"""
    elevation = way.physical_values(way.read_member(archive, member), "zatmo")
    highest = float(np.nanmax(elevation))
    if name in ("250f", "200f2"):
        assert 2000 < highest < 8000, name  # 有高山，所以推断它是带山的那一版
    elif name == "CTRL":
        assert highest <= 200, name
    else:
        assert highest <= 4000, name


def test_polar_bands_are_what_the_archive_says(archive):
    """贴图最上、最下各一整行色带，看图的人会起疑，所以把数据里的实际情况固定下来。"""
    aurica = way.read_member(archive, "INPUT_FILES/Z72X46N_aurica_250f.nc")
    assert (aurica["fgrnd"].values[0] == 1).all() and (aurica["zatmocean"].values[0] == 0).all()  # 南极点一带是高程 0 的陆地
    assert (aurica["focean"].values[-1] == 1).all()  # 北极点一带是海洋
    amasia = way.read_member(archive, "INPUT_FILES/Z72X46N_amasia_200f2.nc")
    assert (amasia["fgrnd"].values[0] == 1).all() and (amasia["fgrnd"].values[-1] == 1).all()  # 两极都是陆地


def test_climate_fields_have_no_undeclared_missing_values(archive):
    """导出成贴图的四个变量在所有格子上都应该是有效值。"""
    for n in (3, 6):
        climate = way.read_member(archive, way.experiment(n)["aij_annual_member"])
        for name in ("tsurf", "prec", "snowicefr"):
            assert np.isfinite(way.physical_values(climate, name)).all(), name
