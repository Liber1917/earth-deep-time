# 数据审计报告（Phase 0）

- 日期：2026-11-28
- 审计人：agent
- 对应规格：`docs/handoff/IMPLEMENTATION_SPEC.md` 第 3 节和第 11 节的 Phase 0
- 状态：已完成。四个数据源已下载、校验、登记。有一项没有执行（历史重建测试），见第 6 节。

## 1. 结论

1. **四个数据源已下载并登记。** 共约 1.1 GB。提供方给了校验值的都对上了。
2. **未来的气候只有一个"端点"。** 端点指超大陆成型之后的平衡状态，是一张静态的画面。Amasia 的端点在 200 Ma，Aurica 的端点在 250 Ma。中间时段没有任何数据，也不去补（ADR-005）。
3. **每个情景有三版地形，气候差很多。** 平原版、平均高度版、带山版。以 Amasia 的全球平均地表气温为例：19.5 °C、16.9 °C、20.2 °C。
4. **GPlates 的数据包里有一条通到未来 250 Ma 的大陆位置表。** 它和 Amasia、Aurica 都不同。交接规格以为这个包里只有历史数据。按决定只记录、不采用（ADR-003）。
5. **论文里精细的未来地形不在存档里。** 存档只有 4°×5° 的粗网格版本。

## 2. 环境

| 项目 | 情况 |
|---|---|
| 仓库 | `E:\Reverie Studio\彼岸\设定\未来地球\earth-deep-time`（新建，分支 master） |
| Python | 3.14.2（系统自带，没有科学计算的库）；项目用 uv 另建了 3.12 环境 |
| 关键库 | rasterio 1.5.2（GDAL 3.12.2）、xarray 2026.9.0、numpy 2.5.5、scipy 1.18.1 |
| Node | 22.16，npm 11.4.1 |
| 磁盘 | 审计时（2026-11-28）：C 盘 6.7 GB，E 盘 42 GB，D 盘 161 GB 可用。2026-11-29 00:32 复查：C 盘 46 GB，E 盘 212 GB，D 盘 254 GB。E 盘一晚上变化很大，用之前现量 |
| 网络 | 走代理。所有数据源都能访问 |

## 3. 数据源

### 3.1 汇总

| 数据集 | 版本 | 大小（字节） | sha256 | 许可 | 本阶段的用途 |
|---|---|---|---|---|---|
| ETOPO 2022 60 秒地面网格（GeoTIFF） | ETOPO_2022_v1 | 465,969,062 | `9d27d4b8…5a7fd08e` | NOAA：私用、学术、商用都免费，需署名 | 现今地形 |
| Way et al. (2021) 存档（OSF 4yxnk） | 2021-06-16 的版本 | 511,396,543 | `81688319…bbd487ba` | CC BY 4.0 | 未来地形的端点、气候的端点 |
| GPlates 2.5 GeoData | gplates_2.5.0 | 195,216,772 | `387a912c…0c8051b` | Zenodo 标 CC BY 4.0，EarthByte 网页写 CC BY 3.0 | 只登记来源，没有使用 |
| Natural Earth 1:110m 陆地 | 4.1.0 | 69,700 | `1926c621…d2a3de` | 公共领域 | 现今海岸线 |

完整的哈希和来源信息在 `datasets/manifests/*.yaml`。

### 3.2 ETOPO 2022

- 落地页：https://www.ncei.noaa.gov/products/etopo-global-relief-model
- DOI：`10.25921/fd45-gt74`
- 用户指南：`1.2 ETOPO 2022 User Guide`（2022 年 10 月 13 日修订）
- 引用：NOAA National Centers for Environmental Information. 2022: ETOPO 2022 15 Arc-Second Global Relief Model.

| 项目 | 实际情况 |
|---|---|
| 格式 | GeoTIFF，1 个波段，float32 |
| 网格 | 10800 行 × 21600 列，每格 60 角秒 |
| 水平坐标 | WGS 84 经纬度（EPSG:4326） |
| 高程基准 | 相对 EGM2008 大地水准面，单位米。可以近似当成平均海平面 |
| 缺失值 | -99999。用户指南说数据里没有这个值，实测也是 0 格 |
| 范围 | -10752.1 米到 8157.4 米 |
| 方向 | 第 0 行在北纬 90 度，第 0 列在西经 180 度 |
| 闭合 | 第一列在西经 180 度，没有东经 180 度那一列。贴图时要把第一列复制到末尾 |

核对过的地点：最高点在 28.0°N、86.9°E（珠峰一带）。降采样后陆地占全球 29.10%。

注意：60 秒网格是 NOAA 从 15 秒网格降采样来的。同一产品另有 NetCDF-4 版本，内容相同。

### 3.3 Way et al. (2021) 的存档

- 论文：Way, M. J., Davies, H. S., Duarte, J. C., & Green, J. A. M. (2021). The Climates of Earth's Next Supercontinent: Effects of Tectonics, Rotation Rate, and Insolation. *Geochemistry, Geophysics, Geosystems*, 22(8). DOI `10.1029/2021GC009983`
- 数据：OSF 项目 `4yxnk`，DOI `10.17605/OSF.IO/4YXNK`。唯一贡献者 Michael Way。项目许可 CC BY 4.0。
- 论文全文：从 NASA NTRS（记录 20210018702）取得。那份文件其实是 ESSOAr 预印本（DOI `10.1002/essoar.10507331.1`，CC BY 4.0），不是接受稿。出版商页面上正式版的许可声明没有读到。

**压缩包里有什么**（187 个文件，解压后约 1.08 GiB）：

| 目录 | 文件数 | 大小 | 内容 | 本阶段 |
|---|---|---|---|---|
| `AIJ/` | 15 | 84 MB | 格点上的气候平均。每年平均 9 个文件；另有 3 个实验各有冬季、夏季平均 | 使用 |
| `ACC/` | 11 | 435 MB | 模式原始累积量。144 个"打包"的变量，要用 ModelE 的比例和分母才能解码 | 没有使用 |
| `AGC/` | 9 | 6 MB | 纬向平均的环流诊断，228 个变量 | 没有使用 |
| `RSF/` | 9 | 614 MB | 模式重启文件 | 没有使用 |
| `INPUT_FILES/` | 57 | 15 MB | 边界条件：地形、海陆分布、海洋初态等 | 使用地形文件 |
| `RUNDECKS/` | 9 | 0.1 MB | 9 个实验的配置文件 | 用来说明实验身份 |
| `FIGS/` | 76 | 8 MB | 论文的图和绘图脚本 | 没有使用 |

**9 个实验。** 对应关系是核对出来的：用存档的 `tsurf` 按格点面积加权求全球平均，9 个实验都和论文表 1 对得上。

| # | 存档里的名字 | 论文表 1 的行 | 地形 | 太阳常数 W/m² | 一天的小时数 | 论文 Tc °C | 重算 °C |
|---|---|---|---|---|---|---|---|
| 01 | F_AURICA_RAND_CTRL_01 | Aurica CTRL | 平原 | 1396.4 | 24.5 | 20.5 | 20.53 |
| 02 | F_AURICA_RAND_PD_01 | Aurica PD | 平均高度 | 1396.4 | 24.5 | 20.6 | 20.58 |
| 03 | F_AURICA_250f_01 | Aurica MTNS | 带山（推断） | 1396.4 | 24.5 | 20.6 | 20.56 |
| 04 | F_AMASIA_RAND_CTRL_04 | Amasia CTRL | 平原 | 1391.3 | 24.5 | 19.5 | 19.48 |
| 05 | F_AMASIA_RAND_PD4_02 | Amasia PD | 平均高度 | 1391.3 | 24.5 | 16.9 | 16.88 |
| 06 | F_AMASIA_200f_01 | Amasia MTNS | 带山（推断） | 1391.3 | 24.5 | 20.2 | 20.19 |
| 07 | F_Earth_NoAer_NoO3b | Earth #1 | 现今地形 | 1360.67 | 默认 | 13.5 | 13.50 |
| 08 | F_Earth_NoAer_NoO3_Rotb | Earth #2 | 现今地形 | 1360.67 | 24.5 | 13.3 | 13.28 |
| 09 | F_Earth_NoAer_NoO3_Rot_Insb | Earth #3 | 现今地形 | 1396.4 | 24.5 | 17.7 | 17.66 |

说明：
- 第 03、06 号的地形一栏写"带山（推断）"。依据有两条：它们的地形文件最高处是 6981 米和 6231 米；论文说带山版有 2000 到 7000 米的山。文件名里的 f 是什么意思，没有任何地方说明。见 ADR-004。
- 论文的 PD 指地形高度接近现今，不是现今的大陆布局。
- Tc 是论文表 1 的全球平均地表气温（最后 10 个模式年的平均）。

**三版地形**（面积加权的平均值，单位米）：

| 版本 | Aurica 最高 | Aurica 平均 | Amasia 最高 | Amasia 平均 |
|---|---|---|---|---|
| 平原（CTRL） | 46 | 37 | 1943 | 38 |
| 平均高度（PD） | 858 | 676 | 3930 | 718 |
| 带山（250f / 200f） | 6981 | 787 | 6231 | 520 |

Amasia 的平原版最高到 1943 米，因为那两个实验的地形里加了按积雪推出来的冰盖（论文第 6 页）。

**大陆在哪里**（占该情景陆地面积的比例）：

| 情景 | 北半球 | 南北纬 30 度以内 | 陆地占全球 |
|---|---|---|---|
| Aurica（250 Ma） | 60.4% | 66.9% | 25.2% |
| Amasia（200 Ma） | 86.9% | 14.8% | 24.8% |
| 现今地球（ETOPO，降采样后） | — | — | 29.1% |

**导出成贴图的变量**（都在 AIJ 文件里，单位直接抄自文件属性）：

| 变量 | 文件里的说明 | 单位 | 中文 |
|---|---|---|---|
| `tsurf` | SURFACE AIR TEMPERATURE | C | 地表气温 |
| `prec` | PRECIPITATION | mm/day | 降水 |
| `snowicefr` | SNOW AND ICE COVERAGE | % | 雪冰覆盖 |
| `zatmocean`（在地形文件里） | 没有写 | 没有写 | 陆地是地面高度，海洋是海底深度 |

AIJ 里还有 800 多个变量。常用的有：`tgrnd`（地面温度，C）、`TMINC` / `TMAXC`（日最低、最高气温，C）、`prec_mc`（对流降水，mm/day）、`snowfall`（降雪，mm/day）、`snowdp`（雪深，mm H2O）、`oicefr`（海冰覆盖，%）、`landicefr`（陆冰比例，%）、`evap`（蒸发，mm/day）、`sst`（海表温度，C）、`pcldt`（总云量，%）。

**读取时要注意的地方**（见 ADR-006）：

- **纬度有两种写法。** 边界条件文件里的 `lat` 是 -89、-86、-82 … 86、89，这是格点中心。输出文件 AIJ 里的 `lat` 写成 -90、-86 … 90 的均匀数列，不是格点中心。纬度带两头各 2 度宽，中间 44 条各 4 度宽。这个划分用文件自带的格点面积核对过：9 个文件的最大相对误差是 9.8×10⁻⁶，反推出的地球半径是 6371.00 千米。
- **缺失值没有声明。** 值是 -1e30。陆地上的海表温度、海洋上的部分变量都是这个值。
- **单位有偏移和缩放。** 海平面气压 `slp` 的单位是 `mb-1000`。`dskin` 是 `0.1 C`。`heat_deg_days` 是 `degF days`。
- **经度** 每格 5 度，中心在 -177.5 到 177.5。纬度从南到北排列。

**论文写明的情景假设**：

- 气候模式是 ROCKE-3D/Planet 1.0。大气 40 层，海洋 13 层，海陆完全耦合。
- 大气接近 1850 年的组成：CO2 285 ppmv，N2O 0.3 ppmv，CH4 0.79 ppmv。没有气溶胶，没有臭氧。2026-11-29 补：这些是论文里四舍五入的数。配置文件指向 1850 年的精确值：CO2 285.2 ppmv，N2O 0.2754 ppmv，CH4 0.791 ppmv。全部边界条件见 `docs/science/research-notes-2026-11-29.md` 第 3 节。
- 一天 24.5 小时。依据是潮汐耗散的模拟。
- 太阳常数：Amasia 1391.3，Aurica 1396.4。光谱不变。
- 地形原始分辨率是 1/4 度，降采样到 4°×5° 给模式用。
- 土壤一半黏土一半砂。初始含 40 厘米水。地面反照率开始是 0.2。
- 没有动力冰盖模式。没有碳循环，CO2 固定。作者称这是"探索性工作"。

### 3.4 GPlates 2.5 GeoData

- 落地页：https://www.earthbyte.org/gplates-2-5-software-and-data-sets/
- Zenodo：https://zenodo.org/records/14194897 ，DOI `10.5281/zenodo.14194897`。2024-04-15 发布。
- 包里 396 个文件，解压后约 517 MiB。没有 LICENSE 文件。
- 许可：Zenodo 记录标 CC BY 4.0。EarthByte 网页写的是 CC BY 3.0 Unported。两处不一致。**2026-11-29 查清，按 CC BY 4.0 执行**，见下面"许可"。

三个板块模型的时间范围（"板块模型"指记录各块大陆怎么转动的一张表）：

| 模型 | 记录数 | 年龄范围（百万年） | 未来记录 |
|---|---|---|---|
| Zahirovic et al. 2022 | 37,364 | 0 到 3000 | 0 条 |
| Müller et al. 2022 | 5,958 | 0 到 1140 | 0 条 |
| Scotese PALEOMAP | 1,491 | -250 到 1100 | **293 条** |

- 前两个模型里少数大于 1000 的年龄值是什么含义，没有核实。
- PALEOMAP 模型里，256 个板块在 -250 Ma 处都有记录，注释写的来源是 Scotese (1982)。对应的大陆格局和 Amasia、Aurica 都不同，说明文件没有给它命名。
- 本阶段只登记，没有使用。见 ADR-003。

**许可（2026-11-29 查清）**

把包里的数据加工以后（比如把板块多边形按旋转文件重建到未来某个时间、画成贴图），放到公开的网站上，是允许的。条件是署名，并标注做过修改。

- 分发记录：Zenodo 记录 14194897，DOI `10.5281/zenodo.14194897`。许可原文是 "Creative Commons Attribution 4.0 International"。本地这个包的 md5 是 `5fa6bb03be433ffd1a7609287c6fecb9`，和 Zenodo 记录的一样。这两项 agent 用 DataCite 的元数据和本地计算亲手核对过。
- EarthByte 网页的原文是："Data by the EarthByte Group is licensed under a Creative Commons Attribution 3.0 Unported License. Please cite the references listed on this page when using GPlates 2.5 data sets." 上面"3.0"的出处就是这一句。两个版本都只要求署名，义务相同。Zenodo 是这个包实际分发的地方，所以按 4.0 执行，同时记下 3.0 的说法。
- PALEOMAP：EarthByte 的介绍页和 Scotese 的网站上都没有使用条款。包里两处 PALEOMAP 的 README 只要求引用：Scotese, C.R., 2016. PALEOMAP PaleoAtlas for GPlates and the PaleoData Plotter Program, PALEOMAP Project。
- GPL 管的是 GPlates 软件本身，不管数据。GPL v2 第 0 条的原文："The act of running the Program is not restricted, and the output from the Program is covered only if its content constitutes a work based on the Program (independent of having been made by running the Program)." 用 GPlates 或 pyGPlates 加工出来的数据产物里不含程序代码。**"不受 GPL 影响"是根据这一条做的推断。** GNU 的 FAQ 在本机读不到，没有找到官方的原话。
- 残留的不确定：PALEOMAP 未来时段的板块模型，权利在 Scotese 个人。正式的许可链是 EarthByte 把整个包以 CC BY 4.0 存进 Zenodo，再加上 README 的引用要求。风险低。

建议的署名：

- 英文：Plate reconstruction data: GPlates 2.5 GeoData (EarthByte, Zenodo, DOI 10.5281/zenodo.14194897, CC BY 4.0); PALEOMAP Global Plate Model: Scotese, C.R., 2016, PALEOMAP PaleoAtlas for GPlates, PALEOMAP Project. Maps derived for this project and marked as modified, CC BY 4.0.
- 中文：板块重建数据：GPlates 2.5 GeoData（EarthByte，Zenodo，DOI 10.5281/zenodo.14194897，CC BY 4.0）；板块模型来源：Scotese, C.R., 2016，PALEOMAP PaleoAtlas for GPlates，PALEOMAP Project。本站的地图由上述数据加工，有修改，按 CC BY 4.0 提供。

来源（2026-11-29 读的原文）：

- https://zenodo.org/records/14194897
- https://api.datacite.org/dois/10.5281/zenodo.14194897
- https://www.earthbyte.org/gplates-2-5-software-and-data-sets/
- https://www.earthbyte.org/paleomap-paleoatlas-for-gplates/
- https://raw.githubusercontent.com/GPlates/GPlates/master/COPYING

调查由团队 earth-deep-time-2d 的 license-research 完成，其余条目的引文出自它的报告。

### 3.5 Natural Earth 1:110m 陆地

- 落地页：https://www.naturalearthdata.com/downloads/110m-physical-vectors/
- 版本 4.1.0（压缩包里的 VERSION 文件）。公共领域。
- 127 个多边形，WGS 84 经纬度。最北到 83.65°N，最南到 90°S。
- 这是制图的底图，不是构造或高程的数据来源。

### 3.6 两个可选的候选：来源核实了，没有下载

| 数据集 | 还没核实的 |
|---|---|
| Beck et al. (2023) 的柯本气候分区 | 网站上说的 V3 归档的文件名和大小 |
| ERA5 月平均单层资料 | 数据量；具体文件里有哪些变量 |

**Beck 的气候分区。**

- 论文 DOI `10.1038/s41597-023-02549-6`，CC BY 4.0。论文全文已取到。
- 数据在 figshare：DOI `10.6084/m9.figshare.21789074`（v2，2026-01-14 发布），许可 CC BY 4.0。一共 5 个压缩包，约 2.3 GiB：

| 文件 | 大小（字节） | 内容 |
|---|---|---|
| `koppen_geiger_tif.zip` | 130,618,411 | 分类图，GeoTIFF |
| `koppen_geiger_nc.zip` | 755,276,285 | 分类图，NetCDF |
| `climate_data_0p1.zip` | 1,478,905,158 | 月气温和月降水的气候态，0.1° |
| `climate_data_0p5.zip` | 94,106,426 | 同上，0.5° |
| `climate_data_1p0.zip` | 28,784,828 | 同上，1° |

- 分辨率有 0.01°、0.1°、0.5°、1° 四种。分类有 5 个大类、30 个子类。时间从 1901 到 2099 年，不含南极。
- 网站 www.gloh2o.org/koppen 上说最新版是 V3，给的是一个直接下载链接。那个链接不支持只读目录，所以 V3 的文件名和大小没有核实。
- 2018 年的旧版地图在另一个 figshare 记录里（`10.6084/m9.figshare.6396959`，`Beck_KG_V1.zip`，70,961,149 字节，CC BY 4.0）。
- 它的"未来"是到 2099 年的几十年尺度的预估，基于 CMIP6。对几千万年后的设定，只能当现今的基线用。
- **生成这些图的代码是 GPL v3**（`github.com/hylken/Koppen-Geiger_maps`）。代码的许可和数据的许可不一样。
- 论文的使用说明列了六条注意事项。对设定评审最有用的是第一条：柯本气候分区只看气温和降水，不能直接当成植被或生态类型，应该先从气候的角度去解读。

**ERA5 月平均单层资料。**

- 数据集 DOI `10.24381/cds.f17050d7`。许可 CC-BY-4.0。
- 时间从 1940 年 1 月至今。经度范围是 0 到 360 度，和本阶段用的其它数据都不一样。
- 访问要先接受使用条款，需要注册账号。要求引用这个数据集，并对 Copernicus 计划做明确的署名。

这两个都是可选的，本阶段没有下载。

### 3.7 pygplates（软件，不是数据）

- PyPI 上的稳定版是 1.0.0，协议是 GPL-2.0，只提供到 Python 3.13 的安装包。
- 预发布版 1.1.0rc1 支持 Python 3.14。
- 本阶段没有安装。见 ADR-002。

## 4. 实际能提供什么

| 情景 | 0 Ma | 1 到 199 Ma | 200 Ma | 201 到 249 Ma | 250 Ma |
|---|---|---|---|---|---|
| Amasia | 现今地形（观测） | 没有数据 | 地形、气温、降水、雪冰（已发表模拟） | 没有数据 | 没有数据 |
| Aurica | 现今地形（观测） | 没有数据 | 没有数据 | 没有数据 | 地形、气温、降水、雪冰（已发表模拟） |

- 两个情景在 0 Ma 都只有地形。现今的气候没有导入。
- 板块边界在所有时间都没有数据。
- 分辨率：现今地形是 60 角秒，显示时降采样到 4096×2048。端点是 4°×5° 的色块。

## 5. 和交接规格对不上的地方

| 规格怎么说 | 实际情况 |
|---|---|
| GPlates GeoData 主要是历史重建，不是未来预测 | 包里的 PALEOMAP 模型有通到 -250 Ma 的记录 |
| 实验标识举例是 CTRL / PD / MTNS | 存档里的名字是 `_RAND_CTRL`、`_RAND_PD`、`250f`、`200f`。没有叫 MTNS 的文件 |
| 时间轴 0 到 250 Ma，建议了采样间隔 | 每个情景只有一个端点，中间没有任何数据。采样表无法满足 |
| 用 pyGPlates 做历史重建验证 | 许可是 GPL，稳定版不支持 Python 3.14。用户决定推迟 |
| Phase 0 第 6 步：渲染现今地球和一个未来端点 | 端点在 200 Ma（Amasia）和 250 Ma（Aurica），各一个 |

## 6. 没有执行和没有解决的

**没有执行**：用 pyGPlates 跑历史重建测试（ADR-002）。

**没有解决**：

1. 文件名里的 f 是什么意思。
2. `zatmo` 和 `zatmocean` 没有写单位。数值的范围和米一致。
3. 论文的 1/4 度地形原图不在存档里。要更细的地形，得联系作者或另找来源。
4. Amasia 第 06 号实验的地形文件里，陆地冰盖的比例是 0。论文只说明了第 04、05 号加了冰盖。
5. `ACC/` 是打包格式，本阶段没有解码。
6. 冬季和夏季的平均值只有第 02、05、09 号三个实验有。Amasia 和 Aurica 的端点（03、06）只有年平均。
7. 湖的格子在地形贴图里没有单独处理。
8. ~~GPlates 数据的许可，两个来源说法不一致。~~ **2026-11-29 已查清**：可以使用，CC BY 4.0，署名并标注修改。见 3.4 节。**已查清（2026-11-29）**：按 CC BY 4.0 执行，加工后可以放到公开的网站上，要署名并标注修改。见 3.4。
9. Beck 的网站上 V3 归档的文件名和大小没有核实。ERA5 的数据量没有核实。
10. E 盘空间。审计时剩 42 GB，更精细的 ETOPO 网格（30 秒约 1.53 GiB）会很紧张。2026-11-29 复查时剩 212 GB，眼下不紧张了；但一晚上变化很大，下载前要现量。

## 7. 审计方法和两处更正

**方法。** 审计的前半段没有下载大文件。用的是"只取文件头"：让服务器只发压缩包的目录，或者某个文件开头的几 MB。Way 的存档有 488 MiB，读目录和各文件的头部只用了十几 MB。下载是用户确认之后才做的。

**更正一。** 审计中途，一个临时脚本把第 08 号实验配置文件里的太阳常数读成了 1396.4，和论文表 1 对不上，曾被记成"没有解决的不一致"。下载之后直接读这个文件，是 1360.67，和论文一致，重算的温度也对得上。那条记录是错的，已经删除。

**更正二。** 审计中途曾以为 Way 存档里两种纬度写法都是"纬度带的南边界"。用格点面积核对之后确认：边界条件文件里的值是格点中心，输出文件里的均匀数列才是不能用的那一个。

## 8. 证据在哪里

- `datasets/manifests/*.yaml`：每个原始文件的大小、sha256、许可、坐标约定。
- `science/ingestion/sources.py`：登记表，含 9 个实验的对照。
- `tests/scientific_validation/test_way_against_paper.py`：和论文表 1 对照、纬度带面积、大陆位置、地形高程范围。
- `tests/data_quality/test_raw_files.py`：文件哈希、坐标约定、已知地点、PALEOMAP 的未来记录数。
- `docs/decisions/`：ADR-001 到 ADR-006。
