"""make_bc 转换器的回归测试。

需要论文数据包（datasets/raw/way_2021_osf_4yxnk 的 zip 已解包到
E:/Temp/edt/bc/The_climates_of_Earths_next_supercontinent/INPUT_FILES）。
数据不在时跳过（skipif），保证干净环境也能跑其余测试。

守护的回归点（2026-11-30 排障过程中踩过的坑）：
1. 转换前后面积加权陆占比守恒（±3pp；粗化误差实测 0.5~2.1pp）
2. 掩膜必须是 0/1 二值（分数掩膜让 PLASIM surflx 崩溃）
3. 地形非负且单位是位势（米×9.81；负地形触发 "negative z/z0" FPE）
4. .sra 文件是 LF 换行（Windows CRLF 会让 Fortran 读崩）
5. .sra 头行与官方 writeSRA 逐字段一致
"""

from __future__ import annotations

import numpy as np
import pytest

from science.climate_reconciliation.make_bc import (
    EXPERIMENTS,
    INPUT,
    T21_LAT_DEFAULT,
    convert,
    write_sra,
)

HAS_DATA = INPUT.exists()
pytestmark = pytest.mark.skipif(not HAS_DATA, reason=f"论文地形数据不在 {INPUT}")


@pytest.mark.parametrize("name", list(EXPERIMENTS))
def test_land_fraction_conserved(name):
    """转换前后面积加权陆占比守恒。"""
    import xarray as xr

    zfile = INPUT / EXPERIMENTS[name]
    ds = xr.open_dataset(zfile)
    lat_src = np.deg2rad(np.asarray(ds["lat"].values, dtype=float))
    fgrnd = np.asarray(ds["fgrnd"].values, dtype=float)
    ds.close()
    w = np.cos(lat_src)[:, None]
    src = float((w * fgrnd).sum() / (w.sum() * fgrnd.shape[1]))

    land_frac, _ = convert(zfile, T21_LAT_DEFAULT)
    w_t = np.cos(np.deg2rad(T21_LAT_DEFAULT))[:, None]
    tgt = float((w_t * land_frac).sum() / (w_t.sum() * land_frac.shape[1]))

    assert abs(tgt - src) < 0.03, f"{name}: 源 {src:.3f} vs 转换后 {tgt:.3f}，粗化误差超 3pp"


@pytest.mark.parametrize("name", list(EXPERIMENTS))
def test_mask_is_binary(name):
    land_frac, _ = convert(INPUT / EXPERIMENTS[name], T21_LAT_DEFAULT)
    assert set(np.unique(land_frac)).issubset({0.0, 1.0}), "掩膜必须是二值"


@pytest.mark.parametrize("name", list(EXPERIMENTS))
def test_topo_nonnegative_geopotential(name):
    land_frac, topo = convert(INPUT / EXPERIMENTS[name], T21_LAT_DEFAULT)
    assert topo.min() >= 0.0, "负地形会触发 PLASIM negative z/z0 崩溃"
    land = topo[land_frac > 0.5]
    assert land.max() > 40000.0, "陆上最高地形应达米级×9.81 的位势量级（现代珠峰带 ~4.9 万）"


def test_sra_is_lf_and_header_matches(tmp_path):
    """LF 换行 + 头行逐字段对齐官方格式。"""
    field = np.array([[0.0] * 8 + [1.0] * 56] * 32)
    out = tmp_path / "t_surf_0172.sra"
    write_sra(out, 172, field)
    raw = out.read_bytes()
    assert b"\r" not in raw, "sra 必须是 LF 换行（CRLF 让 Fortran 崩溃）"
    header = raw.split(b"\n")[0].decode("ascii")
    fields = header.split()
    assert fields == ["172", "0", "20170927", "0", "64", "32", "0", "0"]
    # 每个数据行 8 个 %9.3f = 80 字符
    data_line = raw.split(b"\n")[1].decode("ascii")
    assert len(data_line) == 80
