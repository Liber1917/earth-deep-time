# ADR-001：代码和数据都放在 E 盘；ETOPO 取 GeoTIFF 格式

- 状态：已采纳
- 日期：2026-11-28
- 决定人：用户（存放位置）；agent（文件格式，属于技术选择）

## 背景

- 磁盘剩余空间：C 盘 6.7 GB，E 盘 42 GB，D 盘 161 GB。
- 交接规格建议把数据分成 raw、processed、derived、web 四类放在仓库里，原始数据不入 Git。
- 仓库路径是 `E:\Reverie Studio\彼岸\设定\未来地球\earth-deep-time`，里面有中文和空格。
- ETOPO 2022 60 秒网格有两种格式，内容相同（用户指南第 1 节）：NetCDF-4 是 478,290,125 字节，GeoTIFF 是 465,969,062 字节。

## 决定

1. 代码和数据都放在 E 盘的仓库目录里，由用户在 2026-11-28 决定。原始数据在 `datasets/raw/`，被 Git 忽略；来源清单在 `datasets/manifests/`，入 Git。
2. ETOPO 取 GeoTIFF 版本。

## 考虑过的其它做法

- 代码放 E 盘、数据放 D 盘。agent 推荐过这一种，用户没有选。
- 全部放 D 盘。
- ETOPO 取 NetCDF-4 版本。

## 后果

### 好处

- 设定资料和代码在一处，找起来方便。
- GeoTIFF 比 NetCDF-4 小 12 MiB，rasterio 直接能读。

### 代价

- E 盘空间有限。这一阶段用了约 3 GB。以后要下 30 秒网格（约 1.53 GiB）或 15 秒网格会 很紧张。
- 路径里有中文。NetCDF-4 的底层库（HDF5）在 Windows 上读含中文的路径容易出问题，所以选了 GeoTIFF。这一点没有实测，是预防。rasterio 在这个路径下读取已经实测通过。

## 科学上的影响

- 高程相对 EGM2008 大地水准面（近似平均海平面），单位米，水平坐标是 WGS84 经纬度。缺失值是 -99999，但数据里没有一格是这个值。
- 60 秒网格是 NOAA 从 15 秒网格降采样来的，细节比 15 秒少。

## 怎么验证

- `tests/data_quality/test_raw_files.py`：文件大小和 sha256、网格形状、坐标系、已知地点的高程、行列方向。
- `tests/integration/test_web_assets.py`：降采样后陆地占全球 29.1%。
