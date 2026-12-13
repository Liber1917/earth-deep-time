"""被大陆围住、气候模式又看不见的水面：找出来，填成陆地。只为好看，气候模拟用的地形一点不变。

大陆拼到一起以后，块与块之间会围出一些水面（2026-12-12 调研，ADR-017）。它们分两种：

- 占到了气候模式（T21，一格约 600 公里）的海洋格：模式把它们当海算了。对照试验说明它们在给周围
  陆地供水汽，填掉以后原来的陆地平均热 0.8 度、降水少 16%。这种不填。
- 整片都在模式的陆地格里（一格里陆地过半就算陆地格）：模式根本没看见它，算出来的气候本来就是
  "这里没有海"的气候。这种填成陆地，画出来的地形才和模拟用的地形对得上。

一片水面要同时满足四条才填（trapped_water）：
1. 被围住：没有宽于 300 公里的水道连通外海（enclosed_water）。
2. 模式看不见：整片都在模式的陆地格里。
3. 至少两块陆地围成的：贴着它的岸边里，有两块以上的陆地各占两成。碰到 locked_codes 里的块
   （南极洲）也不动。今天的里海、黑海、哈得孙湾只有一块陆地围着，这一条就排除了。
4. 不是今天就是这个样子的海：按围住它的陆地的旋转转回现今，没有一半以上落在"今天围着它的
   也是这几块陆地"的一片被围住的水面上。波斯湾今天就是两块陆地围着的，靠这一条保留下来。
   0 Ma（现代地图）转回现今就是原地，所以一片都不填。

名单（extra，ADR-018、ADR-019）：2026-12-13 用本地气候查了 Aurica 路线上有气候的四个时刻（250、225、200、175）。
和外海彻底断开的水面里，凡是蒸发多于降水加径流（留在那里也会干掉）的都填，哪怕只有一块陆地围着：
extra["fill"] 里的水面第 2、3、4 条都不看，模式看得见的也填（这种是 ADR-019：填了气候模式读进去的
海陆变了，那个时刻的气候要重算）。收支持平或有富余的留作水（extra["keep"]），四条都满足也不填。
名单在 scenarios/<路线>/route_seas.json，记的是每个时刻这些水面所在 1° 格中心的纬度、经度。
相邻时刻没有气候数据，照有数据那一刻的结论处理（假设，见 ADR-018）。名单里的水面碰到 locked_codes
里的块照样不填。

填出来的高程（fill_water）：先取最近的陆地的高程再抹平；然后在每个模式格里整体缩放，让填出来的
这部分自己的面积平均高程等于这一格原来陆地的平均高程。原来陆地的高程不动，所以每个模式格
陆地的平均高程和原来完全一样：气候模式读进去的地形（海陆掩膜和平均高程）不变，算过的气候照样能用。
这一格原来没有陆地时（整格都是海，ADR-019 填模式看得见的海会遇到）缩放成约 50 米的平缓陆地。

不用单独运行。build_route_frames.frame_elevation（1° 网格）和 route_fine_terrain.fine_frame
（0.1° 网格）出每一帧的时候会调用。
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage

from science.climate_reconciliation.make_bc import T21_LAT_DEFAULT, gaussian_edges

KM_PER_DEG = 111.2
MODEL_LON_STEP_DEG = 5.625
MODEL_CELLS = 2048  # 模式的 32 × 64 格
STRAIT_HALF_WIDTH_KM = 150.0  # 水道窄于 300 公里就算不通
CONTACT_SHARE = 0.2  # 一块陆地至少贴着两成的岸边，才算它围成的
MODERN_SEA_SHARE = 0.5  # 转回现今有一半以上落在同一片被围住的水面里，才拿它和今天比
RING_DEG = 0.5  # 看水面周围多少度以内的陆地
SMOOTH_DEG = 1.0  # 填出来的高程抹平的程度
NO_LAND_FILL_M = 50.0  # 整格都是海的模式格填成约 50 米的平缓陆地（0 米会被当成海）
MAX_SAMPLE = 2000  # 判断"是不是现代的海"时，每片水面最多取多少个点
SAMPLE_POOL = 400_000  # 候选水面的点太多时先抽这么多，再从里面取


def _latitudes(shape: tuple[int, int], step_deg: float) -> np.ndarray:
    """每一行像素中心的纬度（度，按行，行 0 最北）。"""
    return 90.0 - (np.arange(shape[0]) + 0.5) * step_deg


def _longitudes(shape: tuple[int, int], step_deg: float) -> np.ndarray:
    """每一列像素中心的经度（度，按列，列 0 在 -180 度那边）。"""
    return -180.0 + (np.arange(shape[1]) + 0.5) * step_deg


def _area_weights(shape: tuple[int, int], step_deg: float) -> np.ndarray:
    """每个像素的面积权重（纬度余弦，铺满每一列）。"""
    return np.cos(np.deg2rad(_latitudes(shape, step_deg)))[:, None] * np.ones((1, shape[1]))


def _dilate(field: np.ndarray, r_km: float, step_deg: float) -> np.ndarray:
    """把一个布尔场往外拓宽 r 公里。纬向和经向分开做（长方形的结构元素，东西和南北方向各 r 公里）。"""
    nlat, nlon = field.shape
    half_x = np.ceil(r_km / (KM_PER_DEG * np.cos(np.deg2rad(_latitudes(field.shape, step_deg))) * step_deg)).astype(int)
    half_x = np.clip(half_x, 1, max(1, nlon // 2))
    half_y = int(np.clip(np.ceil(r_km / (KM_PER_DEG * step_deg)), 1, max(1, nlat // 2)))
    out = np.empty(field.shape, dtype=bool)
    for half in np.unique(half_x):  # 纬向的宽度随纬度变，一样的行一起做
        rows = np.flatnonzero(half_x == half)
        out[rows] = ndimage.maximum_filter1d(field[rows], size=int(2 * half + 1), axis=1, mode="wrap")
    return ndimage.maximum_filter1d(out, size=int(2 * half_y + 1), axis=0, mode="nearest")


def _label(field: np.ndarray) -> tuple[np.ndarray, int]:
    """连通块编号（八邻），经度首尾相接：左右两边（-180 度和 +180 度是同一条经线）上挨着的块并成一块。

    scipy 的连通块不认经度环绕。第一版是先挪半个宽度再数，结果把本初子午线当成了缝，跨过 0 度经线的
    水面被切成两半（单元测试的人造地图正好在 0 度经线上分块，查出来的）。
    """
    labels, count = ndimage.label(field, structure=np.ones((3, 3)))
    if count == 0:
        return labels, count
    parent = list(range(count + 1))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    left, right = labels[:, 0], labels[:, -1]
    nlat = field.shape[0]
    for r in range(nlat):  # 同一行的左右两端，和上下相邻两行斜着挨着的
        pairs = [(left[r], right[r])]
        if r + 1 < nlat:
            pairs += [(left[r], right[r + 1]), (left[r + 1], right[r])]
        for a, b in pairs:
            if a and b and a != b:
                root_a, root_b = find(int(a)), find(int(b))
                if root_a != root_b:
                    parent[root_b] = root_a
    return np.array([find(i) for i in range(count + 1)])[labels], count


def enclosed_water(land: np.ndarray, step_deg: float, half_width_km: float = STRAIT_HALF_WIDTH_KM) -> np.ndarray:
    """被围住的水面：没有宽于 2r（默认 300 公里）的水道连通外海的水面。湖、海、大陆拼起来以后围出的水面都算。

    做法：先找"够宽的水面"（离陆地超过 r 的地方）；只把其中连成一片、最大的那一片当作外海。
    其余的水面，只要不在外海的 r 公里范围之内，就是被围住的。连通只认够宽的水面，所以窄于 2r 的
    海峡等于不通。网格粗的话阈值比 2r 宽：1° 网格上一格 111 公里，宽度只能取整，口子宽度按经度算时
    300 到 445 公里以内都封得住（随纬度变），按纬度算时 445 公里以内封得住；0.1° 网格上是 300 到 322 公里。
    （2026-12-12 用人造地图量的。）

    2026-12-12 改过两次，都是在今天的地图上拿黑海、里海、哈得孙湾检查出来的：第一版把所有够宽的
    水面都当成外海，中间很宽的海只有贴岸的窄边被算成被围住；第二版用闭运算，窄的海和湖被整个抹掉，
    查不出来。现在是上面这个做法，拿今天的地图核对过（2026-12-12）：黑海、里海、哈得孙湾、红海、波斯湾
    是 100%，地中海 99%，波罗的海 95%；墨西哥湾、加勒比海、孟加拉湾这些敞开的海不到 6%。
    """
    water = ~land
    interior = water & ~_dilate(land, half_width_km, step_deg)  # 够宽的水面
    labels, count = _label(interior)
    if count == 0:
        return np.zeros(land.shape, dtype=bool)
    sizes = np.bincount(labels.ravel())
    open_interior = labels == int(np.argmax(sizes[1:])) + 1
    return water & ~_dilate(open_interior, half_width_km, step_deg)


def model_cells(elev: np.ndarray, step_deg: float) -> tuple[np.ndarray, np.ndarray]:
    """气候模式的格子：每个像素属于 T21 的哪一格（行 × 64 + 列），以及模式里哪些格是陆地（2048 个的一维数组）。

    和 make_bc.convert_fields 是同一个规则：一个模式格里陆地（按面积）过半就是陆地格。
    """
    lat, lon = _latitudes(elev.shape, step_deg), _longitudes(elev.shape, step_deg)
    edges = gaussian_edges(T21_LAT_DEFAULT)  # 从北到南
    rows = np.array([int(np.flatnonzero((a <= edges[:-1]) & (a > edges[1:]))[0]) for a in lat])
    cols = np.floor((lon + 180.0) / MODEL_LON_STEP_DEG).astype(int) % 64
    cell = rows[:, None] * 64 + cols[None, :]
    weight = _area_weights(elev.shape, step_deg)
    land = elev > 0
    land_area = np.bincount(cell.ravel(), weights=(weight * land).ravel(), minlength=MODEL_CELLS)
    area = np.bincount(cell.ravel(), weights=weight.ravel(), minlength=MODEL_CELLS)
    return cell, land_area / np.maximum(area, 1e-12) > 0.5


def _lookup(lat: np.ndarray, lon: np.ndarray, step_deg: float, shape: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """纬度、经度（度）→ 这个网格上的行列。"""
    rows = np.clip(((90.0 - lat) / step_deg).astype(int), 0, shape[0] - 1)
    cols = ((lon + 180.0) / step_deg).astype(int) % shape[1]
    return rows, cols


def _ring_blocks(water_labels: np.ndarray, count: int, origin: np.ndarray, land: np.ndarray, step_deg: float) -> np.ndarray:
    """每一片水面周围一圈陆地各有多少格属于哪一块：返回 (片数 + 1) × 256 的表，行是水面编号，列是块编号。

    每一格陆地算给离它最近的那一片水面。
    """
    distance, (near_r, near_c) = ndimage.distance_transform_edt(water_labels == 0, return_indices=True)
    near = land & (distance <= max(1.5, RING_DEG / step_deg))  # 1 度网格上要把斜着的邻格也算进来
    pairs = water_labels[near_r, near_c][near].astype(np.int64) * 256 + np.asarray(origin[near], dtype=np.int64)
    return np.bincount(pairs, minlength=(count + 1) * 256).reshape(count + 1, 256)


def _enclosing_blocks(row: np.ndarray) -> frozenset[int]:
    """贴着两成以上岸边的那几块陆地。"""
    total = int(row.sum())
    return frozenset(int(code) for code in np.flatnonzero(row) if total > 0 and row[code] >= CONTACT_SHARE * total)


def _body_at(labels: np.ndarray, lat: float, lon: float, step_deg: float) -> int:
    """种子点（某个 1° 格中心的纬度、经度）所在的那个 1° 格里，占的地方最大的那片水面的编号；那里没有水面就返回 0。"""
    side = int(round(1.0 / step_deg))
    r0 = int(np.floor((90.0 - (lat + 0.5)) / step_deg + 1e-6))
    c0 = int(np.floor((lon - 0.5 + 180.0) / step_deg + 1e-6))
    rows = (r0 + np.arange(side)) % labels.shape[0]
    cols = (c0 + np.arange(side)) % labels.shape[1]
    found = labels[np.ix_(rows, cols)]
    found = found[found > 0]
    if found.size == 0:
        return 0
    ids, counts = np.unique(found, return_counts=True)
    return int(ids[np.argmax(counts)])


def trapped_water(elev: np.ndarray, origin: np.ndarray, back_rotators: dict[int, object], modern: np.ndarray,
                  modern_origin: np.ndarray, step_deg: float, cell_is_land: np.ndarray | None = None,
                  locked_codes: tuple[int, ...] = (), extra: dict | None = None) -> np.ndarray:
    """这一帧里要填成陆地的那几片水面（布尔掩膜）。四条规则和名单见文件开头。

    origin：这一帧里每个陆地格是哪一块搬来的（块的编号；海洋格是 0）。
    back_rotators：块的编号 → 一个函数（纬度数组、经度数组 → 转回现今以后的纬度数组、经度数组）。
    modern_origin：现今地形里每个陆地格属于哪一块（海洋格随便）。
    cell_is_land：模式里哪些格是陆地（model_cells 的第二个返回值）；不给就按这一帧自己算。
    """
    land = elev > 0
    selected = np.zeros(land.shape, dtype=bool)
    labels, count = _label(enclosed_water(land, step_deg))
    if count == 0:
        return selected
    cell, computed = model_cells(elev, step_deg)
    cell_is_land = computed if cell_is_land is None else np.asarray(cell_is_land)
    in_ocean_cell = ~cell_is_land.ravel()[cell]
    pixels = np.bincount(labels.ravel(), minlength=count + 1)
    in_ocean = np.bincount(labels.ravel(), weights=in_ocean_cell.ravel(), minlength=count + 1)
    present = np.flatnonzero(pixels > 0)  # 这一帧里所有的被围住水面
    present = present[present > 0]
    if present.size == 0:
        return selected
    forced = {_body_at(labels, float(lat), float(lon), step_deg) for lat, lon in (extra or {}).get("fill", ())}
    kept = {_body_at(labels, float(lat), float(lon), step_deg) for lat, lon in (extra or {}).get("keep", ())}
    here = set(int(k) for k in present)
    forced &= here  # 名单里的水面这一帧不在（连着外海了）就不填
    kept &= here
    candidates = [int(k) for k in present if in_ocean[k] == 0]  # 规则 2：整片都在模式的陆地格里
    todo = sorted(set(candidates) | forced)
    if not todo:
        return selected

    # 规则 3：这一帧每一片被围住的水面周围是哪几块
    enclosing = _ring_blocks(labels, count, origin, land, step_deg)
    # 规则 4：今天每一片被围住的水面周围是哪几块
    modern_land = modern > 0
    modern_labels, modern_count = _label(enclosed_water(modern_land, step_deg))
    modern_enclosing = _ring_blocks(modern_labels, modern_count, np.where(modern_land, modern_origin, 0), modern_land, step_deg)

    member = np.flatnonzero(np.isin(labels, todo).ravel())
    rng = np.random.default_rng(11)
    if member.size > SAMPLE_POOL:  # 点太多就先抽一部分，判断用不了那么多
        member = np.sort(rng.choice(member, size=SAMPLE_POOL, replace=False))
    member_labels = labels.ravel()[member]
    lon = _longitudes(land.shape, step_deg)
    locked = set(int(c) for c in locked_codes)
    for k in todo:
        touched = set(int(c) for c in np.flatnonzero(enclosing[k]).tolist())
        if k in kept or touched & locked:
            continue
        if k in forced:  # 名单里的：气候查过了，第 2、3、4 条不管（模式看得见的海也照填，这是 ADR-019 的本意）
            selected[labels == k] = True
            continue
        if in_ocean[k] != 0:
            continue  # 规则 2：占到了模式的海洋格，模式把它当海算了，不填
        blocks = _enclosing_blocks(enclosing[k])
        if len(blocks) < 2 or not blocks <= set(back_rotators):
            continue
        points = member[member_labels == k]
        if points.size > MAX_SAMPLE:
            points = np.sort(rng.choice(points, size=MAX_SAMPLE, replace=False))
        la = 90.0 - (points // land.shape[1] + 0.5) * step_deg
        lo = lon[points % land.shape[1]]
        modern_sea = False
        for code in blocks:  # 按每一块各自的旋转转回现今
            back_r, back_c = _lookup(*back_rotators[code](la, lo), step_deg, land.shape)
            landed = modern_labels[back_r, back_c]
            landed = landed[landed > 0]  # 0 是没落在任何被围住的水面里
            if landed.size < MODERN_SEA_SHARE * la.size:
                continue
            sea = int(np.bincount(landed).argmax())
            if _enclosing_blocks(modern_enclosing[sea]) == blocks:  # 今天围着这一片的也是这几块
                modern_sea = True
        if not modern_sea:
            selected[labels == k] = True
    return selected


def land_mean_by_cell(elev: np.ndarray, step_deg: float) -> np.ndarray:
    """每个模式格里陆地的面积平均高程（没有陆地的格是 0）。"""
    cell, _ = model_cells(elev, step_deg)
    weight = _area_weights(elev.shape, step_deg)
    land = elev > 0
    total = np.bincount(cell.ravel(), weights=(weight * land).ravel(), minlength=MODEL_CELLS)
    return np.bincount(cell.ravel(), weights=(weight * np.where(land, elev, 0.0)).ravel(), minlength=MODEL_CELLS) / np.maximum(total, 1e-12)


def fill_water(elev: np.ndarray, mask: np.ndarray, step_deg: float) -> np.ndarray:
    """把 mask 里的水面填成陆地，保持每个模式格里陆地的面积平均高程不变（做法见文件开头）。"""
    out = np.array(elev, dtype=float)
    flat_mask = mask.ravel()
    if not flat_mask.any():
        return out
    land = elev > 0
    cell, _ = model_cells(elev, step_deg)
    flat_cell = cell.ravel()
    weight = _area_weights(elev.shape, step_deg).ravel()
    # 先给一个平滑的高程：陆地保持原样，水面取最近的陆地的高程再抹平
    _distance, (near_r, near_c) = ndimage.distance_transform_edt(~land, return_indices=True)
    smooth = ndimage.gaussian_filter(np.where(land, elev, elev[near_r, near_c]), sigma=SMOOTH_DEG / step_deg, mode="nearest").ravel()
    land_mean = land_mean_by_cell(elev, step_deg)
    mask_area = np.bincount(flat_cell, weights=weight * flat_mask, minlength=MODEL_CELLS)
    mask_mean = (np.bincount(flat_cell, weights=weight * np.where(flat_mask, smooth, 0.0), minlength=MODEL_CELLS)
                 / np.maximum(mask_area, 1e-12))
    deviation = np.where(flat_mask, smooth - mask_mean[flat_cell], 0.0)
    largest = np.zeros(MODEL_CELLS)
    np.maximum.at(largest, flat_cell[flat_mask], np.abs(deviation[flat_mask]))
    # 缩放到最低的地方也在 1 米以上。这一格原来没有陆地（整格都是海，ADR-019 的情形）时，
    # 填成约 50 米的平缓陆地：地形管线用"高于 0 米"判断陆地，填成 0 米等于没填。
    base = np.where(land_mean >= 1.0, land_mean, NO_LAND_FILL_M)
    scale = np.clip(0.9 * (base - 1.0) / np.maximum(largest, 1e-12), 0.0, 1.0)
    out.ravel()[flat_mask] = (base[flat_cell] + scale[flat_cell] * deviation)[flat_mask]
    return out


def fill_trapped_water(elev: np.ndarray, origin: np.ndarray, back_rotators: dict[int, object], modern: np.ndarray,
                       modern_origin: np.ndarray, step_deg: float, cell_is_land: np.ndarray | None = None,
                       locked_codes: tuple[int, ...] = (), extra: dict | None = None) -> np.ndarray:
    """出一帧地形的最后一步：把被大陆围住、模式又看不见、今天又不是这个样子的水面填成陆地，再按名单加减。
    没有要填的就原样返回。"""
    mask = trapped_water(elev, origin, back_rotators, modern, modern_origin, step_deg, cell_is_land, locked_codes, extra)
    return fill_water(elev, mask, step_deg) if mask.any() else elev
