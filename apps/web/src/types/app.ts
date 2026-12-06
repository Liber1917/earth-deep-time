/**
 * 应用自己的类型：有哪些情景、有哪些图层、球体此刻该显示什么。
 * 这些 id 和 JSON 里的键对应，但列表本身是界面写死的。
 */

export const SCENARIO_IDS = ['aurica_v1', 'amasia_v1', 'paleomap_v1'] as const;
export type ScenarioId = (typeof SCENARIO_IDS)[number];

/** 能贴到球上的图层。plate_boundaries 现阶段没有数据，不在选择器里。
 *  vegetation（生物群系示意）只有 paleomap_v1 的 25~250 Ma 气候帧有；
 *  koppen（气候分区，柯本 30 类）只有带本地气候数据的时间点有。 */
export const LAYER_IDS = ['terrain', 'tsurf', 'prec', 'snowice', 'vegetation', 'koppen'] as const;
export type LayerId = (typeof LAYER_IDS)[number];

/**
 * 看地球的两种方式。map 是 2D 平面地图（默认），globe 是 3D 球体。
 * 两个视图读同一张贴图，时间、情景、图层只有一个来源。
 */
export const VIEW_IDS = ['map', 'globe'] as const;
export type ViewId = (typeof VIEW_IDS)[number];

/**
 * 情景端点的数据版本。local 是本项目的路线地形 + 本地模拟气候（有它时是默认）；
 * mtns/ctrl/pd 是 Way et al. 2021 论文的三组地形实验（mtns 是论文主版本，数据走原路径，
 * ctrl、pd、local 存在 scenarios/<id>/variants/ 下）。可用的版本由 timeline point 的
 * variants 字段给出，顺序也照它排。
 */
export const VARIANT_IDS = ['local', 'mtns', 'ctrl', 'pd'] as const;
export type VariantId = (typeof VARIANT_IDS)[number];

/** 球体此刻的状态。由 timeline、snapshot 和贴图加载结果共同决定。 */
export type GlobeState =
  | { kind: 'no-data-time'; timeMa: number }
  | { kind: 'no-data-layer'; timeMa: number; layer: LayerId }
  | { kind: 'loading'; timeMa: number; layer: LayerId }
  | { kind: 'error'; timeMa: number; layer: LayerId; message: string }
  | { kind: 'showing'; timeMa: number; layer: LayerId };

/** 一次异步读取的状态。 */
export type AsyncStatus = 'idle' | 'loading' | 'ready' | 'error';

export interface AsyncError {
  /** 用来去重和重试。 */
  key: string;
  message: string;
}
