# 网页资产约定

这份文件规定科学管线生成什么、网页读取什么。两边只通过 `datasets/web/` 下的文件联系。
`datasets/web/` 入库（生成可复现，三个数据源的许可都允许再分发；入库让部署的 CI 不必重跑科学管线），
也可以用 `python -m science.pipelines.build_web_assets` 重新生成，产物逐字节一致。

## 目录

```
datasets/web/
├─ modern/
│  ├─ terrain.png            4096×2048，现今地形（ETOPO 2022 60 秒网格）
│  ├─ terrain_meta.json      来源、单位、色标、统计
│  └─ coastline_110m.geojson Natural Earth 1:110m 陆地多边形，WGS84
├─ scenarios/<scenario_id>/<time_ma>/
│  ├─ terrain.png            1440×720，粗网格色块
│  ├─ tsurf.png              地表气温
│  ├─ prec.png               降水
│  ├─ snowice.png            雪冰覆盖，没有雪冰的地方透明
│  └─ meta.json              这个时间点的来源、单位、色标、假设、警告
├─ timeline/<scenario_id>.json                  这个情景哪些时间有数据
└─ snapshots/<scenario_id>/<time_ma>.json       符合 schemas/snapshot.schema.json
```

网页里访问资产时，JSON 和代码里写的都是站内逻辑路径，以 `/` 开头，例如 `/scenarios/aurica_v1/250/terrain.png`。
前端发请求前统一加上部署前缀（vite 的 `BASE_URL`）：本地开发和默认构建是 `/`，
GitHub Pages 构建是 `/earth-deep-time/`（见 `apps/web/vite.config.ts` 和 `.github/workflows/deploy-pages.yml`）。
管线不需要知道部署在哪，JSON 里也只写逻辑路径。

## 贴图

- 都是等距圆柱投影（经纬度直接铺成平面），PNG，RGBA。
- 第 0 行在最北边（纬度 +90），第 0 列是 −180 度经线。左右边缘首尾相接。
- 球体贴图时，经度 0 度贴在 +X 方向，东经 90 度在 −Z 方向，北极在 +Y。这和 Three.js 的 `SphereGeometry` 默认方向一致。
- 粗网格（Way 的数据）用色块铺满，不做平滑。平滑会给粗网格编造出不存在的细节。

## `meta.json`

```json
{
  "scenario_id": "aurica_v1",
  "time_ma": 250,
  "status": "published_simulation",
  "resolution": "4° × 5°",
  "layers": {
    "tsurf": {
      "asset": "tsurf.png",
      "label_zh": "地表气温",
      "units": "C",
      "status": "published_simulation",
      "legend": [{"value": -35, "color": [58, 30, 110]}],
      "global_mean": 20.56
    }
  },
  "assumptions": ["…"],
  "warnings": ["…"],
  "provenance": {"source": "…", "citation": "…", "license": "…", "members": ["…"]}
}
```

`legend` 是色标的控制点，界面在相邻两点之间线性插值画色条。`global_mean` 可以没有。

### 本地模拟的气候图层

本地模拟（ExoPlaSim）算出来的气候放在 `scenarios/<scenario_id>/climate/<time_ma>/`，
状态一律是 `internal_simulation`（界面上的中文是"本地模拟"）。贴图 160×320，每格 5×5 个像素，
第 j 列画在 −180 度往东的第 j 条带上。哪些情景、哪些时刻有，以 `timeline` 为准：
2026-12-06 之后是算完哪一片就上哪一片（ADR-015）：Aurica 路线只有靠近 250 Ma 的 3 个时刻（175、200、225），
PALEOMAP 路线只有 6 个，Amasia 路线除了终点的论文结果没有。其余时刻显示"无数据"。

生成脚本是三个，看的帧是同一份清单（`publish_climate.climate_slices()`），顺序不能乱：

1. `science/pipelines/publish_climate.py`：温度、降水、雪冰（含逐月）、植被，并更新 meta、snapshot、timeline。
2. `science/pipelines/build_koppen_layer.py`：气候分区。
3. `science/pipelines/build_panel_derived.py`：由气候推出来的年较差、较现代差值、纬向剖线（按情景分放在
   `derived/zonal_profile.json`），以及只和 PALEOMAP 地形有关的陆占比、板块速度、并排对比的索引。

| 图层 id | 贴图 | 内容 |
|---|---|---|
| `tsurf` `prec` `snowice` | `<图层>.png`，另有逐月的 `<图层>_m01…m12.png` | 年平均和逐月（下标 0 是 1 月） |
| `vegetation` | `vegetation.png` | 按年均温和年降水推的生物群系示意；海面透明 |
| `koppen` | `koppen.png` | 柯本气候分区 30 类；海面透明 |

`vegetation` 和 `koppen` 是分类图：`units` 是 null，`legend` 的每一项带 `name_zh`，
界面按颜色反查类目名。类目多的图（`koppen` 有 30 项）界面默认排简称，可以展开全名、也可以整个收起。
`koppen` 的图例全站固定 30 项，顺序和颜色见 `science/climate_downscaling/koppen.py`。

`global_mean` 是在模式自己的网格上按面积加权算的（和 `qa_runs` 同一个算法），不是在贴图上算的：
贴图把模式的 32 行拉满到南北 90 度，在贴图上算极地的权重会偏小。

### 气候上线的流程

一片气候算完之后，按这个顺序做（都在仓库根目录）：

2026-12-16 起，算气候用的 WSL 发行版（Ubuntu-22.04）已经删除，下面第 1 步的同步命令和队列脚本现在跑不了。
已经算完的输出都在 `E:\Temp\edt\bc\runs_final\`（内海对照试验在 `exp_seas\runs\`），
删除前和容器里的原件逐个比过校验和。以后要重算气候，先照
`E:\Temp\edt\bc\wsl_archive_1616\env\environment.txt` 重装（Ubuntu 22.04，`exoplasim==3.4.2`）。
各片的配置、日志和作废批次的最终输出在同一个存档的 `home_exo\` 里。

1. 把 WSL 里的输出同步过来，逐片检查：
   `wsl -d Ubuntu-22.04 -u exo -- bash /mnt/e/Temp/edt/bc/sync_runs.sh`，
   然后 `uv run python -m science.climate_reconciliation.qa_runs`，要求已算完的片 0 个有问题。
   有问题的片不要上线，先查原因。
2. 依次运行上面三个脚本。每个脚本都会把输出的海陆掩膜和这片该用的地形文件逐格比对
   （`run_notes.check_land_mask`），对不上会直接停，不要绕过。没算完的帧会跳过。
3. 更新 `apps/web/src/data/coverage.test.ts` 里 `KNOWN_DOT_COUNTS`：按实际生成的 timeline 数，
   每上线一帧加 5 颗实心点（温度、降水、雪冰、植被、气候分区）。三条路线都齐的时候是
   `aurica_v1` 269、`paleomap_v1` 281、`amasia_v1` 204。
4. 跑测试，全过再提交、推送：`bash E:/Temp/edt/bc/run_pytest.sh`（看 `pytest_exit_code=0`），
   `apps/web` 下 `npm test`、`npm run typecheck`、`npm run build`。
5. 推送后约 1 分钟部署。线上抽查（`E:\Temp\pw` 下，`BASE_URL=https://liber1917.github.io/earth-deep-time/`）：
   `verify.mjs`、`scenario-note-check.mjs`，再查新上的一帧：气候分区的图例和探针读数、温度和降水的贴图，
   面板上当前情景的纬向剖线、年较差、较现代差值都在；并且网页上写的全球平均温度、降水和
   `qa_runs` 打印的数对得上。截图要亲眼看一遍位置和内容。

### 自编路线的地形改了以后

地形一改，网页的地形帧、主图的 0.1 度地形、气候的边界条件都要重出，算过的气候要重算。
旧的工作目录不能接着跑，restart 里带着旧的地形。顺序是：

1. 重新拟合终点：`uv run python -m science.trajectory.route_fit --scenario aurica`（或 `amasia`），
   结果在 `E:\Temp\edt\bc\route_fit_v3_<情景>.json`。
2. 重出网页的地形帧：`uv run python -m science.pipelines.build_route_frames --scenario <情景>`。
   这一步会把 timeline 里这条路线各帧的气候层清掉，等气候重算完再按上面的流程补回来。
3. 重出主图用的 0.1 度地形：`uv run python -m science.pipelines.route_fine_terrain --scenario aurica --time <t> --out E:/Temp/edt/bc/hero`。
4. 重出边界条件和作业清单：`uv run python -m science.pipelines.route_climate_prepare`，
   然后 `uv run python -m science.climate_reconciliation.verify_bc` 逐片核对。
5. 把旧的工作目录挪走留档（队列看到工作目录里有最终产物就不会重跑），写队列清单，启动队列。
   （发行版 2026-12-16 已删除，做这一步之前要先重装，见"气候上线的流程"开头。）
6. 按"气候上线的流程"做到底。

气候算完之前不要推送：那段时间网页上这条路线的地形是新的，气候还是旧的。
2026-12-06 做过一遍（ADR-016），前四步合在 `E:\Temp\edt\bc\regen_v3.sh` 里。

有一种地形改动不用重算气候：气候模式读进去的地形没变，只是画出来的地形变了。
2026-12-12 加过一次（ADR-017，填掉模式看不见的被围水面）。这种改动也要重出地形帧、0.1 度地形和边界条件，
然后把新的边界条件文件和旧的逐字节比对，全部相同才能接着用算过的气候。
有一个文件不同，就说明模式读进去的地形变了，要按上面的顺序重算。
脚本和留档的旧文件在 `E:\Temp\edt\bc\regen_fill.sh`、`route_climate_bc_before_fill\`。

2026-12-13 又加了一种不用重算气候的改动（ADR-018）：`scenarios/<路线>/route_seas.json` 里按气候收支定的名单。
出地形的时候自动带上（`build_route_frames.seas_for`），1° 的地形帧和 0.1 度地形用的是同一份名单。
名单只让模式看不见的水面多填或少填几片，照上一段的办法把边界条件文件逐字节比对就行。
改了名单要重出这条路线的全部地形帧（`build_route_frames` 的报告只记这次出的时刻）和受影响时刻的 0.1 度地形。

## `timeline/<scenario_id>.json`

```json
{
  "scenario_id": "aurica_v1",
  "scenario_version": "1",
  "time_unit": "Ma_after_present",
  "max_time_ma": 250,
  "points": [
    {"time_ma": 0, "status": "observed_baseline", "layers": ["terrain"]},
    {"time_ma": 250, "status": "published_simulation", "layers": ["terrain", "tsurf", "prec", "snowice"]}
  ]
}
```

不在 `points` 里的时间一律没有数据。界面不能悄悄换成最近的有数据的时间。

0 Ma 的快照只列出现今地形的贴图。它的说明和色标固定放在 `/modern/terrain_meta.json`；
现今海岸线固定放在 `/modern/coastline_110m.geojson`。

## `snapshots/<scenario_id>/<time_ma>.json`

字段见 `schemas/snapshot.schema.json`。只为有数据的时间生成文件。
图层状态（`layer_status`）只有这几种：

| 值 | 界面上的中文 | 意思 |
|---|---|---|
| `observed_baseline` | 观测基线 | 实测的现今地球 |
| `historical_reconstruction` | 历史重建 | 根据地质证据重建的过去 |
| `published_simulation` | 已发表模拟 | 论文里发表的模式结果 |
| `scenario_based` | 情景重建 | 按情景设定推出来的 |
| `assumption_based` | 假设数据 | 按假设编写的 |
| `data_unavailable` | 无数据 | 这个时间这一层没有数据 |

不要把它们合成一个"可信度高/中/低"的分数。
