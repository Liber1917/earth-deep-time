/**
 * 从 timeline / snapshot 推导界面状态。全是纯函数。
 * 关键规则：只有 points 里列出的时间才有数据，按 time_ma 精确匹配，不找最近的。
 */

import type { LayerId, ScenarioId } from '../types/app';
import type { Snapshot, Timeline, TimelinePoint } from '../types/contract';

/** 精确匹配。找不到就返回 undefined，界面据此显示"没有数据"。 */
export function findPoint(timeline: Timeline | null, timeMa: number): TimelinePoint | undefined {
  if (!timeline) return undefined;
  return timeline.points.find((p) => p.time_ma === timeMa);
}

/** 这个时间点有没有某一层。没在 layers 里列出来就是没有。 */
export function pointHasLayer(point: TimelinePoint | undefined, layer: string): boolean {
  return point !== undefined && point.layers.includes(layer);
}

/** 滑块的最大值。以 timeline 为准，取不到时用契约里的 250。 */
export const CONTRACT_MAX_TIME_MA = 250;

export function maxTimeMa(timeline: Timeline | null): number {
  return timeline && timeline.max_time_ma > 0 ? timeline.max_time_ma : CONTRACT_MAX_TIME_MA;
}

/** 有数据的时间，从小到大。给滑块打点用。 */
export function dataTimes(timeline: Timeline | null): number[] {
  if (!timeline) return [];
  return [...timeline.points].sort((a, b) => a.time_ma - b.time_ma).map((p) => p.time_ma);
}

/** snapshot 里这一层的贴图地址。 */
export function snapshotAssetUrl(snapshot: Snapshot | null, layer: LayerId): string | undefined {
  return snapshot?.assets?.[layer];
}

export type TimeKey = string;

/** 把（情景，时间）做成一个键。情景之间靠它隔离，异步结果回来时核对。 */
export function timeKey(scenarioId: ScenarioId, timeMa: number): TimeKey {
  return `${scenarioId}@${timeMa}`;
}

export function parseTimeKey(key: TimeKey): { scenarioId: string; timeMa: number } {
  const at = key.lastIndexOf('@');
  return { scenarioId: key.slice(0, at), timeMa: Number(key.slice(at + 1)) };
}
