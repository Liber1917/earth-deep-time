# 调研记录：演化过程方案要用的几个数值

- 日期：2026-11-29
- 用途：方案 `evolution-trajectory-plan.md` 里要用到的数值和它们的出处，方便评审核对
- 做事的人：团队 earth-deep-time-2d 的三名调研员。标了"已复核"的，是 team-lead 自己又读了一遍原文

每条都标明是"读到了原文"还是"二手来源"。读不到原文的，如实写着。

## 1. 板块速度的上限

**用在哪里**：给 Aurica、Amasia 编路线的时候，每一 Ma 检查一次板块的移动速度，超了就报警。

**建议的阈值**：

| 对象 | 持续超速的报警线 | 任何时刻都不能超过 |
|---|---|---|
| 载大陆的板块（大陆面积超过一半） | 10 厘米每年 | 20 厘米每年 |
| 基本是大洋的板块 | 20 厘米每年 | 没有依据，不设 |

"持续"按论文的说法是超过约 1000 万年。

**依据**：Zahirovic、Müller、Seton、Flament（2015），Tectonic speed limits from plate kinematic reconstructions，Earth and Planetary Science Letters 418 卷，40 到 52 页，DOI `10.1016/j.epsl.2015.02.037`。

摘要原文（已复核，2026-11-29，https://www.earthbyte.org/tectonic-speed-limits-from-plate-kinematic-reconstructions ）：

> plates with less than ~50% continental area can reach RMS velocities of ~20 cm/yr, while plates with more than 50% continental fraction do not exceed RMS velocities of ~10 cm/yr. Similarly, plates with large portions of continental or cratonic area with RMS velocities exceeding ~15 cm/yr for more than ~10 Myr should be considered as potential artefacts requiring further justification of plate driving forces in such scenarios.

**要注意的一点**：论文说的是"均方根速度"，也就是一段时间里的平均速度。我们检查的是每一 Ma 的瞬时速度，两者不是一回事。所以这张表是参照，不是物理上的硬上限。

**现今的速度**（背景知识）：

- 最慢的是北极洋中脊，不到 2.5 厘米每年。最快的是东太平洋海隆复活节岛那一段，超过 15 厘米每年。来源是 USGS 的科普读物《This Dynamic Earth》，属于二手。
- 载着大陆的板块：澳洲和非洲 2 到 4 厘米每年，南极洲几乎不动，碰撞以后的印度约 5 厘米每年。来源是 Kumar 等（2007），Nature 449 卷，894 到 897 页，DOI `10.1038/nature06214`。调研员读到了 PubMed 上的摘要；team-lead 没有抓到正文，没有复核。
- MORVEL 分板块的速度表，原文没有读到（出版社返回 403）。上面的数不是直接取自它。

**历史上最快的**：

- 印度在晚白垩世达到 18 到 20 厘米每年，碰撞以后降到约 5 厘米每年。来源同上是 Kumar 等（2007）。
- Zahirovic 等（2015）的全文里，印度有三次加速：132 到 124 Ma、87 到 83 Ma、68 到 52 Ma，速度 16 到 19 厘米每年。原因一般认为是留尼汪地幔柱的推动（Cande 和 Stegman，2011，Nature 475 卷，DOI `10.1038/nature10174`），或者两侧同时俯冲的拉动（Jagoutz 等，2015，Nature Geoscience 8 卷，DOI `10.1038/ngeo2418`）。
- 库拉板块相对北美约 20 厘米每年。原始数据在 Engebretson 等（1985）的书里，原文没有读到，这个数取自 Ward（1995）的转述。

**没有核实的**：Engebretson 等（1985）和 MORVEL 速度表的原文。

## 2. GPlates 数据的许可

结论和署名文字都在 `docs/data-audit-report.md` 的 3.4 节，这里不重复。

## 3. Way 等（2021）各实验的边界条件

**用在哪里**：气候对账试验（方案第 4 节第 4 步）。要把同样的条件喂给轻量的气候模型。

**怎么查到的**：存档里有 9 个实验的配置文件（`RUNDECKS/*.R`，每个 11 KB 左右）。下面标"已复核"的，是 team-lead 自己读了配置文件的原文、GISS 的数据文件和论文的接受稿。

| 参数 | 数值 | 依据 | 可信度 |
|---|---|---|---|
| 二氧化碳 CO2 | 285.2 ppmv | 配置文件写的是：`GHG=GHG.Mar2009.txt`、`l_uniform_ghg=1`、`CO2X=1.`、`master_yr=1850`，也就是取 1850 年的值。GISS 的数据文件 `CO2_OBS_1850-2005.lpl` 第一行是 "1850 285.2"。论文正文写的是 "285 ppmv CO2" | 已复核配置文件和 GISS 的数据文件。`GHG.Mar2009.txt` 本身没有拿到（GISS 上是 404） |
| 甲烷 CH4 | 0.791 ppmv，也就是 791 ppbv | `CH4_OBS_1850-2005.lpl` 第一行 "1850 0.791"。论文写的是 "0.79 ppmv CH4" | 已复核 |
| 一氧化二氮 N2O | 0.2754 ppmv，也就是 275.4 ppbv | `N2O_OBS_1850-2005.lpl` 第一行 "1850 0.2754"。论文写的是 "0.3 ppmv N2O"，是四舍五入 | 已复核 |
| 臭氧 | 关闭 | `O3X=0.`，注释 "turn of O3" | 已复核 |
| 气溶胶，含火山和沙尘 | 关闭 | `volc_yr=-1`；`od_cdncx=0.`、`cc_cdncx=0.`；实验名里有 NoAer | 已复核 |
| 太阳常数 | Aurica（01 到 03）1396.4；Amasia（04 到 06）1391.3；07 和 08 是 1360.67；09 是 1396.4。单位 W/m² | 配置文件的 `planet_s0` | 已复核 03、06、08 三个；其余是调研员读的 |
| 日长 | 24.5 小时，自转周期 88200 秒 | 配置文件的 `siderealrotationperiod` | 已复核 03、06、08 三个 |
| 土壤 | 沙和黏土各一半 | `SOIL=SOIL_SANDCLAY_SL01.ext.nc`；论文 | 已复核配置文件 |
| 地表反照率的初值 | 01 到 06 是 0.2。07 到 09 的配置文件注释写的是"全球设成 0.3" | 配置文件里的注释 | 已复核。见下面第 1 条 |
| 积分年数 | 03 是 2000 年，06 是 3000 年。取最后 10 年的平均 | 论文的表 1 和脚注 | 论文原文 |
| 大气网格 | 4°×5°，40 层 | 论文 | 论文原文 |

**三个要留意的地方**，做对账试验时要定下来：

1. 现代对照（07 到 09）的反照率。论文正文说开始时是 0.2；配置文件的注释说全球设成 0.3。注释不等于文件里的实际数值（那个 `.nc` 文件按约定没有读）。试验里要二选一，并写明。
2. 07 号实验的日长。配置文件里没有设，用的是模型的默认值 23.934 小时。论文的表 1 写的是 24.0 小时。08 号和 09 号是 24.5 小时。
3. 07 到 09 号的积分年数。论文写 2000 年，但存档的输出是第 2990 到 2999 年的平均。原因是它们从另一个实验的第 1000 年重启，再跑了约 2000 年。

**预印本和接受稿**：期刊的排版版打不开（出版社返回 403）。NASA 的 NTRS 存了一份接受稿（Accepted Manuscript, Version with final changes，2021-07-19）：https://ntrs.nasa.gov/api/citations/20210018702/downloads/MWayGGGTheClimatesAccepted.pdf.txt 。调研员把它和 ESSOAr 预印本逐条对过：温室气体的句子、表 1 的全部数字、太阳常数、反照率、取平均的年份都一样。team-lead 复核了温室气体和反照率两句。就查到的范围看，两版没有实质出入。

**做对账试验时**：温室气体用 285.2 ppmv、791 ppbv、275.4 ppbv，不要用论文里四舍五入的 0.3 ppmv。太阳常数直接用总值。

**一处更正**：方案的第一版在 F5 里写"具体数值在预印本正文里没有找到"。那是错的：数值在预印本的后半部分，审计报告 3.3 节也早就记着。写方案时只查了前半部分就下了结论。
