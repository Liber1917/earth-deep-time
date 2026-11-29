"""原始文件的数据质量检查。需要先下载数据：python science/ingestion/fetch_sources.py"""

import hashlib
import io
import zipfile
from pathlib import Path

import pytest
import rasterio
import shapefile
from yaml import safe_load

from science.ingestion.sources import SOURCES, WAY_EXPERIMENTS, WAY_SEASONAL_MEMBERS

REPO = Path(__file__).resolve().parents[2]
RAW = REPO / "datasets" / "raw"
WAY_ZIP = RAW / "way_2021_osf_4yxnk" / "The_climates_of_Earths_next_supercontinent.zip"
ARCHIVE_ROOT = "The_climates_of_Earths_next_supercontinent/"

needs_data = pytest.mark.skipif(not WAY_ZIP.exists(), reason="原始数据还没下载，先运行 science/ingestion/fetch_sources.py")


@needs_data
@pytest.mark.parametrize("source", SOURCES, ids=[s["dataset_id"] for s in SOURCES])
def test_raw_files_match_their_manifest(source):
    manifest = safe_load((REPO / "datasets" / "manifests" / f"{source['dataset_id']}.yaml").read_text(encoding="utf-8"))
    assert manifest["license"]["name"] == source["license"]["name"]
    for entry, recorded in zip(source["files"], manifest["files"], strict=True):
        path = REPO / "datasets" / recorded["path"]
        assert path.stat().st_size == entry["size_bytes"] == recorded["size_bytes"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == recorded["sha256"]


@needs_data
def test_every_way_member_named_in_the_registry_exists_in_the_archive():
    # 登记表里的文件名是手抄的，抄错一个字母就会让管线在别处悄悄失败
    with zipfile.ZipFile(WAY_ZIP) as archive:
        names = set(archive.namelist())
    for entry in WAY_EXPERIMENTS:
        for member in (entry["topography_member"], entry["aij_annual_member"], f"RUNDECKS/{entry['n']:02d}_{entry['archive_name']}.R"):
            assert ARCHIVE_ROOT + member in names, f"{entry['archive_name']}: {member}"
    for seasonal in WAY_SEASONAL_MEMBERS.values():
        for member in seasonal.values():
            assert ARCHIVE_ROOT + member in names, member


@needs_data
def test_etopo_grid_matches_the_documented_conventions():
    path = RAW / "etopo_2022_60s_surface" / "ETOPO_2022_v1_60s_N90W180_surface.tif"
    with rasterio.open(path) as ds:
        assert ds.shape == (10800, 21600)
        assert ds.dtypes == ("float32",) and ds.count == 1
        assert ds.nodata == -99999.0
        assert ds.units == ("metre",)
        assert ds.crs.to_epsg() == 9518  # WGS 84 / EGM2008 高程
        # 第 0 行在北纬 90 度，第 0 列在西经 180 度
        assert ds.index(0.0, 90.0)[0] == 0
        assert ds.index(0.0, -89.99)[0] == ds.shape[0] - 1
        assert ds.index(-180.0, 0.0)[1] == 0
        # 已知地点：珠峰附近很高，南极中部是高原，太平洋很深
        assert ds.read(1, window=_around(ds, 27.99, 86.93)).max() > 7000
        assert ds.read(1, window=_around(ds, -80.0, 120.0)).min() > 1500
        assert ds.read(1, window=_around(ds, -10.0, -150.0)).max() < -3000


def _around(ds, lat, lon, half=1.0):
    from rasterio.windows import Window

    row, col = ds.index(lon, lat)
    return Window(col - half, row - half, 2 * half + 1, 2 * half + 1)


@needs_data
def test_etopo_has_no_nodata_cells():
    # 用户指南说 -99999 这个值不出现在任何一格数据里
    with rasterio.open(RAW / "etopo_2022_60s_surface" / "ETOPO_2022_v1_60s_N90W180_surface.tif") as ds:
        data = ds.read(1)
    assert not (data == -99999.0).any()
    assert -12000 < data.min() < -10000 < 8000 < data.max() < 9000


@needs_data
def test_natural_earth_is_wgs84_version_4_1_0():
    with zipfile.ZipFile(RAW / "natural_earth_110m_land" / "ne_110m_land.zip") as archive:
        assert archive.read("ne_110m_land.VERSION.txt").decode("ascii").strip() == "4.1.0"
        assert "GCS_WGS_1984" in archive.read("ne_110m_land.prj").decode("latin-1")
        reader = shapefile.Reader(
            shp=io.BytesIO(archive.read("ne_110m_land.shp")),
            shx=io.BytesIO(archive.read("ne_110m_land.shx")),
            dbf=io.BytesIO(archive.read("ne_110m_land.dbf")),
        )
    assert len(reader) == 127
    assert reader.shapeType == shapefile.POLYGON
    west, south, east, north = reader.bbox
    assert (west, south, east) == pytest.approx((-180.0, -90.0, 180.0))
    assert 83 < north < 84  # 最北到格陵兰北端，不到北极点


def test_paleomap_rotation_file_contains_a_future_trajectory_that_is_recorded_but_not_used():
    """决策 ADR-003：这条通到 -250 Ma 的轨迹只登记来源，不采用。记下它的规模，将来有人用到时能对上。"""
    path = RAW / "gplates_2.5_geodata" / "gplates_2.5.0_geodata.zip"
    if not path.exists():
        pytest.skip("原始数据还没下载，先运行 science/ingestion/fetch_sources.py")
    member = "GeoData/FeatureCollections/AltPlateReconstructions/Scotese_PALEOMAP_GlobalPlateModel/PALEOMAP_PlateModel.rot"
    with zipfile.ZipFile(path) as archive:
        text = archive.read(member).decode("latin-1")
    ages = []
    for line in text.splitlines():  # 每行：板块编号 年龄(百万年) 纬度 经度 角度 共轭板块 注释
        fields = line.split("#")[0].split()
        if len(fields) >= 6:
            try:
                ages.append(float(fields[1]))
            except ValueError:
                pass
    assert (min(ages), max(ages)) == (-250.0, 1100.0)
    assert sum(age < 0 for age in ages) == 293
    assert sum(age == -250.0 for age in ages) == 256
