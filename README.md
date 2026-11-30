# Earth Deep Time

一个网页版的地球演化浏览器，时间轴从现在到 2.5 亿年后（250 Ma）。给《彼岸》的"未来地球"设定用。
默认显示 2D 世界地图（等积投影），可以切换到 3D 地球。有两种未来情景：Amasia 和 Aurica。

**现在的阶段：Phase 0**（数据审计和演示）。完整的规格在 `docs/handoff/IMPLEMENTATION_SPEC.md`。

在线演示（GitHub Pages，推送到 master 后自动更新）：
https://liber1917.github.io/earth-deep-time/

## 先读这两份

- `AGENTS.md`：这个项目的铁律。最重要的一条：不编造科学数据。没有数据的时间就是没有数据。
- `docs/data-audit-report.md`：数据从哪来、里面到底有什么、哪些地方没解决。
- `docs/science/evolution-trajectory-plan.md`：下一步的方案。0 到 250 Ma 的演化过程，每 1 Ma 一帧，网页改成 2D 地图。2D 视图在做，其余四步**还是方案，等审阅**。

## 怎么跑

下面的命令都在仓库根目录运行。路径里有中文和空格，记得加引号。

```bash
# 1. Python 环境（3.12，由 uv 创建）
uv sync

# 2. 下载并校验数据，约 1.1 GB。原始文件放在 datasets/raw/，校验后设成只读
uv run python science/ingestion/fetch_sources.py

# 3. 测试
uv run pytest

# 4. 生成网页用的贴图、时间轴和快照，输出到 datasets/web/
uv run python -m science.pipelines.build_web_assets

# 5. 网页演示
#    见 apps/web/README.md
```

C 盘空间紧张的话，给 uv 换个缓存位置：`UV_CACHE_DIR="E:/Temp/uv-cache"`。

## 目录

```
apps/web/        网页演示（React + TypeScript + three.js）
datasets/
  raw/           原始数据，只读，不入 Git
  manifests/     每个原始文件的来源、大小、sha256、许可
  web/           生成的网页资产，入 Git（约 8.6 MB，许可允许再分发）
docs/
  data-audit-report.md   数据审计报告
  decisions/             决策记录（ADR-001 到 ADR-010）
  science/               演化过程的方案、调研记录
  architecture/          网页资产的约定
  handoff/               交接包：完整规格和原始说明
scenarios/       情景文件（aurica_v1、amasia_v1）和登记表
schemas/         快照和情景的 JSON schema
science/         离线的科学数据处理
  ingestion/     下载、校验、登记表
  climate/       读取 Way et al. 的存档
  pipelines/     生成网页资产
tests/           单元测试、数据质量、科学验证、集成测试
```

## 数据和许可

| 数据 | 用途 | 许可 |
|---|---|---|
| ETOPO 2022 60 秒网格 | 现今地形 | NOAA：私用、学术、商用都免费，需署名 |
| Way et al. (2021)，OSF 4yxnk | 未来的地形端点和气候端点 | CC BY 4.0 |
| GPlates 2.5 GeoData | 只登记来源，没有使用 | CC BY 4.0（Zenodo 记录）。EarthByte 网页写的是 3.0，按 4.0 执行 |
| Natural Earth 1:110m 陆地 | 现今海岸线 | 公共领域 |

原始数据不入 Git。要分发给别人的时候，先看每个数据集的许可。

另有两个可选的候选（Beck 的气候分区、ERA5），来源和许可核实过了，没有下载。见 `docs/data-audit-report.md` 3.6。

## 现在能显示什么

| 情景 | 0 Ma | 200 Ma | 250 Ma |
|---|---|---|---|
| Amasia | 现今地形 | 地形、地表气温、降水、雪冰覆盖 | 没有数据 |
| Aurica | 现今地形 | 没有数据 | 地形、地表气温、降水、雪冰覆盖 |

其它时间都是"没有数据"。这是有意的：每种情景的来源里只有一个端点，中间过程没有人算过。
