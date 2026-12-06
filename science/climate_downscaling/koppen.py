"""柯本-格佩尔（Köppen-Geiger）气候分类，按 Peel et al. (2007) 的判定规则实现。

输入是逐月气温（°C）和逐月降水（毫米/月），第 0 个月必须是 1 月
（读 ExoPlaSim 的输出要用 run_notes.read_months，它排成日历顺序）。
输出的类别编号和颜色沿用
Beck et al. (2018) 的图例（1=Af … 30=EF，见 datasets/raw/koppen_geiger_beck2018/legend.txt）。

规则（Peel et al. 2007, HESS 11:1633–1644，表 1；干旱优先判）：
- B（先判）：干旱。干旱的判法有两种，由 aridity 参数选：
  - "winter_high"：年降水小于 10×(2×年均温+c) 毫米，c 在冬半年多雨时取 28、
    夏半年多雨时取 0、其余取 14；小于阈值的一半是 BW，其余是 BS。
    "summer_high" 把 0 和 28 对调。两者的差别只在 c 和雨季的对应关系上，
    而这一点没有核实清楚：调研员读 Peel et al. (2007) 原文得到的是 summer_high
    那种。2026-12-05 曾在今天的地球上和 Beck 的真实图比出 winter_high 更吻合
    （59.8% 对 55.3%），但那次比较三处都错了（对照地形偏北一格、经度错了 177 度、
    月份错了两个月），数字作废。现代地球对照片重跑后要重比，再定用哪一种。
  - "thornthwaite"：干燥指数 年降水/年潜在蒸散 < 0.5，潜在蒸散用 Thornthwaite 法
    从月均温和纬度算。小于 0.2 是 BW，其余是 BS。
  年均温 ≥ 18°C 配 h，否则配 k。
  排在最前面是因为每个月都超过 18°C 的沙漠（撒哈拉南部）如果先按温度判会变成热带。
- A：不属于 B，最冷月 ≥ 18°C。Af 最干月 ≥ 60 mm；Aw 最干月 < 60 且 ≥ 100 − 年降水/25；其余 Am。
- C：不属于 B、A，最热月 > 10°C，最冷月 > 0°C。
- D：不属于 B、A，最热月 > 10°C，最冷月 ≤ 0°C。
- E：最热月 ≤ 10°C；> 0°C 是 ET，否则 EF。
- C、D 的第二字母：s 是夏半年最干月 < 冬半年最湿月/3 且 < 40 mm；
  w 是冬半年最干月 < 夏半年最湿月/10；其余 f。
- C 的第三字母：a 最热月 ≥ 22°C；b 最热月 < 22 且 ≥10°C 的月数 ≥ 4；其余 c。
- D 的第三字母：a、b 同上；≥10°C 的月数 < 4 时，最冷月 > −38°C 配 c，否则配 d。
半年划分按半球：北半球夏半年是 4 到 9 月，南半球顺延 6 个月。
"""

from __future__ import annotations

import numpy as np

# (编号, 类别名, 颜色) —— 与 Beck et al. 2018 图例逐一对应
CLASSES = [
    (1, "Af", (0, 0, 255)), (2, "Am", (0, 120, 255)), (3, "Aw", (70, 170, 250)),
    (4, "BWh", (255, 0, 0)), (5, "BWk", (255, 150, 150)), (6, "BSh", (245, 165, 0)),
    (7, "BSk", (255, 220, 100)), (8, "Csa", (255, 255, 0)), (9, "Csb", (200, 200, 0)),
    (10, "Csc", (150, 150, 0)), (11, "Cwa", (150, 255, 150)), (12, "Cwb", (100, 200, 100)),
    (13, "Cwc", (50, 150, 50)), (14, "Cfa", (200, 255, 80)), (15, "Cfb", (100, 255, 80)),
    (16, "Cfc", (50, 200, 0)), (17, "Dsa", (255, 0, 255)), (18, "Dsb", (200, 0, 200)),
    (19, "Dsc", (150, 50, 150)), (20, "Dsd", (150, 100, 150)), (21, "Dwa", (170, 175, 255)),
    (22, "Dwb", (90, 120, 220)), (23, "Dwc", (75, 80, 180)), (24, "Dwd", (50, 0, 135)),
    (25, "Dfa", (0, 255, 255)), (26, "Dfb", (55, 200, 255)), (27, "Dfc", (0, 125, 125)),
    (28, "Dfd", (0, 70, 95)), (29, "ET", (178, 178, 178)), (30, "EF", (102, 102, 102)),
]
CODE_OF = {name: code for code, name, _ in CLASSES}
NAME_OF = {code: name for code, name, _ in CLASSES}

# 30 类的中文名，给网页图例用。写法是"大白话的叫法"，不是教科书译名；括号里是第三字母的意思：
# 热夏 = 最热月 22 度以上，暖夏 = 最热月不到 22 度但至少 4 个月在 10 度以上，凉夏 = 10 度以上的月不到 4 个，
# 严冬 = 最冷月低于零下 38 度。
NAME_ZH = {
    "Af": "热带雨林", "Am": "热带季风林", "Aw": "热带稀树草原",
    "BWh": "热沙漠", "BWk": "冷沙漠", "BSh": "热草原", "BSk": "冷草原",
    "Csa": "地中海式（热夏）", "Csb": "地中海式（暖夏）", "Csc": "地中海式（凉夏）",
    "Cwa": "冬干温带（热夏）", "Cwb": "冬干温带（暖夏）", "Cwc": "冬干温带（凉夏）",
    "Cfa": "湿润温带（热夏）", "Cfb": "湿润温带（暖夏）", "Cfc": "湿润温带（凉夏）",
    "Dsa": "夏干寒温带（热夏）", "Dsb": "夏干寒温带（暖夏）", "Dsc": "夏干寒温带（凉夏）", "Dsd": "夏干寒温带（凉夏，严冬）",
    "Dwa": "冬干寒温带（热夏）", "Dwb": "冬干寒温带（暖夏）", "Dwc": "冬干寒温带（凉夏）", "Dwd": "冬干寒温带（凉夏，严冬）",
    "Dfa": "湿润寒温带（热夏）", "Dfb": "湿润寒温带（暖夏）", "Dfc": "湿润寒温带（凉夏）", "Dfd": "湿润寒温带（凉夏，严冬）",
    "ET": "苔原", "EF": "冰原",
}
GROUP_ZH = {"A": "热带", "B": "干旱", "C": "温带", "D": "寒温带", "E": "极地"}


def legend_zh() -> list[dict]:
    """网页图例用的 30 项：编号、颜色、中文名（前面带类别字母，例如 "BWh 热沙漠"）。按编号排序。"""
    return [{"value": code, "color": list(color), "name_zh": f"{name} {NAME_ZH[name]}"}
            for code, name, color in CLASSES]

# 按 1..30 取色的查表（下标 0 留给海洋，深蓝）
PALETTE = np.array([(8, 29, 88)] + [color for _, _, color in CLASSES], dtype=np.uint8)

_NH_SUMMER = np.array([0, 0, 0, 1, 1, 1, 1, 1, 1, 0, 0, 0], dtype=bool)  # 4 到 9 月


def daylight_hours(lat_deg: np.ndarray) -> np.ndarray:
    """各纬度、各月的平均日照小时数（按月中日算），形状 (12, 纬度数)。"""
    doy = np.array([15, 46, 74, 105, 135, 166, 196, 227, 258, 288, 319, 349], dtype=float)
    decl = 0.409 * np.sin(2.0 * np.pi * (doy - 81.0) / 365.0)  # (12,)
    phi = np.deg2rad(np.asarray(lat_deg, dtype=float))  # (纬度数,)
    x = np.clip(-np.tan(phi)[None, :] * np.tan(decl)[:, None], -1.0, 1.0)
    ws = np.arccos(x)  # 日落时角
    return 24.0 * ws / np.pi


def thornthwaite_pet(tas_c: np.ndarray, lat_deg: np.ndarray) -> np.ndarray:
    """Thornthwaite 月潜在蒸散（毫米/月，按 30 天的月），输入月均温（°C）。"""
    pos = np.maximum(tas_c, 0.0)
    heat_index = (np.where(pos > 0.0, (pos / 5.0) ** 1.514, 0.0)).sum(axis=0)  # 年热量指数
    a = 6.75e-7 * heat_index**3 - 7.71e-5 * heat_index**2 + 1.792e-2 * heat_index + 0.49239
    with np.errstate(divide="ignore", invalid="ignore"):
        base = 1.6 * (10.0 * pos / heat_index[None]) ** a[None]
    high = -415.85 + 32.24 * pos - 0.43 * pos**2  # Willmott 对高温月的修正
    pet = np.where(pos > 26.5, high, np.where(pos > 0.0, base, 0.0))
    pet = np.nan_to_num(pet, nan=0.0, posinf=0.0, neginf=0.0)
    # 日照订正：小时数按 12 小时日照、30 天的月定义
    pet *= (daylight_hours(lat_deg) / 12.0)[..., None]
    return np.maximum(pet, 0.0)


def classify(
    tas_c: np.ndarray,
    pr_mm: np.ndarray,
    lat_deg: np.ndarray,
    aridity: str = "winter_high",
) -> tuple[np.ndarray, np.ndarray]:
    """逐月气温 (12, 纬度数, 经度数) 和逐月降水（同形状，毫米/月）→ (类别编号, 类别名)。

    编号沿用 Beck et al. 2018（1..30），0 表示无法归类（不应出现）。
    """
    tas = np.asarray(tas_c, dtype=float)
    pr = np.asarray(pr_mm, dtype=float)
    if tas.ndim != 3 or tas.shape[0] != 12 or tas.shape != pr.shape:
        raise ValueError(f"需要 (12, 纬度数, 经度数) 的逐月气温和降水，收到 {tas.shape} 和 {pr.shape}")
    if tas.shape[1] != len(np.asarray(lat_deg)):
        raise ValueError("纬度数组的长度和数据的纬度数对不上")

    north = np.asarray(lat_deg, dtype=float) >= 0.0
    summer = np.broadcast_to(_NH_SUMMER[:, None, None] == north[None, :, None], tas.shape)

    t_hot = tas.max(axis=0)
    t_cold = tas.min(axis=0)
    t_ann = tas.mean(axis=0)
    mon10 = (tas >= 10.0).sum(axis=0)
    p_ann = pr.sum(axis=0)
    p_dry = pr.min(axis=0)
    p_dry_summer = np.where(summer, pr, np.inf).min(axis=0)
    p_dry_winter = np.where(~summer, pr, np.inf).min(axis=0)
    p_wet_summer = np.where(summer, pr, -np.inf).max(axis=0)
    p_wet_winter = np.where(~summer, pr, -np.inf).max(axis=0)
    p_share_summer = np.where(summer, pr, 0.0).sum(axis=0) / np.maximum(p_ann, 1e-9)

    # 第一位：B（干旱优先判）。必须排在 A 前面：撒哈拉南部那种每个月都超过 18°C 的
    # 地方，如果先判 A 就会被判成热带，沙漠就消失了。2026-12-05 手工样例抓到。
    if aridity in ("summer_high", "winter_high"):
        # Peel et al. (2007)：年降水 < 10×(2×年均温 + c) 毫米为 B，小于一半为 BW。
        # 公式里降水单位是厘米，要先乘 10 换成毫米。2026-12-05 之前漏了乘 10，
        # 干旱阈值被缩小了十倍。
        # c 看"哪个半年占七成以上"：
        #   summer_high：夏半年多雨取 28，冬半年多雨取 0（调研员读 Peel 原文得到的）；
        #   winter_high：反过来。
        # 2026-12-05 那次"今天地球上 winter_high 更吻合"的实测作废（比较时经度、月份、
        # 地形都错了），等现代地球对照片重跑后重比。
        high = 28.0 if aridity == "winter_high" else 0.0
        extra = np.where(p_share_summer <= 0.3, high, np.where(p_share_summer >= 0.7, 28.0 - high, 14.0))
        thresh = 10.0 * (2.0 * t_ann + extra)
        bw = p_ann < thresh / 2.0
        bs = ~bw & (p_ann < thresh)
    elif aridity == "thornthwaite":
        pet_ann = thornthwaite_pet(tas, np.asarray(lat_deg, dtype=float)).sum(axis=0)
        aridity_index = p_ann / np.maximum(pet_ann, 1e-9)
        bw = aridity_index < 0.2
        bs = ~bw & (aridity_index < 0.5)
    else:
        raise ValueError(f"不认识的干旱判法：{aridity}")
    is_b = bw | bs

    # 第一位：A
    is_a = ~is_b & (t_cold >= 18.0)
    af = is_a & (p_dry >= 60.0)
    aw = is_a & ~af & (p_dry >= 100.0 - p_ann / 25.0)
    am = is_a & ~af & ~aw

    # 第一位：C、D、E
    rest = ~is_b & ~is_a
    is_c = rest & (t_hot > 10.0) & (t_cold > 0.0)
    is_d = rest & (t_hot > 10.0) & (t_cold <= 0.0)
    is_et = rest & (t_hot <= 10.0) & (t_hot > 0.0)
    is_ef = rest & (t_hot <= 10.0) & (t_hot <= 0.0)

    dry_summer = (p_dry_summer < p_wet_winter / 3.0) & (p_dry_summer < 40.0)
    dry_winter = ~dry_summer & (p_dry_winter < p_wet_summer / 10.0)
    second = np.where(dry_summer, "s", np.where(dry_winter, "w", "f"))
    third_c = np.where(t_hot >= 22.0, "a", np.where(mon10 >= 4, "b", "c"))
    third_d = np.where(t_hot >= 22.0, "a", np.where(mon10 >= 4, "b", np.where(t_cold > -38.0, "c", "d")))

    name = np.full(t_hot.shape, "", dtype="<U3")
    name[af] = "Af"
    name[am] = "Am"
    name[aw] = "Aw"
    hot = t_ann >= 18.0
    name[bw & hot] = "BWh"
    name[bw & ~hot] = "BWk"
    name[bs & hot] = "BSh"
    name[bs & ~hot] = "BSk"
    name[is_et] = "ET"
    name[is_ef] = "EF"
    name[is_c] = np.char.add("C", np.char.add(second[is_c], third_c[is_c]))
    name[is_d] = np.char.add("D", np.char.add(second[is_d], third_d[is_d]))

    codes = np.zeros(t_hot.shape, dtype=np.uint8)
    for cname, ccode in CODE_OF.items():
        codes[name == cname] = ccode
    return codes, name


def render(codes: np.ndarray) -> np.ndarray:
    """类别编号 → RGBA 贴图（0 为海洋色）。"""
    rgba = np.zeros(codes.shape + (4,), dtype=np.uint8)
    rgba[..., :3] = PALETTE[codes]
    rgba[..., 3] = 255
    return rgba
