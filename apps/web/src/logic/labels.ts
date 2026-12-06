/**
 * 界面上写死的中文文字。
 * 状态标签的中文来自 docs/architecture/web-assets.md 的表，不能改，也不能合成"可信度高/中/低"。
 * 图层名和情景名是按钮上的文字；图例旁边的图层名用 meta.json 里的 label_zh。
 */

import type { LayerId, ScenarioId, VariantId } from '../types/app';
import type { LayerStatus } from '../types/contract';

export const STATUS_LABELS_ZH: Record<LayerStatus, string> = {
  observed_baseline: '观测基线',
  historical_reconstruction: '历史重建',
  published_simulation: '已发表模拟',
  scenario_based: '情景重建',
  internal_simulation: '本地模拟',
  assumption_based: '假设数据',
  data_unavailable: '无数据',
};

export function statusLabelZh(status: string): string {
  return (STATUS_LABELS_ZH as Record<string, string>)[status] ?? `未知状态（${status}）`;
}

export const LAYER_LABELS_ZH: Record<LayerId, string> = {
  terrain: '地形',
  tsurf: '地表气温',
  prec: '降水',
  snowice: '雪冰覆盖',
  vegetation: '生物群系（示意）',
  koppen: '气候分区（柯本）',
};

/** snapshot.layer_status 里可能出现、但界面上没有选择器的图层。 */
const EXTRA_LAYER_LABELS_ZH: Record<string, string> = {
  plate_boundaries: '板块边界',
};

export function layerLabelZh(layerId: string): string {
  return LAYER_LABELS_ZH[layerId as LayerId] ?? EXTRA_LAYER_LABELS_ZH[layerId] ?? layerId;
}

export const SCENARIO_LABELS: Record<ScenarioId, string> = {
  aurica_v1: 'Aurica',
  amasia_v1: 'Amasia',
  // 名字按情景 yaml（scenarios/paleomap_v1.yaml）的 name 定的，取它的主名。
  paleomap_v1: 'PALEOMAP 路线',
};

export function scenarioLabelZh(scenarioId: string): string {
  return (SCENARIO_LABELS as Record<string, string>)[scenarioId] ?? scenarioId;
}

/** 情景级的一句话说明，显示在信息面板"当前"一栏的下面。三条路线都有，各自交代气候做到哪一步。
 *  用户的决定（ADR-015，2026-12-06）：气候主要给 Aurica 路线算，但只要靠近 250 Ma 的数据；
 *  PALEOMAP 路线算完了 6 个时刻；Amasia 路线除了终点的论文结果没有做。三条路线的地形都照旧能看，
 *  没有数据的时间点如实显示"无数据"，这里交代原因。 */
export const SCENARIO_NOTES_ZH: Record<ScenarioId, string> = {
  aurica_v1: '这条路线的气候只做靠近 250 Ma 的三个时刻（175、200、225 百万年后），其余时刻没有做。',
  paleomap_v1: '这条路线的气候只做了一部分：25、50、75、125、150、250 百万年后这几个时刻有，其余时刻没有做。气候主要给 Aurica 路线算。',
  amasia_v1: '这条路线只在终点（200 Ma）有论文里的一次模拟结果，其余时刻没有做气候。气候主要给 Aurica 路线算。',
};

export function scenarioNoteZh(scenarioId: string): string | undefined {
  return SCENARIO_NOTES_ZH[scenarioId as ScenarioId];
}

/** 地形版本的按钮名。和管线写进变体 meta 里的叫法一致（ctrl 的地形叫"地形高度（平原版）"，pd 叫"现代高度版"）。 */
export const VARIANT_LABELS_ZH: Record<VariantId, string> = {
  local: '本地模拟',
  mtns: '带山版',
  ctrl: '平原版',
  pd: '现代高度版',
};

/** 版本切换器下面的一句话说明：当前版本的数据是谁家的。 */
export const VARIANT_NOTES_ZH: Record<VariantId, string> = {
  local: '本项目的路线地形和本地模拟气候。',
  mtns: 'Way et al. 2021 的已发表模拟（带山地形）。',
  ctrl: 'Way et al. 2021 的已发表模拟（平原地形）。',
  pd: 'Way et al. 2021 的已发表模拟（现代高度地形）。',
};

/** 固定提示语。面板上的其他说明文字都来自 JSON 字段，只有这两句和情景说明（SCENARIO_NOTES_ZH）是写死的。 */
export const FIXED_NOTICES = {
  notPrediction: '这是论文里的一次模拟结果，不是预测。',
  noDataMeaning: '这个时间点上还没有可信的来源。',
  glossaryMa: '"Ma" 是"百万年"。时间从现在往后数，0 Ma 就是现在。',
  glossaryScenario: '"情景" 是一套写清楚的未来设定。三个情景各自独立，数据不混用。',
} as const;

/** "X Ma：没有数据"。硬规定：不能悄悄换成离得最近的有数据的时间。 */
export function noDataTitle(timeMa: number, layer?: LayerId): string {
  return layer ? `${formatMa(timeMa)}：${LAYER_LABELS_ZH[layer]} 无数据` : `${formatMa(timeMa)}：没有数据`;
}

export function formatMa(timeMa: number): string {
  return `${formatNumber(timeMa)} Ma`;
}

/** 250 → "250"，20.56 → "20.56"。不带多余的小数位。 */
export function formatNumber(value: number): string {
  if (Number.isInteger(value)) return String(value);
  return String(Number(value.toFixed(2)));
}

export function isLayerStatus(value: unknown): value is LayerStatus {
  return typeof value === 'string' && value in STATUS_LABELS_ZH;
}
