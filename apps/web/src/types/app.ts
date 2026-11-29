/**
 * 应用自己的类型：有哪些情景、有哪些图层、球体此刻该显示什么。
 * 这些 id 和 JSON 里的键对应，但列表本身是界面写死的。
 */

export const SCENARIO_IDS = ['aurica_v1', 'amasia_v1'] as const;
export type ScenarioId = (typeof SCENARIO_IDS)[number];

/** 能贴到球上的四个图层。plate_boundaries 现阶段没有数据，不在选择器里。 */
export const LAYER_IDS = ['terrain', 'tsurf', 'prec', 'snowice'] as const;
export type LayerId = (typeof LAYER_IDS)[number];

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
