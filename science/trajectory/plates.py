"""解析 GPlates 的旋转文件和 GPML 多边形，把地表任意点挂到板块上。

已核实的数据事实（2026-11-29，探索脚本在 E:\\Temp\\edt\\paleomap\\）：
- 旋转文件 1491 条记录，258 个运动板块，链条全部能追溯到 000（地幔参考框），最深 13 层。
- 一条记录的格式：运动板块 时刻 极点纬度 极点经度 角度 固定板块 !!注释。
- PALEOMAP_TerranePolygons.gpmlz：471 个多边形（505 个部件），241 个板块，
  连大洋板块（901=太平洋）都有轮廓；陆地 1° 格覆盖 96.1%，两极没有覆盖（回填处理）。
- GPML 的 posList 坐标是"纬度 经度"成对出现（用几内亚高原实测核实：第一点 11.12, -17.55）。
- 有未来（负年龄）记录的板块 256 个，其中 234 个只有 -250 一条：0 到 -250 之间按
  有限旋转的球面插值补（匀角速度假设，页面假设清单里要写）。
"""

from __future__ import annotations

import collections
import gzip
import math
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from science.trajectory.rotations import (
    Quat,
    quat_about_pivot,
    quat_compose,
    quat_slerp,
)

GPML_SUBDIR = "GeoData/FeatureCollections/AltPlateReconstructions/Scotese_PALEOMAP_GlobalPlateModel/"
ROT_MEMBER = GPML_SUBDIR + "PALEOMAP_PlateModel.rot"
TERRANE_MEMBER = GPML_SUBDIR + "PALEOMAP_TerranePolygons.gpmlz"


# ---------- 旋转文件 ----------


@dataclass
class _PairStages:
    """同一个（运动板块, 固定板块）对在各时刻的相对旋转。"""

    fixed: int
    times: list[float] = field(default_factory=list)
    quats: list[Quat] = field(default_factory=list)


class RotationModel:
    """GPlates 旋转文件：把 (运动板块, 时刻) 映到"相对 000 参考框"的绝对有限旋转。"""

    def __init__(self) -> None:
        self._pairs: dict[int, list[_PairStages]] = {}

    def add_record(self, moving: int, fixed: int, time_ma: float, lat: float, lon: float, angle: float) -> None:
        pairs = self._pairs.setdefault(moving, [])
        for ps in pairs:
            if ps.fixed == fixed:
                ps.times.append(time_ma)
                ps.quats.append(quat_about_pivot(lat, lon, angle))
                return
        ps = _PairStages(fixed=fixed)
        ps.times.append(time_ma)
        ps.quats.append(quat_about_pivot(lat, lon, angle))
        pairs.append(ps)

    def finalize(self) -> RotationModel:
        for pairs in self._pairs.values():
            for ps in pairs:
                order = sorted(range(len(ps.times)), key=lambda i: ps.times[i])
                ps.times = [ps.times[i] for i in order]
                ps.quats = [ps.quats[i] for i in order]
        return self

    def absolute(self, moving: int, time_ma: float) -> Quat:
        """板块在时刻 time_ma 相对 000 的绝对有限旋转（把该时刻的位置映回现今）。

        板块 0 就是参考框本身，恒等。
        """
        if moving == 0:
            return np.array([1.0, 0.0, 0.0, 0.0])
        return self._absolute(moving, time_ma, visited=frozenset())

    def _absolute(self, moving: int, time_ma: float, visited: frozenset[int]) -> Quat:
        if moving in visited:
            raise ValueError(f"旋转链出现环：{sorted(visited | {moving})}")
        pairs = self._pairs.get(moving)
        if not pairs:
            raise ValueError(f"板块 {moving} 在旋转文件里没有任何记录")
        ps = self._pick_pair(pairs, time_ma)
        rel = self._interpolate(ps, time_ma)
        if ps.fixed == 0:
            return rel
        parent = self._absolute(ps.fixed, time_ma, visited | {moving})
        # 先把板块相对固定板块转回固定板块的框架，再按固定板块的绝对旋转回到参考框。
        return quat_compose(parent, rel)

    def _pick_pair(self, pairs: list[_PairStages], time_ma: float) -> _PairStages:
        """选一个时间范围罩得住 time_ma 的（运动, 固定）对；都不罩就取最近的记录。"""
        best: _PairStages | None = None
        best_distance = math.inf
        for ps in pairs:
            if len(ps.times) < 2:
                continue
            if ps.times[0] <= time_ma <= ps.times[-1]:
                return ps
            d = min(abs(ps.times[0] - time_ma), abs(ps.times[-1] - time_ma))
            if d < best_distance:
                best, best_distance = ps, d
        if best is not None:
            return best
        single = [ps for ps in pairs if len(ps.times) == 1]
        if single:
            return single[0]
        raise ValueError("没有可用的旋转对")

    @staticmethod
    def _interpolate(ps: _PairStages, time_ma: float) -> Quat:
        times = ps.times
        # 精确落在记录点上：直接返回（避免边界处跳变，2026-11-29 速度检查抓到过）。
        for i, t in enumerate(times):
            if t == time_ma:
                return ps.quats[i]
        if time_ma < times[0]:
            # 比最老记录还老：外推策略是"保持最老记录的旋转不变"（不发明记录外的运动）。
            # 我们的时间范围 [0, -250] 一般不会走到这一步。
            return ps.quats[0]
        if time_ma > times[-1]:
            # 比最新记录还新：同理保持最新记录的旋转不变。
            return ps.quats[-1]
        for i in range(len(times) - 1):
            t1, t2 = times[i], times[i + 1]
            if t1 <= time_ma <= t2:
                span = t2 - t1
                fraction = 0.0 if span == 0 else (time_ma - t1) / span
                return quat_slerp(ps.quats[i], ps.quats[i + 1], fraction)
        raise ValueError(f"时刻 {time_ma} 不在记录范围内")

    def plates(self) -> list[int]:
        return sorted(self._pairs)


def load_rotation_model(archive: zipfile.ZipFile | str) -> RotationModel:
    """从 GPlates GeoData 压缩包（或已解压的 .rot 路径）读旋转模型。"""
    if isinstance(archive, zipfile.ZipFile):
        raw = archive.read(ROT_MEMBER).decode("latin-1")
    else:
        path = Path(archive)
        raw = path.read_text(encoding="latin-1")
    model = RotationModel()
    for line in raw.splitlines():
        data = line.split("!!", 1)[0]
        p = data.split()
        if len(p) < 6:
            continue
        try:
            moving, t, lat, lon, ang, fixed = (
                int(p[0]),
                float(p[1]),
                float(p[2]),
                float(p[3]),
                float(p[4]),
                int(p[5]),
            )
        except ValueError:
            continue
        model.add_record(moving, fixed, t, lat, lon, ang)
    return model.finalize()


# ---------- GPML 多边形 ----------


def _strip_tag(tag: str) -> str:
    return tag.split("}")[-1]


def load_terrane_polygons(archive: zipfile.ZipFile | str) -> list[dict]:
    """读 TerranePolygons.gpmlz。返回 [{plate_id, parts}]，parts 是部件（每个部件是环的列表，第一个是外环）。"""
    if isinstance(archive, zipfile.ZipFile):
        raw = archive.read(TERRANE_MEMBER)
    else:
        raw = Path(archive).read_bytes()
    try:
        text = gzip.decompress(raw)
    except OSError:
        text = raw
    root = ET.fromstring(text)
    out: list[dict] = []
    for feat in (e for e in root.iter() if _strip_tag(e.tag) == "featureMember"):
        for child in feat:
            plate_id = None
            parts: list[list[tuple[float, float]]] = []
            for e in child.iter():
                tag = _strip_tag(e.tag)
                if tag == "reconstructionPlateId":
                    for x in e.iter():
                        if _strip_tag(x.tag) == "value" and x.text and x.text.strip().lstrip("-").isdigit():
                            plate_id = int(x.text.strip())
                elif tag == "posList" and e.text:
                    nums = [float(v) for v in e.text.split()]
                    # GPML 的 posList 是"纬度 经度"成对出现（几内亚高原实测核实），存成 (lon, lat)。
                    pts = [(nums[i + 1], nums[i]) for i in range(0, len(nums) - 1, 2)]
                    if len(pts) >= 4:
                        parts.append(pts)
            if plate_id is not None and parts:
                out.append({"plate_id": plate_id, "parts": parts})
    return out


class PlatePolygons:
    """多边形集合：查一个点在哪个板块上。

    跨 180 度经线的环在构建时就把负经度平移到 [0, 360)，查询时也把负经度平移过去再比。
    重叠时取外环面积最小的（更细的那块）。内环（洞）单独登记，命中洞算没有覆盖。
    """

    def __init__(self, polygons: list[dict]) -> None:
        # (plate_id, bbox_area, lo0, lo1, la0, la1, shifted_ring)
        # 本数据（PALEOMAP_TerranePolygons）每个 posList 就是一个独立环，没有内外环嵌套。
        self._outer: list[tuple[int, float, float, float, float, float, list[tuple[float, float]]]] = []
        self._holes: list[tuple[float, float, float, float, float, list[tuple[float, float]]]] = []
        for poly in polygons:
            plate = poly["plate_id"]
            for ring in poly["parts"]:
                lons = [p[0] for p in ring]
                shift = max(lons) - min(lons) > 180.0
                shifted = [(lo + 360.0 if lo < 0.0 else lo, la) for lo, la in ring] if shift else ring
                lons = [p[0] for p in shifted]
                lats = [p[1] for p in shifted]
                lo0, lo1, la0, la1 = min(lons), max(lons), min(lats), max(lats)
                area = (lo1 - lo0) * (la1 - la0)
                self._outer.append((plate, area, lo0, lo1, la0, la1, shifted))

    @staticmethod
    def _prepare(lon: float, ring: list[tuple[float, float]], shifted: bool) -> tuple[float, list[tuple[float, float]]]:
        if shifted and lon < 0.0:
            return lon + 360.0, ring
        return lon, ring

    def plate_at(self, lon: float, lat: float) -> int | None:
        best_plate: int | None = None
        best_area = math.inf
        for plate, area, lo0, lo1, la0, la1, ring in self._outer:
            if not (la0 <= lat <= la1):
                continue
            tl, r = self._prepare(lon, ring, lo0 > 180.0 or (lo1 > 180.0 and lo0 < 0.0))
            if not (lo0 <= tl <= lo1):
                continue
            if _point_in_ring(tl, lat, r) and area < best_area:
                best_plate, best_area = plate, area
        for area, lo0, lo1, la0, la1, ring in self._holes:
            if not (la0 <= lat <= la1):
                continue
            tl, r = self._prepare(lon, ring, lo0 > 180.0 or (lo1 > 180.0 and lo0 < 0.0))
            if not (lo0 <= tl <= lo1):
                continue
            if _point_in_ring(tl, lat, r):
                return None
        return best_plate


def _point_in_ring(lon: float, lat: float, ring: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > lat) != (yj > lat):
            t = (lat - yi) / (yj - yi)
            if xj + t * (xi - xj) > lon:
                inside = not inside
        j = i
    return inside


# ---------- 查表网格 ----------


class PlateLookupGrid:
    """把"点在哪个板块"预计算成网格：逐帧查询就是一次下标访问。

    两极没有多边形覆盖（数据事实），用最近的已覆盖格回填（逐圈扩散，多数投票）。
    """

    def __init__(self, width: int, height: int, plate_ids: list[list[int | None]]) -> None:
        self.width = width
        self.height = height
        self.grid = plate_ids

    @classmethod
    def build(cls, polygons: PlatePolygons, width: int, height: int, fill: bool = True) -> PlateLookupGrid:
        """fill=False 时保留 None（未覆盖格），由调用方自行回填。"""
        grid: list[list[int | None]] = [[None] * width for _ in range(height)]
        for row in range(height):
            lat = 90.0 - (row + 0.5) * 180.0 / height
            for col in range(width):
                lon = -180.0 + (col + 0.5) * 360.0 / width
                grid[row][col] = polygons.plate_at(lon, lat)
        if fill:
            _fill_uncovered(grid)
        return cls(width, height, grid)

    def plate_at_cell(self, row: int, col: int) -> int:
        v = self.grid[row][col % self.width]
        if v is None:
            raise ValueError(f"网格 ({row}, {col}) 没有板块归属（回填后不应发生）")
        return v

    def covered_fraction(self) -> float:
        total = self.width * self.height
        covered = sum(1 for row in self.grid for v in row if v is not None)
        return covered / total


def _fill_uncovered(grid: list[list[int | None]]) -> None:
    """没有板块归属的格，取最近的已覆盖格（按行列距离，经度环绕）。原地修改。"""
    height = len(grid)
    width = len(grid[0])
    for _pass in range(max(height, width)):
        pending = [(r, c) for r in range(height) for c in range(width) if grid[r][c] is None]
        if not pending:
            return
        updates: dict[tuple[int, int], int] = {}
        for r, c in pending:
            neighbours = []
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue
                    rr = r + dr
                    cc = (c + dc) % width
                    if 0 <= rr < height and grid[rr][cc] is not None:
                        neighbours.append(grid[rr][cc])
            if neighbours:
                updates[(r, c)] = collections.Counter(neighbours).most_common(1)[0][0]
        if not updates:
            return
        for (r, c), v in updates.items():
            grid[r][c] = v
