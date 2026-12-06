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
第 j 列画在 −180 度往东的第 j 条带上。生成脚本是 `science/pipelines/build_koppen_layer.py`（气候分区）
和 `build_intermediate_climate.py`、`route_climate_collect.py`（温度、降水、雪冰）。

| 图层 id | 贴图 | 内容 |
|---|---|---|
| `tsurf` `prec` `snowice` | `<图层>.png`，另有逐月的 `<图层>_m01…m12.png` | 年平均和逐月（下标 0 是 1 月） |
| `vegetation` | `vegetation.png` | 按年均温和年降水推的生物群系示意；海面透明 |
| `koppen` | `koppen.png` | 柯本气候分区 30 类；海面透明 |

`vegetation` 和 `koppen` 是分类图：`units` 是 null，`legend` 的每一项带 `name_zh`，
界面按颜色反查类目名。类目多的图（`koppen` 有 30 项）界面默认排简称，可以展开全名、也可以整个收起。
`koppen` 的图例全站固定 30 项，顺序和颜色见 `science/climate_downscaling/koppen.py`。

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
