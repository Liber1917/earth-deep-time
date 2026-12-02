/**
 * 点选探针的纯计算：把贴图上取到的像素颜色反查回数值。
 *
 * 贴图是无损 PNG，像素颜色就是管线按 meta 的色标画出来的，所以"精确颜色 → 数值"
 * 可以反着算：在色标的每一段线性区间里解一次方程，看落在哪一段。
 * 同一个颜色可能对应多个数值（色标有重复色），这时不能给数，只能如实说反查不了。
 */

import type { LegendStop } from '../types/contract';

export type LegendInversion =
  | { status: 'ok'; value: number }
  | { status: 'ambiguous' }
  | { status: 'no-match' };

const TOL = 3;

/** 单段线性区间：颜色 r/g/b 分别是两端点的线性插值，解出参数 t 并核对三个通道一致。
 *  exact 为假表示这段两端颜色相同但数值不同（一段区间共用一个颜色），反查不出唯一解。 */
function invertSegment(
  stopA: LegendStop,
  stopB: LegendStop,
  rgb: [number, number, number],
): { value: number; exact: boolean } | null {
  const [rA, gA, bA] = stopA.color;
  const [rB, gB, bB] = stopB.color;
  const dr = rB - rA;
  const dg = gB - gA;
  const db = bB - bA;
  if (dr === 0 && dg === 0 && db === 0) {
    const match = Math.abs(rgb[0] - rA) <= TOL && Math.abs(rgb[1] - gA) <= TOL && Math.abs(rgb[2] - bA) <= TOL;
    if (!match) return null;
    return { value: stopA.value, exact: stopA.value === stopB.value };
  }
  // 取跨度最大的通道解 t，其余通道做核对。
  let t: number;
  if (Math.abs(dr) >= Math.abs(dg) && Math.abs(dr) >= Math.abs(db)) {
    t = (rgb[0] - rA) / dr;
  } else if (Math.abs(dg) >= Math.abs(db)) {
    t = (rgb[1] - gA) / dg;
  } else {
    t = (rgb[2] - bA) / db;
  }
  if (t < -0.01 || t > 1.01) return null;
  const clamped = Math.min(1, Math.max(0, t));
  const v = stopA.value + (stopB.value - stopA.value) * clamped;
  const expectR = rA + dr * clamped;
  const expectG = gA + dg * clamped;
  const expectB = bA + db * clamped;
  if (Math.abs(expectR - rgb[0]) > TOL || Math.abs(expectG - rgb[1]) > TOL || Math.abs(expectB - rgb[2]) > TOL) return null;
  return { value: v, exact: true };
}

/** 把像素颜色反查成数值。唯一解给数（调用方要加"约"），多解如实说分不清，没解说明颜色不在色标里。 */
export function invertLegend(legend: LegendStop[], rgb: [number, number, number]): LegendInversion {
  if (legend.length === 0) return { status: 'no-match' };
  if (legend.length === 1) {
    const [r, g, b] = legend[0].color;
    if (Math.abs(r - rgb[0]) <= TOL && Math.abs(g - rgb[1]) <= TOL && Math.abs(b - rgb[2]) <= TOL) {
      return { status: 'ok', value: legend[0].value };
    }
    return { status: 'no-match' };
  }
  const candidates: number[] = [];
  let anyInexact = false;
  for (let i = 0; i + 1 < legend.length; i++) {
    const hit = invertSegment(legend[i], legend[i + 1], rgb);
    if (hit === null) continue;
    if (!hit.exact) anyInexact = true;
    candidates.push(hit.value);
  }
  if (candidates.length === 0) return { status: 'no-match' };
  // 一段区间共用一个颜色的，这段里每个数值都有可能，如实说分不清。
  if (anyInexact) return { status: 'ambiguous' };
  // 多段给同一个值（色标平顶）算一个解。
  candidates.sort((a, b) => a - b);
  const distinct: number[] = [candidates[0]];
  for (const c of candidates.slice(1)) {
    if (Math.abs(c - distinct[distinct.length - 1]) > 1e-9) distinct.push(c);
  }
  if (distinct.length === 1) return { status: 'ok', value: distinct[0] };
  return { status: 'ambiguous' };
}

/** 经纬度的中文读法（度保留一位小数）。 */
export function formatLonLat(lon: number, lat: number): string {
  const latText = `${Math.abs(lat).toFixed(1)}°${lat >= 0 ? '北' : '南'}纬`;
  const lonText = `${Math.abs(lon).toFixed(1)}°${lon >= 0 ? '东' : '西'}经`;
  return `${latText}，${lonText}`;
}

/** 离散色标（生物群系示意）：按颜色精确匹配类目，返回中文名；对不上返回 null。 */
export function invertNamedLegend(legend: LegendStop[], rgb: [number, number, number]): string | null {
  let best: { name: string; dist: number } | null = null;
  for (const stop of legend) {
    if (typeof stop.name_zh !== 'string' || stop.name_zh === '') continue;
    const dist =
      Math.abs(stop.color[0] - rgb[0]) + Math.abs(stop.color[1] - rgb[1]) + Math.abs(stop.color[2] - rgb[2]);
    if (dist > TOL * 3) continue;
    if (best === null || dist < best.dist) best = { name: stop.name_zh, dist };
  }
  return best?.name ?? null;
}
