/**
 * URL 状态分享。把视图/情景/时间/图层/月份/地形版本编进地址（?v=…&s=…），
 * 打开链接时还原。参数一律先校验再用，不认识就忽略，回落到默认值。
 * 用 history.replaceState 更新（不往历史里塞一串中间状态）。
 */

import { LAYER_IDS, SCENARIO_IDS, VARIANT_IDS, VIEW_IDS, type LayerId, type ScenarioId, type VariantId, type ViewId } from '../types/app';

export interface UrlState {
  view: ViewId;
  scenario: ScenarioId;
  timeMa: number;
  layer: LayerId;
  month: number | null;
  /** null = 用户没选过版本（按默认规则：有 local 选 local，否则 mtns）。 */
  variant: VariantId | null;
}

function pick<T extends string>(allowed: readonly T[], raw: string | null): T | null {
  return raw !== null && (allowed as readonly string[]).includes(raw) ? (raw as T) : null;
}

/** 解析地址参数。返回的字段都是校验过的；没给的字段不在结果里。 */
export function readUrlState(search: string): Partial<Omit<UrlState, 'month'> & { month: number }> {
  const params = new URLSearchParams(search);
  const out: Partial<Omit<UrlState, 'month'> & { month: number }> = {};
  const view = pick(VIEW_IDS, params.get('v'));
  if (view) out.view = view;
  const scenario = pick(SCENARIO_IDS, params.get('s'));
  if (scenario) out.scenario = scenario;
  const layer = pick(LAYER_IDS, params.get('l'));
  if (layer) out.layer = layer;
  const variant = pick(VARIANT_IDS, params.get('tv'));
  if (variant) out.variant = variant;
  const timeRaw = params.get('t');
  if (timeRaw !== null && /^\d{1,3}$/.test(timeRaw)) {
    const t = Number(timeRaw);
    if (t >= 0 && t <= 250) out.timeMa = t;
  }
  const monthRaw = params.get('m');
  if (monthRaw !== null && /^[1-9]$|^1[0-2]$/.test(monthRaw)) {
    out.month = Number(monthRaw);
  }
  return out;
}

/** 把当前状态写进地址栏（替换，不新增历史记录）。 */
export function writeUrlState(state: UrlState): void {
  const params = new URLSearchParams();
  params.set('v', state.view);
  params.set('s', state.scenario);
  params.set('t', String(state.timeMa));
  params.set('l', state.layer);
  if (state.month !== null) params.set('m', String(state.month));
  // null 是默认规则（有 local 选 local），不写；用户明确选过的版本写进地址。
  if (state.variant !== null && state.variant !== 'mtns') params.set('tv', state.variant);
  const url = `${location.pathname}?${params.toString()}${location.hash}`;
  history.replaceState(null, '', url);
}
