/**
 * 和 datasets/web/ 下 JSON 一一对应的类型。
 * 依据：docs/architecture/web-assets.md 和 schemas/snapshot.schema.json。
 * 这里只描述文件的形状，不含任何界面逻辑。
 */

/** 图层状态。值和中文对照见 labels.ts。 */
export type LayerStatus =
  | 'observed_baseline'
  | 'historical_reconstruction'
  | 'published_simulation'
  | 'scenario_based'
  | 'internal_simulation'
  | 'assumption_based'
  | 'data_unavailable';

/** timeline/<scenario_id>.json */
export interface Timeline {
  scenario_id: string;
  scenario_version: string;
  /** 约定里固定是 "Ma_after_present"（从现在往后数，单位百万年）。 */
  time_unit: string;
  max_time_ma: number;
  points: TimelinePoint[];
}

/** 时间轴上的一个有数据的点。不在这个列表里的时间一律没有数据。 */
export interface TimelinePoint {
  time_ma: number;
  status: LayerStatus;
  /** 这个时间有数据的图层 id，例如 "terrain"、"tsurf"。 */
  layers: string[];
  /** 这个时间可选的地形版本（如 ["mtns","ctrl","pd"]）。只有情景端点有；没有这个字段就没有切换器。 */
  variants?: string[];
  /** 每层的真实状态。一个点上几层的状态不一样时（如 paleomap_v1 的地形是情景重建、
   *  气候是本地模拟），point.status 只够描述一层，这里写全。没有就用 point.status。 */
  layer_status?: Record<string, LayerStatus>;
}

/** snapshots/<scenario_id>/<time_ma>.json */
export interface Snapshot {
  snapshot_id: string;
  scenario_id: string;
  scenario_version: string;
  time_ma: number;
  /** 键是图层 id。现阶段总会有 plate_boundaries，值是 data_unavailable。 */
  layer_status: Record<string, LayerStatus>;
  /** 键是图层 id，值是以 "/" 开头的贴图地址，例如 "/scenarios/aurica_v1/250/tsurf.png"。没有数据的图层不出现。 */
  assets?: Record<string, string>;
  provenance_refs: string[];
  assumptions?: string[];
  warnings?: string[];
}

/** 色标控制点。连续色标（气温等）在相邻两点之间线性插值；
 *  离散色标（生物群系示意）每个点一个 name_zh 中文名，按颜色精确匹配。 */
export interface LegendStop {
  value: number;
  /** [r, g, b]，0 到 255。 */
  color: [number, number, number] | number[];
  /** 离散色标的类目中文名（生物群系示意）。有这个字段的色标按离散类目渲染和反查。 */
  name_zh?: string;
}

/** meta.json 里的一个图层。 */
export interface LayerMeta {
  /** 文件名，相对于 meta.json 所在目录。 */
  asset: string;
  label_zh: string;
  /** 单位。管线在源文件没写单位时会输出 null，这时看 units_note。 */
  units: string | null;
  units_note?: string;
  status: LayerStatus;
  legend: LegendStop[];
  /** 对雪冰覆盖这类"颜色不变、用透明度表示"的图层的说明。 */
  legend_note?: string;
  /** 全球平均值。可以没有；管线算不出时会写 null，按没有处理。注意它是年平均值，
   *  有 months 的图层在逐月视图里要标注清楚。 */
  global_mean?: number | null;
  min?: number | null;
  max?: number | null;
  /** 可选的逐月贴图（PlaSim 360 天日历，每月 30 天）。asset 字段本身仍是年平均。
   *  逐月贴图按约定是 climate/<t>/<layer>_m<两位月>.png，不在 meta 里逐个列出。 */
  months?: number[];
  /** 地表气温的"年较差"视图（最暖月减最冷月）。asset 指向对应贴图，legend/note 配套。 */
  range_asset?: string;
  range_legend?: LegendStop[];
  range_note?: string;
  /** 地表气温的"较现代"视图（该时间减 0 Ma）。 */
  delta_asset?: string;
  delta_legend?: LegendStop[];
  delta_note?: string;
}

/** meta.json 的 provenance 字段。管线会按数据集加别的键，所以留一个兜底。 */
export interface Provenance {
  dataset_id?: string;
  title?: string;
  citation?: string;
  license?: string;
  landing_page?: string;
  doi?: string;
  source_file?: string;
  source_sha256?: string;
  /** 用到的存档文件名。 */
  members?: string[];
  [key: string]: unknown;
}

/** modern/terrain_meta.json（0 Ma）和 scenarios/<id>/<time>/meta.json。 */
export interface ScenarioMeta {
  scenario_id: string;
  time_ma: number;
  status: LayerStatus;
  /** 数据分辨率，是一句给人看的话，例如 "4°×5°（全球 72×46 格）"。 */
  resolution: string;
  layers: Record<string, LayerMeta>;
  assumptions?: string[];
  warnings?: string[];
  provenance?: Provenance;
}
