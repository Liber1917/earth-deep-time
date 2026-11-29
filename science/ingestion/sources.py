"""已登记的数据源（Phase 0）。

每一条都在 2026-11-28 的审计中核实过，证据和未解决项见 docs/data-audit-report.md。
这里只记录"来源怎么说、文件里实际是什么"，不记录任何推断出来的科学结论。
"""

# Way et al. (2021) 存档里的 9 个实验。
# archive_name 是存档里的 rundeck 名；paper_row 是论文表 1 的对应行。
# 对应关系靠数值核对过：用存档里的 tsurf 按格点面积加权求全球平均，和论文表 1 的 Tc 一致到 0.1 °C。
# 9 个实验都对过：按格点面积加权的全球平均地表气温和论文表 1 的差不超过 0.04 °C，
# 见 tests/scientific_validation/test_way_against_paper.py。
WAY_EXPERIMENTS = [
    {
        "n": 1,
        "archive_name": "F_AURICA_RAND_CTRL_01",
        "paper_row": "01 Aurica CTRL",
        "scenario_hint": "Aurica, about 250 Myr into the future (paper section 2.1)",
        "topography_class": "CTRL",
        "insolation_wm2": 1396.4,
        "length_of_day_h": 24.5,
        "topography_member": "INPUT_FILES/Z72X46N_aurica_rand_ctrl.nc",
        "aij_annual_member": "AIJ/01_ANN1990-1999.aijFAURICARANDCTRL01.nc",
        "paper_tc_c": 20.5,
        "recomputed_tc_c": 20.53,
    },
    {
        "n": 2,
        "archive_name": "F_AURICA_RAND_PD_01",
        "paper_row": "02 Aurica PD",
        "scenario_hint": "Aurica, about 250 Myr into the future (paper section 2.1)",
        "topography_class": "PD",
        "insolation_wm2": 1396.4,
        "length_of_day_h": 24.5,
        "topography_member": "INPUT_FILES/Z72X46N_aurica_rand_PD.nc",
        "aij_annual_member": "AIJ/02_ANN2490-2499.aijFAURICARANDPD01.nc",
        "paper_tc_c": 20.6,
        "recomputed_tc_c": 20.58,
    },
    {
        "n": 3,
        "archive_name": "F_AURICA_250f_01",
        "paper_row": "03 Aurica MTNS",
        "scenario_hint": "Aurica, about 250 Myr into the future (paper section 2.1)",
        "topography_class": "MTNS (inferred, see note)",
        "insolation_wm2": 1396.4,
        "length_of_day_h": 24.5,
        "topography_member": "INPUT_FILES/Z72X46N_aurica_250f.nc",
        "aij_annual_member": "AIJ/03_ANN1990-1999.aijFAURICA250f01.nc",
        "paper_tc_c": 20.6,
        "recomputed_tc_c": 20.56,
    },
    {
        "n": 4,
        "archive_name": "F_AMASIA_RAND_CTRL_04",
        "paper_row": "04 Amasia CTRL",
        "scenario_hint": "Amasia, about 200 Myr into the future (paper section 2.1)",
        "topography_class": "CTRL",
        "insolation_wm2": 1391.3,
        "length_of_day_h": 24.5,
        "topography_member": "INPUT_FILES/Z72X46N_amasia_rand_ctrl4.nc",
        "aij_annual_member": "AIJ/04_ANN2990-2999.aijFAMASIARANDCTRL04.nc",
        "paper_tc_c": 19.5,
        "recomputed_tc_c": 19.48,
    },
    {
        "n": 5,
        "archive_name": "F_AMASIA_RAND_PD4_02",
        "paper_row": "05 Amasia PD",
        "scenario_hint": "Amasia, about 200 Myr into the future (paper section 2.1)",
        "topography_class": "PD",
        "insolation_wm2": 1391.3,
        "length_of_day_h": 24.5,
        "topography_member": "INPUT_FILES/Z72X46N_amasia_rand_PD4.nc",
        "aij_annual_member": "AIJ/05_ANN2990-2999.aijFAMASIARANDPD402.nc",
        "paper_tc_c": 16.9,
        "recomputed_tc_c": 16.88,
    },
    {
        "n": 6,
        "archive_name": "F_AMASIA_200f_01",
        "paper_row": "06 Amasia MTNS",
        "scenario_hint": "Amasia, about 200 Myr into the future (paper section 2.1)",
        "topography_class": "MTNS (inferred, see note)",
        "insolation_wm2": 1391.3,
        "length_of_day_h": 24.5,
        "topography_member": "INPUT_FILES/Z72X46N_amasia_200f2.nc",
        "aij_annual_member": "AIJ/06_ANN2990-2999.aijFAMASIA200f01.nc",
        "paper_tc_c": 20.2,
        "recomputed_tc_c": 20.19,
    },
    {
        "n": 7,
        "archive_name": "F_Earth_NoAer_NoO3b",
        "paper_row": "07 Earth #1",
        "scenario_hint": "Present-day Earth topography, no aerosols, no ozone",
        "topography_class": "present-day Earth",
        "insolation_wm2": 1360.67,
        "length_of_day_h": None,
        "topography_member": "INPUT_FILES/Z72X46N_gas.1_nocasp_btub005.nc",
        "aij_annual_member": "AIJ/07_ANN2990-2999.aijFEarthNoAerNoO3b.nc",
        "paper_tc_c": 13.5,
        "recomputed_tc_c": 13.50,
    },
    {
        "n": 8,
        "archive_name": "F_Earth_NoAer_NoO3_Rotb",
        "paper_row": "08 Earth #2",
        "scenario_hint": "Present-day Earth topography, slower rotation",
        "topography_class": "present-day Earth",
        "insolation_wm2": 1360.67,
        "length_of_day_h": 24.5,
        "topography_member": "INPUT_FILES/Z72X46N_gas.1_nocasp_btub005.nc",
        "aij_annual_member": "AIJ/08_ANN2990-2999.aijFEarthNoAerNoO3Rotb.nc",
        "paper_tc_c": 13.3,
        "recomputed_tc_c": 13.28,
    },
    {
        "n": 9,
        "archive_name": "F_Earth_NoAer_NoO3_Rot_Insb",
        "paper_row": "09 Earth #3",
        "scenario_hint": "Present-day Earth topography, slower rotation, higher insolation",
        "topography_class": "present-day Earth",
        "insolation_wm2": 1396.4,
        "length_of_day_h": 24.5,
        "topography_member": "INPUT_FILES/Z72X46N_gas.1_nocasp_btub005.nc",
        "aij_annual_member": "AIJ/09_ANN2990-2999.aijFEarthNoAerNoO3RotInsb.nc",
        "paper_tc_c": 17.7,
        "recomputed_tc_c": 17.66,
    },
]

# 存档里有 DJF / JJA 季节平均（50 个季节的平均）的实验，其余实验只有年平均。
WAY_SEASONAL_MEMBERS = {
    2: {"DJF": "AIJ/02_DJF2450-2499.aijFAURICARANDPD01.nc", "JJA": "AIJ/02_JJA2450-2499.aijFAURICARANDPD01.nc"},
    5: {"DJF": "AIJ/05_DJF2950-2999.aijFAMASIARANDPD402.nc", "JJA": "AIJ/05_JJA2950-2999.aijFAMASIARANDPD402.nc"},
    9: {"DJF": "AIJ/09_DJF2950-2999.aijFEarthNoAerNoO3RotInsb.nc", "JJA": "AIJ/09_JJA2950-2999.aijFEarthNoAerNoO3RotInsb.nc"},
}

SOURCES = [
    {
        "dataset_id": "etopo_2022_60s_surface",
        "title": "ETOPO 2022 15 Arc-Second Global Relief Model, 60 arc-second global surface grid",
        "provider": "NOAA National Centers for Environmental Information (NCEI)",
        "landing_page": "https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        "doi": "10.25921/fd45-gt74",
        "version": "ETOPO_2022_v1 (file dated 2022-10-04)",
        "citation": (
            "NOAA National Centers for Environmental Information. 2022: ETOPO 2022 15 Arc-Second "
            "Global Relief Model. NOAA National Centers for Environmental Information. "
            "https://doi.org/10.25921/fd45-gt74"
        ),
        "license": {
            "name": "Freely available for private, academic and commercial use (User Guide 1.2, section 4)",
            "url": "https://www.ngdc.noaa.gov/mgg/global/relief/ETOPO2022/docs/1.2%20ETOPO%202022%20User%20Guide.pdf",
            "redistribution_allowed": True,
        },
        "files": [
            {
                "url": (
                    "https://www.ngdc.noaa.gov/mgg/global/relief/ETOPO2022/data/60s/"
                    "60s_surface_elev_gtif/ETOPO_2022_v1_60s_N90W180_surface.tif"
                ),
                "filename": "ETOPO_2022_v1_60s_N90W180_surface.tif",
                "size_bytes": 465969062,
                "sha256": None,
                "md5": None,
            }
        ],
        "data": {
            "format": "GeoTIFF, 1 band, float32",
            "crs": "WGS 84 geographic (EPSG:4326); heights in metres relative to the EGM2008 geoid",
            "grid_shape_rows_cols": [10800, 21600],
            "spatial_resolution": "60 arc-seconds (0.0166667 degree)",
            "registration": "node_offset=1: grid points at -180 + i/60 (no +180 column), first row at +90",
            "longitude_convention": "-180 to +180",
            "latitude_order": "north to south",
            "units": "metre",
            "nodata": -99999.0,
            "temporal_coverage": "present-day compilation of sources of various dates; not a single epoch",
            "variables": [
                {"name": "band 1 (elevation)", "standard_name": None, "units": "metre", "dimensions": ["y", "x"], "fill_value": -99999.0},
            ],
        },
        "notes": [
            "The 60-second grid was downsampled by NOAA from the 15 arc-second tiles (User Guide section 2.2).",
            "GeoTIFF chosen over the NetCDF-4 twin (478290125 bytes) because the repository path contains non-ASCII characters and HDF5 on Windows is unreliable with such paths.",
        ],
    },
    {
        "dataset_id": "way_2021_osf_4yxnk",
        "title": "The Climates of Earth's Next Supercontinent: OSF project 4yxnk data archive",
        "provider": "Michael J. Way (NASA GISS) via the Open Science Framework",
        "landing_page": "https://osf.io/4yxnk/",
        "doi": "10.17605/OSF.IO/4YXNK",
        "version": "OSF file version 1, dated 2021-06-16",
        "citation": (
            "Way, M. J., Davies, H. S., Duarte, J. C., & Green, J. A. M. (2021). The Climates of Earth's Next "
            "Supercontinent: Effects of Tectonics, Rotation Rate, and Insolation. Geochemistry, Geophysics, "
            "Geosystems, 22(8). https://doi.org/10.1029/2021GC009983"
        ),
        "license": {
            "name": "CC-BY Attribution 4.0 International (OSF project licence; also stored as a global attribute inside the NetCDF files)",
            "url": "https://creativecommons.org/licenses/by/4.0/",
            "redistribution_allowed": True,
        },
        "files": [
            {
                "url": "https://osf.io/download/7gstm/",
                "filename": "The_climates_of_Earths_next_supercontinent.zip",
                "size_bytes": 511396543,
                "sha256": "81688319b972b2225c566d69a7e24a5f6a7a4dbacd753099bf5f605abbd487ba",
                "md5": "31d303136bd68c87d9f05e1e0047f849",
            }
        ],
        "data": {
            "format": "zip: NetCDF classic and 64-bit-offset files, rundecks, figures, scripts",
            "crs": "not applicable (model grid)",
            "grid_shape_rows_cols": [46, 72],
            "spatial_resolution": "4 degrees latitude x 5 degrees longitude (ROCKE-3D/Planet 1.0)",
            "longitude_convention": "-177.5 to +177.5 (cell centres)",
            "latitude_order": "south to north",
            "units": "per variable attribute; e.g. tsurf in C, prec in mm/day, snowfall in mm/day, cover fractions in %",
            "nodata": "-1e30, not declared in the file attributes",
            "temporal_coverage": (
                "One equilibrium climate mean per experiment (last 10 model years). "
                "Three experiments also have DJF and JJA means over 50 seasons. "
                "Model years are integration time, not geological time."
            ),
            # 只列本阶段用到的变量。AIJ 文件里一共有 831 个变量。
            "variables": [
                {"name": "tsurf", "file": "AIJ/*.nc", "long_name": "SURFACE AIR TEMPERATURE", "standard_name": None, "units": "C", "dimensions": ["lat", "lon"], "fill_value": None},
                {"name": "prec", "file": "AIJ/*.nc", "long_name": "PRECIPITATION", "standard_name": None, "units": "mm/day", "dimensions": ["lat", "lon"], "fill_value": None},
                {"name": "snowicefr", "file": "AIJ/*.nc", "long_name": "SNOW AND ICE COVERAGE", "standard_name": None, "units": "%", "dimensions": ["lat", "lon"], "fill_value": None},
                {"name": "zatmo", "file": "INPUT_FILES/Z72X46N_*.nc", "long_name": None, "standard_name": None, "units": None, "dimensions": ["lat", "lon"], "fill_value": None},
                {"name": "zatmocean", "file": "INPUT_FILES/Z72X46N_*.nc", "long_name": None, "standard_name": None, "units": None, "dimensions": ["lat", "lon"], "fill_value": None},
            ],
        },
        "notes": [
            "AIJ files carry a latitude coordinate from -90 to 90; the INPUT_FILES boundary files label the same grid -89 to 89.",
            "Some variables use offset or scaled units: slp is 'mb-1000', dskin is '0.1 C', heat_deg_days is 'degF days'.",
            "The archive names experiments 03 and 06 '250f' and '200f'; the paper calls the third topography set MTNS. The meaning of 'f' is not stated anywhere.",
            "The paper's 1/4 degree tectonic maps are not in the archive; only the 4x5 degree versions are.",
            "Rundecks 07 and 08 set planet_s0=1360.67 and rundeck 09 sets 1396.4 (its comment reads '1361 x 1.0260'); both agree with paper Table 1.",
            "The paper states the atmosphere is roughly year-1850 composition (285 ppmv CO2), with no aerosols and no ozone.",
        ],
    },
    {
        "dataset_id": "gplates_2.5_geodata",
        "title": "GPlates 2.5 GeoData bundle",
        "provider": "EarthByte Group / GPlates (The University of Sydney)",
        "landing_page": "https://www.earthbyte.org/gplates-2-5-software-and-data-sets/",
        "doi": "10.5281/zenodo.14194897",
        "version": "gplates_2.5.0 (published 2024-04-15, record updated 2024-11-21)",
        "citation": (
            "EarthByte (2024). GPlates 2.5 GeoData [Data set]. Zenodo. https://doi.org/10.5281/zenodo.14194897. "
            "Cite the original sources listed in the EarthByte page and the per-directory README files."
        ),
        "license": {
            "name": (
                "CC-BY Attribution 4.0 International on the Zenodo record; the EarthByte page states "
                "Creative Commons Attribution 3.0 Unported. The bundle contains no LICENSE file."
            ),
            "url": "https://creativecommons.org/licenses/by/4.0/",
            "redistribution_allowed": True,
        },
        "files": [
            {
                "url": "https://zenodo.org/records/14194897/files/gplates_2.5.0_geodata.zip?download=1",
                "filename": "gplates_2.5.0_geodata.zip",
                "size_bytes": 195216772,
                "sha256": None,
                "md5": "5fa6bb03be433ffd1a7609287c6fecb9",
            }
        ],
        "data": {
            "format": "zip: rotation files, GPlates feature collections, shapefiles, rasters, project files",
            "crs": "WGS 84 geographic for vector data",
            "spatial_resolution": "vector and raster mix",
            "temporal_coverage": (
                "Historical reconstructions. Zahirovic et al. 2022 and Muller et al. 2022 rotations contain no "
                "future (negative-age) records. Scotese PALEOMAP_PlateModel.rot contains 293 records with ages "
                "down to -250 Ma, i.e. a published trajectory 250 Myr into the future for a configuration that "
                "differs from Amasia and Aurica."
            ),
        },
        "notes": [
            "Registered for provenance only. Not used in Phase 0: the historical reconstruction test was deferred by decision (see docs/decisions).",
        ],
    },
    {
        "dataset_id": "natural_earth_110m_land",
        "title": "Natural Earth 1:110m Land",
        "provider": "Natural Earth",
        "landing_page": "https://www.naturalearthdata.com/downloads/110m-physical-vectors/",
        "doi": None,
        "version": "4.1.0 (ne_110m_land.VERSION.txt inside the archive)",
        "citation": "Natural Earth. Free vector and raster map data at 1:10m, 1:50m, and 1:110m. https://www.naturalearthdata.com/",
        "license": {
            "name": "Public domain (Natural Earth Terms of Use)",
            "url": "https://www.naturalearthdata.com/about/terms-of-use/",
            "redistribution_allowed": True,
        },
        "files": [
            {
                "url": "https://naciscdn.org/naturalearth/110m/physical/ne_110m_land.zip",
                "filename": "ne_110m_land.zip",
                "size_bytes": 69700,
                "sha256": None,
                "md5": None,
            }
        ],
        "data": {
            "format": "Esri shapefile inside zip",
            "crs": "WGS 84 geographic (GEOGCS GCS_WGS_1984 in the .prj file)",
            "spatial_resolution": "1:110m, cartographic generalisation",
            "temporal_coverage": "present-day coastlines",
        },
        "notes": [
            "A cartographic base layer, not a tectonic or elevation source.",
        ],
    },
]
