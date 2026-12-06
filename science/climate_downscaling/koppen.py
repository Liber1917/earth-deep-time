"""柯本-格佩尔（Köppen-Geiger）气候分类，按 Peel et al. (2007) 的判定规则实现。

输入是逐月气温（°C）和逐月降水（毫米/月），第 0 个月必须是 1 月
（读 ExoPlaSim 的输出要用 run_notes.read_months，它排成日历顺序）。
输出的类别编号和颜色沿用
Beck et al. (2018) 的图例（1=Af … 30=EF，见 datasets/raw/koppen_geiger_beck2018/legend.txt）。

规则（Peel et al. 2007, HESS 11:1633–1644，表 1；干旱优先判）：
- B（先判）：干旱。干旱的判法有两种，由 aridity 参数选：
  - "winter_high"：年降水小于 10×(2×年均温+c) 毫米，c 在冬半年多雨时取 28、
    夏半年多雨时取 0、其余取 14；小于阈值的一半是 BW，其余是 BS。
    原文（Peel et al. 2007，表 1 的注）是"冬半年多雨取 2×年均温，夏半年多雨取
    2×年均温+28"，也就是 "summer_high"，所以默认用它（2026-12-06 核对了原文）。
    两种写法在今天的地球上和 Beck et al. (2018) 的真实图比过（现代地球对照，2026-12-06 重做，
    模式网格上 669 个陆地格，不做偏差订正）：30 类全同 summer_high 33.8%、winter_high 32.6%；
    前两位相同 43.3% 对 42.5%；首字母相同 67.2% 对 67.7%。三项里两项是原文写法略好、一项略差，
    差距都在 1 个百分点上下，分不出高下，所以按原文用 summer_high。以前的默认值是 winter_high，
    依据是一次作废的实测（ADR-012）。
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
  两个条件都满足时（原文第 1637 页的补充规则）：夏半年降水比冬半年多记 w，否则记 s。
  2026-12-06 补上的；以前是夏干优先。原文的例子（澳大利亚昆士兰 Herberton 邮局，表 2）同时满足
  Cs 和 Cw，按补充规则是 Cwa，原文明说记成 Cs 不对。对照用的 Beck et al. (2018) 也写了同一条规则
  （"冬半年降水更多记 s，否则记 w"）。测试在 tests/unit/test_koppen_rules.py，样例取自原文表 2。
- C 的第三字母：a 最热月 ≥ 22°C；b 最热月 < 22 且 ≥10°C 的月数 ≥ 4；其余 c。
- D 的第三字母：a、b 同上；≥10°C 的月数 < 4 时，最冷月 > −38°C 配 c，否则配 d。
半年划分：原文是"ONDJFM 和 AMJJAS 两段里较暖的那六个月算夏天"，默认就按这个来
（half_year="warmer"）。2026-12-06 在今天的地球上和"按半球固定划分"（half_year="hemisphere"，
北半球 4 到 9 月、南半球顺延）比过：两种分法在 669 个陆地格里只有赤道附近 20 格不一样，
30 类全同 33.8% 对 34.1%、前两位相同 43.3% 对 43.6%、首字母相同 67.2% 对 65.8%，
分不出高下，所以按原文字面用"较暖半年"。当天早些时候的实验把"较暖半年"的真假写反了，
一度得出"按半球好得多"，复核时改正。数字见 docs/decisions/ADR-014。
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


_AMJJAS = np.array([3, 4, 5, 6, 7, 8])  # 4 到 9 月
_ONDJFM = np.array([9, 10, 11, 0, 1, 2])  # 10 到次年 3 月


def summer_half_year(tas: np.ndarray, lat_deg: np.ndarray, half_year: str) -> np.ndarray:
    """哪些月份算"夏半年"：形状 (12, 纬度数, 经度数) 的布尔数组。

    - "warmer"（默认）：Peel et al. (2007) 的原文，ONDJFM 和 AMJJAS 两段里较暖的六个月算夏天，逐格判断。
    - "hemisphere"：按半球近似的写法，北半球固定 4 到 9 月，南半球顺延 6 个月。和原文只在赤道附近不一样。
    """
    if half_year == "warmer":
        # AMJJAS 较暖的格，夏半年就是 4 到 9 月；否则是 10 到次年 3 月。
        # 2026-12-06 的第一版把真假写反了（把较凉的半年标成了夏天），当天复核时发现并改正。
        amjjas_warmer = tas[_AMJJAS].mean(axis=0) > tas[_ONDJFM].mean(axis=0)  # (纬度数, 经度数)
        return np.broadcast_to(amjjas_warmer[None] == _NH_SUMMER[:, None, None], tas.shape)
    if half_year != "hemisphere":
        raise ValueError(f"不认识的半年划分：{half_year}")
    north = np.asarray(lat_deg, dtype=float) >= 0.0
    return np.broadcast_to(_NH_SUMMER[:, None, None] == north[None, :, None], tas.shape)


def classify(
    tas_c: np.ndarray,
    pr_mm: np.ndarray,
    lat_deg: np.ndarray,
    aridity: str = "summer_high",
    half_year: str = "warmer",
) -> tuple[np.ndarray, np.ndarray]:
    """逐月气温 (12, 纬度数, 经度数) 和逐月降水（同形状，毫米/月）→ (类别编号, 类别名)。

    aridity 是干旱界线的写法，默认 "summer_high"（Peel et al. 2007 原文的写法，见文件开头）。
    half_year 是夏半年的划法，默认 "warmer"（原文字面：较暖的六个月），见 summer_half_year。

    编号沿用 Beck et al. 2018（1..30），0 表示无法归类（不应出现）。
    """
    tas = np.asarray(tas_c, dtype=float)
    pr = np.asarray(pr_mm, dtype=float)
    if tas.ndim != 3 or tas.shape[0] != 12 or tas.shape != pr.shape:
        raise ValueError(f"需要 (12, 纬度数, 经度数) 的逐月气温和降水，收到 {tas.shape} 和 {pr.shape}")
    if tas.shape[1] != len(np.asarray(lat_deg)):
        raise ValueError("纬度数组的长度和数据的纬度数对不上")

    summer = summer_half_year(tas, lat_deg, half_year)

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
        #   summer_high（原文）：夏半年多雨取 28，冬半年多雨取 0；
        #   winter_high：反过来（2026-12-05 以前误用，依据是作废的实测）。
        high = 0.0 if aridity == "summer_high" else 28.0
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
    dry_winter = p_dry_winter < p_wet_summer / 10.0
    # 两个都满足时按 Peel et al. (2007) 第 1637 页的补充规则：夏半年降水比冬半年多记 w，否则记 s。
    # 2026-12-06 以前是夏干优先。原文的例子（澳大利亚昆士兰 Herberton 邮局）明确说那种情况记 Cs 不对。
    second = np.where(dry_summer & dry_winter, np.where(p_share_summer > 0.5, "w", "s"),
                      np.where(dry_summer, "s", np.where(dry_winter, "w", "f")))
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
