# Earth Deep Time

一个网页版的地球演化浏览器，时间轴从现在到 2.5 亿年后（250 Ma）。给《彼岸》的"未来地球"设定用。
默认显示 2D 世界地图（等积投影），可以切换到 3D 地球。有三条未来路线：Aurica、Amasia 和 PALEOMAP 路线。
**气候主要给 Aurica 路线做**，算完的全部上网；面板上由气候推出来的功能跟着有气候的情景走（ADR-015）。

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
  decisions/             决策记录（ADR-001 起）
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

| 路线 | 地形 | 气候 |
|---|---|---|
| Aurica | 0 到 250 Ma，每 1 Ma 一帧 | 终点 250 Ma 是 Way et al. (2021) 的已发表模拟；靠近 250 Ma 的三个时刻（175、200、225 Ma）是本项目的本地模拟，其余时刻不做（ADR-012、ADR-015） |
| Amasia | 0 到 200 Ma，每 1 Ma 一帧 | 只有终点 200 Ma 是已发表模拟，其余时刻不做（ADR-015） |
| PALEOMAP 路线 | 0 到 250 Ma，每 1 Ma 一帧 | 6 个时刻（25、50、75、125、150、250 Ma）是本项目的本地模拟，其余时刻不做（ADR-015） |

气候图层在没有数据的时间点显示"没有数据"，这是有意的（ADR-005）。三条路线的气候都只做了一部分，信息面板里各有一句说明。
