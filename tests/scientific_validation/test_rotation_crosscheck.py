"""自写板块旋转实现 vs pyGPlates 权威实现的交叉验证。

标准答案由 pygplates（GPL-2.0，仅用于生成测试基准，不是仓库依赖）重建导出：
tests/data/paleomap_pygplates/terrane_recon_-{50,100}Ma.json，格式
[{"plate_id": int, "coords": [[lon, lat], ...]}, ...]。生成脚本与探索记录见
E:\\Temp\\pygplates-test（临时目录）与本文件末尾的说明。

已知差异（2026-11-29 核实）：板块 812（南奥克尼岛块）和 905（开普盆地）在
pygplates 的负时间查询返回恒等——pygplates 对"一个板块对应多条旋转序列"
在负时间上的序列选择与文件显式记录不一致；本实现按文件记录计算。
两个板块都很小。除此之外 239/241 个板块在 -50 与 -100 Ma 全部顶点逐点一致。
"""

import collections
import json
import zipfile
from pathlib import Path

import numpy as np
import pytest

from science.trajectory.plates import load_rotation_model, load_terrane_polygons
from science.trajectory.rotations import lonlat_to_vector, quat_rotate

REPO = Path(__file__).resolve().parents[2]
ZIP_PATH = REPO / "datasets/raw/gplates_2.5_geodata/gplates_2.5.0_geodata.zip"
FIXTURES = REPO / "tests/data/paleomap_pygplates"

# pygplates 在负时间返回恒等的两个小板块（见模块 docstring）
KNOWN_PYGPLATES_EXCEPTIONS = {812, 905}
# 最近邻角距离容差（度）。双方对同一顶点的计算都是双精度，0.01 度已经非常宽松。
TOLERANCE_DEG = 0.01


def _angle_to_nearest_deg(target: np.ndarray, got: np.ndarray) -> np.ndarray:
    """target 里每个向量到 got 里最近向量的角距离（度）。

    注意算子顺序：arccos 是减函数，必须先对点积取 max（=最近邻），再 arccos。
    先 arccos 再 max 会取到"最远顶点"，把正确的旋转误判成失败（2026-11-29 的教训）。
    """
    dots = np.clip(target @ got.T, -1.0, 1.0)
    return np.degrees(np.arccos(dots.max(axis=1)))


@pytest.mark.parametrize("time_ma", [50, 100])
def test_rotations_match_pygplates(time_ma: int) -> None:
    with zipfile.ZipFile(ZIP_PATH) as z:
        polygons = load_terrane_polygons(z)
        model = load_rotation_model(z)

    modern: dict[int, list[tuple[float, float]]] = collections.defaultdict(list)
    for poly in polygons:
        for part in poly["parts"]:
            modern[poly["plate_id"]].extend(part)

    export = json.loads((FIXTURES / f"terrane_recon_-{time_ma}Ma.json").read_text(encoding="utf-8"))
    by_plate: dict[int, list[list]] = collections.defaultdict(list)
    for item in export:
        by_plate[item["plate_id"]].append(item["coords"])

    checked = 0
    for plate, chunks in sorted(by_plate.items()):
        if plate in KNOWN_PYGPLATES_EXCEPTIONS:
            continue
        if plate not in modern:
            continue
        target = np.array([lonlat_to_vector(lo, la) for chunk in chunks for lo, la in chunk])
        q = model.absolute(plate, -float(time_ma))
        got = np.array([quat_rotate(q, lonlat_to_vector(lo, la)) for lo, la in modern[plate]])
        d = _angle_to_nearest_deg(target, got)
        assert d.max() < TOLERANCE_DEG, (
            f"板块 {plate} 在 -{time_ma} Ma 的重建与 pygplates 不一致："
            f"最大角差 {float(d.max()):.4f}°（容差 {TOLERANCE_DEG}°）"
        )
        checked += 1

    # 交叉验证要覆盖到绝大多数板块，防止测试悄悄退化成"只测两块"。
    assert checked >= 200, f"参与交叉验证的板块只有 {checked} 个，基准数据可能不完整"
