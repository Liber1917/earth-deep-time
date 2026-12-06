# 精细泛大陆地图：可行路线调研

> **2026-12-05 更正（ADR-012），2026-12-06 重做。** 2026-12-05 的那一版数字作废：对照模拟的地形
> 整体偏北一格、山地被稀释，比较时模式的经度错了 177 度、月份错了两个月。现代地球对照片重算之后，
> "本地已经验证的事实"一节已经换成重做的数字，由它得出的两个做法也跟着改了（见 ADR-014）。
> 附录里的文献调研不受影响。

日期：2026-12-05。目的：回答"能不能把地形地貌和气候模拟做得更精细"，给主图（低纬泛大陆、内部沙漠、气候类型丰富）选一条可执行路线。

三份分报告原文在附录（气候、地形地貌、气候分区），每条事实后面带来源，只有一个来源的已标注。分报告是三个调研 agent 各自查的，我只读了结论，没有逐条复核；标"没查到"的就是没查到，不要当成"不存在"。

## 结论

**气候能更细，但有上限；地形没有能直接出图的工具；新山脉和具体河流只能是设定。**

1. 气候
   - 真正提高分辨率可行：ExoPlaSim 支持 T42、T85、T106 等档位（128×64、256×128、320×160 格），官方只在 T21 和 T42 上充分验证过。耗时没查到官方数字，要先实测。
   - 用地形给粗气候补细节（气温按海拔、降水看迎风背风）是这个领域的常规做法，能让图变细。但文献提醒：细节变多不等于更准。Timbrell 2025 发现把 30 角分再降到 5 角分，和花粉记录的一致性没有明显提升；Maraun 2016 指出偏差校正补不出模式本身没算出来的局地变化。
   - 常见的"变化量叠加法"要先有一份当地的高分辨率观测气候。未来大陆没有这份东西，文献里也没有先例。
   - 区域气候模式（WRF）需要全球模式提供高频三维边界，ExoPlaSim 给不了，算力也贵，在这台机器上不可行。
   - 机器学习模型（CorrDiff、StormCast、NeuralGCM、ACE）都是拿现今地球训练的，对新大陆是否可靠没有任何来源说明。推断是不可靠，显存需求也没查到。不用。
2. 地形地貌
   - 地貌演化模型 goSPL（GPL-3.0）有和板块重建耦合的先例，算过过去 1 亿年的全球古地形。没有人用到未来超大陆上；这台机器算全球 0.1° 要多久，没查到。
   - 造山带没有现成工具，要自己写。可参考的量级来自 Scotese：碰撞山脉 4000 到 10000 米，安第斯型 2000 到 4000 米，裂谷肩 1000 到 2000 米。
   - Scotese 自己的古地形图也是"现代地形按板块转过去，再手工编辑、克隆现代的类比地貌"。专业做法本身就包含人工修图。
   - 河网可以用 pyflwdir（MIT）从任意地形图推出来。
   - 高分辨率底图不受许可限制：ETOPO 2022 是 CC0，GEBCO 2025 是公有领域。
   - 只能靠设定的部分：新山脉的走向和宽度、高原、冰川和喀斯特地貌、具体某条河的路径、三角洲、生物礁、海岸细节。
3. 气候分区
   - 用柯本 30 类，在模式自己的网格上直接分，不套现代底图。偏差只做整体平移的敏感性说明，并写明"假设偏差可以搬到新大陆"。
   - Farnsworth 2023 的超大陆气候论文自己也没做降尺度，用的模式是 3.75°×2.5°。

## 推荐路线（按性价比排序）

1. 地形：沿用现有的刚体搬运路线（Aurica 终点，和论文轮廓的重合度 0.75，在论文自己的网格上评；2026-12-05 重新拟合后），把底图从 1° 换成 ETOPO 的高分辨率档，做到 0.1°（约 11 公里一格）。成本：纯计算，几分钟。
2. 气候：主图那一片用 ExoPlaSim 提高到 T85 或 T106 重跑一次，其余时间点保持 T21。先各跑 1 个模式年实测耗时再定档位。
3. 细节：在粗气候上做地形降尺度。**先在今天的地球上做同样的事，和 Beck 的真实分区图比**。在 1° 格上比：不做降尺度是首字母 65.1%、30 类全同 32.1%；先插值再补气温递减率之后到 67.7% 和 33.8%（2026-12-06 重做）。只多 2 到 3 个百分点，细节是推算的，这一点要如实说明。
4. 分类：柯本 30 类。
5. 可选的设定层：山脉（按 Scotese 的量级定高度）和河网（pyflwdir 推出后人工修）。在页面上明确标成设定。

## 本地已经验证的事实（2026-12-06 重做）

对照是 `modern_ctrl`（现今地形，和各时间点同一个模式、同一套做法），由 `science/climate_reconciliation/modern_control.py` 生成边界条件。
真实分区用 Beck et al. (2018) 的图，聚合到模式网格（669 个陆地格，按纬度加权）。
三个口径：30 类全同、前两位字母相同、首字母相同。不做偏差订正。重做之前的数字作废（见文首更正）。
日志在 `E:\Temp\edt\bc\ready\`：`validate_modern_v3.log`、`validate_modern_downscale_v3.log`。

### 柯本分类（`science/climate_downscaling/validate_modern.py`，模式网格上直接分类）

| 干旱界线写法 | 30 类全同 | 前两位字母相同 | 首字母相同 |
|---|---|---|---|
| 夏半年多雨时阈值更高（Peel et al. 2007 原文的写法，采用） | 33.8% | 43.3% | 67.2% |
| 冬半年多雨时阈值更高 | 32.6% | 42.5% | 67.7% |
| 干燥指数（Thornthwaite） | 29.6% | 38.4% | 63.0% |

- 原文核对过了（Peel et al. 2007 第 1636 页表 1 的注）："七成降水落在冬半年时阈值取 2×年均温，落在夏半年时取 2×年均温+28"。
- 原文写法和"冬半年"写法打平：原文写法两项略好、一项略差，差距 1 个百分点上下，669 个格分不出高下。按原文用"夏半年"写法。
- 夏半年怎么划：原文是"ONDJFM 和 AMJJAS 两段里较暖的六个月"。和"北半球固定 4 到 9 月、南半球顺延"相比，
  只有赤道附近 20 格不一样：全同 33.8% 对 34.1%，前两位 43.3% 对 43.6%，首字母 67.2% 对 65.8%。也分不出高下，按原文字面用。
- 同时满足"夏干"和"冬干"的地方，原文有一条补充规则：夏半年降水更多记 w，否则记 s。以前的代码没有这条，是"夏干优先"。
  补上以后现代对照有 6 格变了，重合度略升（全同 33.5% 到 33.8%，前两位 43.1% 到 43.3%）。
- 给模式整体加温 1.5 到 3.5°C：全同率在 32.7% 到 34.5% 之间，首字母相同率从 67.2% 最高升到 74.0%。模式偏冷，暖一点大类分得更准，
  细分不准。产品里不做加温订正。
- 首字母错在哪里（不加温）：669 格里错 226 格。最多的是寒温带和极地互相画错（真实是寒温带、模式画成极地 70 格；
  反过来 62 格）；其次是真实的干旱区被画成寒温带或温带（45 格）。

### 细化（`science/climate_downscaling/validate_modern_downscale.py`，把粗气候搬到 1° 网格再分类）

| 做法 | 30 类全同 | 前两位字母相同 | 首字母相同 |
|---|---|---|---|
| 不补细节（每格直接取所在粗格） | 32.1% | 40.8% | 65.1% |
| 最近邻 + 气温递减率 6.5°C/km | 33.8% | 42.3% | 66.6% |
| 最近邻 + 递减率 6.5 + 把边界抹圆 | 33.8% 到 33.9% | 42.2% 到 42.3% | 67.0% 到 67.1% |
| 先双线性插值 + 递减率 6.5°C/km（采用） | 33.8% | 43.3% | 67.7% |

- 递减率取 4.5、6.5、9.0°C/km 差别很小（全同 33.1% 到 34.1%）；降水随海拔增减 30% 也没有稳定改善。
- 细化只把重合度提高 2 到 3 个百分点。气候区的实际分辨率还是模式的约 600 公里，细节是推算的。
- 2026-12-05 的结论"先插值再分类，重合度从 67% 掉到 40%"作废：那次插值的经度错了 177 度。重做后三种补细节的做法全同率打平，
  "先插值再分类"在前两位和首字母上略好，边界是曲线，所以主图用它（ADR-014）。

### 重算后的两张候选主图（0.1°，先插值再分类）

- Aurica 路线终点 250 Ma：出现 28 种（缺 Dwb、Dwc）。热沙漠 45%、热带季风林 11%、热草原 8.5%、苔原 7%、湿润温带（热夏）5%、湿润温带（暖夏）5%。
  五大类：干旱 56%、温带 15%、热带 15%、极地 9%、寒温带 6%。
- PALEOMAP 路线 250 Ma：30 种都有。北方针叶林（Dfc）16%、热沙漠 14%、热带季风林 11%、湿润寒温带（严冬，Dfd）10%、热带雨林 9%、热草原 8%。
  五大类：寒温带 37%、干旱 23%、热带 23%、温带 11%、极地 6%。
- 两张图最小的几种只占万分之几，"出现多少种"里有水分，看五大类占比更实在。
- 成图在 `E:\Temp\edt\bc\hero\`：`v3_route_aurica_250_end_bilinear.png`、`v3_climate_250_bilinear.png`。

## 没查到的

ExoPlaSim 高分辨率的官方耗时；区域气候模式的核时数；几个机器学习模型的显存需求；goSPL 算全球 0.1° 的耗时；WorldClim 的许可；临界楔理论可直接使用的公式。

## 方法

本机没有 firecrawl 和 exa，改用联网搜索和网页读取。三个方向并行，共约 48 次搜索、26 次页面精读，其中 8 个是仓库的 LICENSE。三个调研的完成通知丢了，报告是从它们的输出记录里取出来的。

---

# 附录一：气候降尺度（调研原文）

## 调研报告：未来泛大陆气候降尺度

说明：正文用 [n] 指向文末来源；标“单一来源”的只有一处出处，标“我的推断”的不是来源事实。共 16 次搜索、精读 6 个页面，另用 GitHub 工具核对了 4 个仓库的 LICENSE。

### 1. 轻量气候模式

- **ExoPlaSim**：支持 T21/T42/T63/T85/T106/T127/T170，网格从 64×32 到 512×256（T63 192×96、T85 256×128、T106 320×160、T127 384×192）[1]。官方只在 T21、T42 充分验证，“更高分辨率很慢”[1]；T21 用 8 核可跑[3]（单一来源）。按格点数推算，T42 是 T21 的 4 倍、T85 16 倍、T170 64 倍；耗时仅一篇世界观博客称 T170 慢一到两个数量级[4]（单一来源，非官方）。对任意大陆可直接用，只是慢。
- **SPEEDY-NRSA**：纯 Python 谱模式，笔记本可跑，T42/T63/T128≈4°/2°/1°，但要给定背景态和加热，不自己算气候，不能替代 ExoPlaSim[6]。许可证没查到。
- **Isca**：理想化 GCM，论文建议 T42–T213[8]，GPL v3[7]。耗时没查到。
- **FOAM**：只写明在集群上跑[9]。FOAM、FAMOUS 的分辨率和耗时没查到。

### 2. 统计降尺度

- **delta method**：把粗网格的变化量按像元加到高分辨率现代气候上。PaleoClim 即此法，2.5 角分（约 5 km）[13][14]。
- **CHELSA**：1 km，气温用 lapse rate，降水用地形效应[10][11]；古气候版 CHELSA-TraCE21k 同为 1 km[12]。
- WorldClim、paleoCHELSA、开源 Python 包：没查到。
- 适用性：方法不挑大陆形状，但必须借一份现代高分辨率基准，未来大陆只能套现今气候（我的推断）。

### 3. 动力降尺度

- **先例**：WRF 改到 LGM 边界（换海陆掩膜和冰盖）跑 30 年切片[17]。
- **分辨率**：古气候 RCM 通常约 50 km，现代标准 10–25 km，每级嵌套不超过 3 倍[17]。T21 一格 600 km，要到 50 km 需多级嵌套。
- **计算量**：核时数没查到。综述称古气候 RCM 少见，因为算力贵，且需要全球模式输出高频三维侧边界场[17]。RegCM 深古先例没查到。

### 4. 机器学习降尺度

- **CorrDiff**：Apache-2.0[20]。训练约 5,000 A100 小时[19]；推理基准是 RTX 6000 Ada，4.1 秒/样本[21]（单一来源）；最大降尺度比 ×16[19]。
- **StormCast**：代码在同一仓库，Apache-2.0[20][22]；训练约 120 小时 × 64 张 H100[22]（单一来源）。
- **NeuralGCM**：代码 Apache-2.0，权重 CC BY-SA 4.0[24]；1.4°，比 CAM6 还粗[25]（单一来源）。
- **ACE**：Apache-2.0[26]；是约 100 km 全球模式的仿真器[27]（单一来源）。
- 四个模型的最低显存和 RTX 3070 可行性全部没查到。
- **换大陆**：四个仓库都没明说；README 只说自定义域落在训练区内才建议微调[19]。我的推断：训练集全是现今地球，预训练权重对新大陆属分布外；从头训需要粗-细配对数据，而未来大陆没有；NeuralGCM 保留动力核心，依赖较弱，但不保证可靠。

### 5. 没查到的和不确定的

ExoPlaSim 官方耗时；PlaSim、ExoPlaSim、FOAM、FAMOUS 的许可证；WorldClim、paleoCHELSA；RCM 核时数与单机 20 核可行性；ML 模型显存；ACE 输入要求；StormCast 权重条款；“新大陆可靠性”全部是推断。

### 来源

1. exoplasim package — ExoPlaSim documentation — https://exoplasim.readthedocs.io/en/stable/source/exoplasim.html
2. Common Spectral Model Grid Resolutions | Climate Data Guide — https://climatedataguide.ucar.edu/climate-tools/common-spectral-model-grid-resolutions
3. ExoPlaSim README (GitHub) — https://github.com/alphaparrot/ExoPlaSim/blob/master/README.md
4. An Apple Pie From Scratch, Part VI Supplement: Climate（非官方博客）— https://worldbuildingpasta.blogspot.com/2021/11/an-apple-pie-from-scratch-part-vi.html
5. ExoPlaSim: Extending the Planet Simulator for Exoplanets (arXiv) — https://arxiv.org/pdf/2107.07685
6. A Simplified-Physics Atmosphere General Circulation Model for Idealized Climate Dynamics Studies (BAMS 2025) — https://journals.ametsoc.org/view/journals/bams/106/10/BAMS-D-24-0196.1.xml
7. ExeClim/Isca LICENSE — https://github.com/ExeClim/Isca/blob/main/LICENSE
8. Isca, v1.0 (GMD 2018) — https://gmd.copernicus.org/articles/11/843/2018
9. FOAM: The Fast Ocean Atmosphere Model (ANL) — https://www.mcs.anl.gov/research/projects/foam
10. Climatologies at high resolution for the earth's land surface areas (CHELSA, Scientific Data 2017) — https://www.nature.com/articles/sdata2017122
11. CHELSA high-resolution land surface temperature and precipitation | Climate Data Guide — https://climatedataguide.ucar.edu/climate-data/chelsa-high-resolution-land-surface-temperature-and-precipitation
12. CHELSA-TraCE21k (Climate of the Past 2023) — https://cp.copernicus.org/articles/19/439/2023
13. PaleoClim, high spatial resolution paleoclimate surfaces for global land areas (Scientific Data 2018) — https://www.nature.com/articles/sdata2018254
14. Methods – PaleoClim.org — http://www.paleoclim.org/methods
15. Statistical Downscaling (Delta Method) CMIP3 Data (CCAFS) — https://ccafs-climate.org/statistical_downscaling_delta
16. Estimating pros and cons of statistical downscaling based on EQM bias (Scientific Reports 2025) — https://www.nature.com/articles/s41598-024-84527-5
17. Perspectives of regional paleoclimate modeling (Ludwig et al. 2018) — https://pmc.ncbi.nlm.nih.gov/articles/PMC7379996/
18. CorrDiff README (NVIDIA/physicsnemo) — https://github.com/NVIDIA/physicsnemo/blob/main/examples/weather/corrdiff/README.md
19. NVIDIA/physicsnemo LICENSE.txt — https://github.com/NVIDIA/physicsnemo/blob/main/LICENSE.txt
20. Residual Diffusion Modeling for Km-scale Atmospheric Downscaling (arXiv 2309.15214v3) — https://arxiv.org/html/2309.15214v3
21. Regional High-Resolution Weather Models using Generative Diffusion (StormCast, NVIDIA PhysicsNeMo docs) — https://docs.nvidia.com/physicsnemo/26.08/physicsnemo/examples/weather/stormcast/README.html
22. neuralgcm/neuralgcm (GitHub) — https://github.com/neuralgcm/neuralgcm
23. Fast, accurate climate modeling with NeuralGCM (Google Research blog) — https://research.google/blog/fast-accurate-climate-modeling-with-neuralgcm
24. ai2cm/ace (GitHub) — https://github.com/ai2cm/ace
25. ACE: A fast, skillful learned global atmospheric model for climate prediction (Climate Change AI) — https://www.climatechange.ai/papers/neurips2023/14

更正编号：正文 [n] 与上面的来源列表一一对应，其中 [18]–[25] 对应 CorrDiff 到 ACE 的条目（列表共 25 条，正文中 [19] 为 CorrDiff README、[20] 为 physicsnemo LICENSE、[21] 为 arXiv、[22] 为 StormCast 文档、[24] 为 NeuralGCM、[25] 为 Google 博客、[26] 为 ACE、[27] 为 ACE 论文）。

---

# 附录二：地形地貌（调研原文）

## 未来泛大陆地图：地形地貌方向调研报告

调研范围：16 次搜索，精读 10 个页面（含 4 个 LICENSE）。

### 一、地貌演化 / 景观模型

| 工具 | 许可证 | 能力 | 接在刚体超大陆后面的可行性 |
|---|---|---|---|
| goSPL | GPL-3.0（仓库 LICENSE） | MPI 并行、非结构网格；河流下切 + 蠕滑 + 沉积 | **有 pyGPlates 耦合先例**：gospl-global-workflows 把 pygplates 列为依赖，用 plateInputs 从板块重建提取节点位移和构造抬升作输入；Salles 2023 用它算过去 1 亿年全球古地形，分辨率"down to 10 km"（单一来源） |
| Badlands | GPL-3.0（LICENSE） | TIN 网格、并行、沉积地层 | 可用，但无板块耦合先例 |
| Fastscape | BSD（README）；底层 fastscapelib 为 GPL-3.0 | 流域尺度组件库 | 偏小区域 |
| Landlab | MIT（README） | 2D 网格组件库，无并行 | 偏流域尺度教学 |

- 20 核几小时算完全球 0.1°（约 650 万格）的耗时数据：**没查到**。
- 把 LEM 用到“未来超大陆”：**没查到任何先例**。

### 二、造山带生成

- 临界楔理论文献存在（Dahlen 等），但本次只读到摘要，**没拿到可直接抄的公式**。
- Airy 均衡：MIT、Alberta 教学讲义有公式（地表抬升 h 需地壳根部加厚 r，由密度差决定）；西藏均高 5000 m、地壳 82 km（各为单一来源）。
- Scotese 表 2 的取值：碰撞山脉 4000–10000 m，安第斯型 2000–4000 m，裂谷肩 1000–2000 m；作者自承“最高山脉高度可能高估”。
- 结论：没有现成小工具，需自写（Airy 均衡 + 会聚量分配）。

### 三、PaleoDEMs 与合成地形

- Scotese & Wright 2018 方法：现代 6 弧分地形按板块模型旋转回古位置，然后**手工灰度编辑**（256 级映射 ±10000 m，垂直 40 m），依据岩相古地理，用“克隆”现代类比地貌（如把东非裂谷地形克隆到原南大西洋）；洋深按 Stein & Stein 1992 年龄–深度关系反推。
- 公开 1°（“欢迎自由使用”）；0.1° 需索取；0.5° 计划中。
- 独立“合成地形生成器”：**没查到**；GCM 文献只用“合成/理想化大陆配置”（Baum 2022、Chen 2025）。

### 四、河流与水系工具

- pyflwdir：MIT（LICENSE）；纯 Python + numba；D8 流向、填洼、Strahler、子流域、HAND、IHU 升尺度。
- pysheds、RichDEM、LSDTopoTools：均 GPL-3.0（仓库/PyPI 标注）。
- 内流盆地：填洼到溢流点后洼地自然终止；内流区约占陆地 20%（Prusevich 2024，单一来源）。
- 全球基准测试：**没查到**。0.1°（650 万格）没问题；30 弧秒（9.3 亿格）64 GB 内存可行，耗时未查到。

### 五、高分辨率底图

- ETOPO 2022：**CC0-1.0**（NCEI 元数据）；15/30/60 弧秒，Ice Surface 与 Bedrock 两版；体积**没查到**。
- GEBCO 2025：**public domain**（Terms of Use）；15 弧秒，43200×86400；全球 NetCDF 7.5 GB，TID 4 GB。BODC 页面显示已有 GEBCO_2026。

### 六、只能靠美术设定、无法模拟的部分

1. 碰撞带新山脉的走向、宽度、峰脊形态（LEM 只响应抬升场，不产生造山）
2. 高原
3. 冰川、喀斯特、风蚀地貌
4. 具体河流路径（依赖 GCM 降雨）
5. 三角洲、生物礁、海岸线细节

### 来源

- goSPL GitHub — https://github.com/Geodels/gospl
- gospl-global-workflows — https://github.com/Geodels/gospl-global-workflows
- goSPL 文档 — https://gospl.readthedocs.io/en/latest/
- Salles 2023, Science — https://www.science.org/doi/10.1126/science.add2541
- sci.news 报道（10 km）— https://www.sci.news/othersciences/geoscience/earths-landscape-model-11711.html
- Badlands LICENSE — https://raw.githubusercontent.com/badlands-model/badlands/master/LICENSE
- pyBadlands（EarthByte）— https://www.earthbyte.org/pybadlands-a-framework-to-simulate-sediment-transport-landscape-dynamics-and-basin-stratigraphic-evolution-through-space-and-time
- Fastscape GitHub — https://github.com/fastscape-lem/fastscape
- fastscapelib GitHub — https://github.com/fastscape-lem/fastscapelib
- Landlab GitHub — https://github.com/landlab/landlab
- 临界楔（ADS 摘要）— https://ui.adsabs.harvard.edu/abs/1993JGR....9816239P/abstract
- Airy 均衡讲义（MIT）— https://web.mit.edu/12.001/Archive2010/Lab%205/Lab5c_isostasy_handout.pdf
- Airy 均衡讲义（Alberta）— https://sites.ualberta.ca/~unsworth/UA-classes/210/notes210/B/210B6-2008.pdf
- Scotese & Wright 2018 PaleoDEM 报告 — https://www.earthbyte.org/webdav/ftp/Data_Collections/Scotese_Wright_2018_PaleoDEM/Scotese_Wright2018_PALEOMAP_PaleoDEMs.pdf
- Baum et al. 2022 — https://par.nsf.gov/servlets/purl/10373887
- Chen et al. 2025, Sci. Adv. — https://www.science.org/doi/10.1126/sciadv.adu8589
- pyflwdir GitHub — https://github.com/Deltares/pyflwdir
- pyflwdir LICENSE — https://raw.githubusercontent.com/Deltares/pyflwdir/main/LICENSE
- pysheds GitHub — https://github.com/pysheds/pysheds
- RichDEM PyPI — https://pypi.org/project/richdem
- LSDTopoTools2 GitHub — https://github.com/LSDtopotools/LSDTopoTools2
- Prusevich 2024（内流盆地）— https://pmc.ncbi.nlm.nih.gov/articles/PMC10781961
- ETOPO 2022 产品页 — https://www.ncei.noaa.gov/products/etopo-global-relief-model
- ETOPO 2022 元数据（CC0）— https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ngdc.mgg.dem:etopo_2022
- ETOPO 2022 论文（ESSD）— https://essd.copernicus.org/articles/17/1835/2025
- GEBCO 2025 Grid — https://www.gebco.net/data-products-gridded-bathymetry-data/gebco2025-grid
- GEBCO Terms of Use — https://www.gebco.net/data-products/gridded-bathymetry/terms-of-use
- GEBCO_2025 BODC（提及 2026 版）— https://www.bodc.ac.uk/data/published_data_library/catalogue/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29

---

# 附录三：气候分区（调研原文）

## 气候分区调研报告

正文用 [n] 指向文末来源；标“单一来源”的只见到摘要或转述，没读全文。

### 1. Köppen-Geiger

- Peel 2007 的 B 界线是“降水—年均温”公式，不用 P/PET：MAP<10×P_threshold 为 B；P_threshold=2×MAT（≥70% 降水在冬半年）、2×MAT+28（≥70% 在夏半年）、否则 2×MAT+14；MAP<5×P_threshold 为 W，否则 S。C/D 以最冷月 0°C 分界，共 30 型 [1]。按公式推算，偏冷 0.7–2.7°C 会把干旱阈值压低 14–54 mm/yr，干旱区偏大。
- Beck 2018 沿用该判据，自己不插值：用 WorldClim V1/V2、CHELSA V1.2、CHPclim V1 在 1 km 上做 12 图集合取众数并给置信度，台站准确率 80.0%（Peel 图 70.9%）[2]。底图插值各异，如 CHELSA 是对 ERA-Interim 的统计降尺度加递减率 [19]（单一来源）。
- 实现：Beck 2023 代码 Python 3.10、GPL v3.0 [3]；Beck 2018 的 MATLAB KoppenGeiger.m 许可证没查到 [2]；kgcpy（Python）与 kgc（R）只是按经纬度查现成图 [4]；koppenpasta 专读 ExoPlaSim 输出出图，许可证没查到 [5]。维护中的 R 分类包没查到。

### 2. Holdridge

- 输入三项：年降水（对数）、biotemperature（<0°C 与 >30°C 按 0 计的年均温）、PET/年降水比；IIASA 版 38 带，对寒带海洋性和寒旱气候适用差 [6]。
- 开源：HoldridgeLifeZoneMap（GitHub，1 km，数据 CC BY 4.0，论文未正式发表）[7]；koppenpasta [5]。该预印本称传统 PET 近似在热带外误差达数倍 [7]（单一来源）。

### 3. 先例

- 深时：Zhang 2016 的 paleo-Köppen 只用 MAT、WMMT、MAP [8]；Yu 2023 用于晚白垩世 [9]；Mendeley 有 252 Ma 至今每 5 Ma 的 Paleo-Köppen [10]。它们的分辨率和有无偏差校正：没查到。
- LGM：Yoo & Rohli 2016 做 LGM/中全新世 Köppen 图 [12]（单一来源）；Beyer 2020a 用 delta 法配 CRU 做 0.5° 最近 12 万年气候与植被 [13]。
- 超大陆：Farnsworth 2023 用 HadCM3LB 3.75°×2.5°，没用 Köppen，直接用热应力指标和 TRIFFID 沙漠比例；未做偏差校正和降尺度 [14]。

### 4. 偏差校正

- Beck 2018 称 anomaly 法“去掉模式平均偏差，是影响评估常用方法”，但承认空间偏差使异常与观测基线地理上不一致 [2]；Beck 2023 直接称“偏差校正” [3]。
- 批评：Maraun 2016 指出 delta 法只是“用模式变化量改观测”，前提是偏差不随时间变；偏差校正“不能弥补模式根本性错误”，补不出未解析的局地变化 [15]。Beyer 2020b 评估古气候偏差校正，delta 法总体最准但时空差异大 [13]。
- 把现代对照偏差搬到另一块大陆：没查到文献支持。

### 5. 降尺度

- Beck 2018/2023 把模式异常双线性重采样后叠加到 1 km 观测气候 [2][3]；paleoClim 用 tensioned spline 把 delta 从 2.5° 放大到 2.5′，基线用 CHELSA [17]。高频细节全来自现代观测。
- Timbrell 2025：30′ 再降到 5′ 与花粉记录的一致性无显著提升 [13]。
- 不靠现代观测的：CHELSA-TraCE21k 用地形驱动算法降到 1 km [13][18]（单一来源）；区域模式动力降尺度因算力在古气候里少用 [13]。给从未观测的新大陆做 delta 降尺度：没查到先例，逻辑上也无基线。

**结论**：用 Peel/Beck 判据的 Köppen-Geiger 在 ExoPlaSim 原网格上直接分类，不套现代底图、不做 delta 降尺度；偏差只做整体温度平移的敏感性区间并写明“假设偏差可迁移到新大陆”，Holdridge 因 PET 近似不可靠只作辅助。

### 来源

1. Peel et al. 2007, Updated world map of the Köppen-Geiger climate classification, HESS — https://hess.copernicus.org/articles/11/1633/2007 （全文镜像 https://d-nb.info/1149782803/34）
2. Beck et al. 2018, Present and future Köppen-Geiger maps at 1-km, Sci Data — https://www.nature.com/articles/sdata2018214
3. Beck et al. 2023, High-resolution (1 km) Köppen-Geiger maps 1901–2099 (CMIP6), Sci Data — https://www.nature.com/articles/s41597-023-02549-6
4. GitHub cwru-sdle/kgcpy — https://github.com/cwru-sdle/kgc-py ；R 包 kgc — https://cran.r-project.org/web/packages/kgc/index.html
5. GitHub hersfeldtn/koppenpasta — https://github.com/hersfeldtn/koppenpasta
6. Wikipedia, Holdridge life zones — https://en.wikipedia.org/wiki/Holdridge_life_zones
7. Enikolopov, High resolution implementation of the Holdridge Life Zone system, figshare — https://figshare.com/articles/dataset/High_resolution_implementation_of_the_Holdridge_Life_Zone_system_with_transitional_zones_and_altitudinal_belts/28236242 ；代码 https://github.com/armenenikolopov/HoldridgeLifeZoneMap
8. Zhang et al. 2016, A new paleoclimate classification for deep time, PPP — https://www.sciencedirect.com/science/article/abs/pii/S0031018215007117
9. Yu et al. 2023, Climate paleogeography knowledge graph and deep time paleoclimate classifications, Geoscience Frontiers — https://www.sciencedirect.com/science/article/pii/S1674987122001037
10. Yu, Lunt, Zhang et al., Paleo-Köppen climate zone reconstructions from 252 Ma to present, Mendeley Data — https://data.mendeley.com/datasets/wzmpm3njwf/1
11. Beck 2018 代码与数据页 — https://www.gloh2o.org/koppen
12. Yoo & Rohli 2016, Global distribution of Köppen–Geiger climate types during the LGM, Mid-Holocene, and present, PPP（仅见于 [3] 参考文献）— https://doi.org/10.1016/j.palaeo.2015.12.010
13. Timbrell et al. 2025, More is not always better: delta-downscaling…, Climate of the Past — https://cp.copernicus.org/articles/21/1185/2025 （其中转述 Beyer et al. 2020a Sci Data 与 2020b Clim Past）
14. Farnsworth et al. 2023, Climate extremes likely to drive land mammal extinction during next supercontinent assembly, Nat Geosci — https://www.nature.com/articles/s41561-023-01259-3 ；模拟列表 https://www.paleo.bristol.ac.uk/ummodel/scripts/papers/Farnsworth_PU_etal_2023.html
15. Maraun 2016, Bias Correcting Climate Change Simulations – a Critical Review — https://link.springer.com/article/10.1007/s40641-016-0050-x
16. Beyer et al. 2020, An empirical evaluation of bias correction methods for palaeoclimate simulations — https://cp.copernicus.org/preprints/cp-2019-11/cp-2019-11-manuscript-version4.pdf
17. Brown et al. 2018, PaleoClim, Sci Data — https://www.nature.com/articles/sdata2018254 ；http://www.paleoclim.org
18. Karger et al. 2023, CHELSA-TraCE21k, Climate of the Past — https://cp.copernicus.org/articles/19/439/2023/ （正文读取失败）
19. UCAR Climate Data Guide, CHELSA — https://climatedataguide.ucar.edu/climate-data/chelsa-high-resolution-land-surface-temperature-and-precipitation

未读正文、仅搜索摘要的补充线索：Hanberry 2023（LGM/中全新世气候分类对比）https://research.fs.usda.gov/treesearch/66468 ；Burga et al. 2023（白垩纪 Bayesian paleo-Köppen）https://ui.adsabs.harvard.edu/abs/2023PPP...61311373B/abstract ；Beck 2023 代码库 https://github.com/hylken/Koppen-Geiger_maps 。
