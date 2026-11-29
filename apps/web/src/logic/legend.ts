/**
 * 色条的计算。控制点来自 meta.json 的 legend，相邻两点之间按数值线性插值。
 * 这里只算颜色，画图在 Legend.tsx 里。
 */

import type { LegendStop } from '../types/contract';

export interface LegendRange {
  min: number;
  max: number;
}

export function legendRange(stops: LegendStop[]): LegendRange | null {
  if (stops.length === 0) return null;
  const values = stops.map((s) => s.value);
  return { min: Math.min(...values), max: Math.max(...values) };
}

/**
 * 取色条上某个比例位置（0 到 1）的颜色。
 * 做法和 science/colormap.py 的 ColorRamp 一致：先按数值定位，再在相邻两点之间线性插值。
 */
export function legendColorAt(stops: LegendStop[], t: number): [number, number, number] {
  const range = legendRange(stops);
  if (!range) return [0, 0, 0];
  const { min, max } = range;
  const value = min + t * (max - min);
  return legendColorForValue(stops, value);
}

export function legendColorForValue(stops: LegendStop[], value: number): [number, number, number] {
  if (stops.length === 0) return [0, 0, 0];
  if (stops.length === 1) return rgb(stops[0]);
  // 控制点按数值升序排列后找区间。超出两端的用端点颜色。
  const sorted = [...stops].sort((a, b) => a.value - b.value);
  if (value <= sorted[0].value) return rgb(sorted[0]);
  if (value >= sorted[sorted.length - 1].value) return rgb(sorted[sorted.length - 1]);
  for (let i = 0; i < sorted.length - 1; i++) {
    const a = sorted[i];
    const b = sorted[i + 1];
    if (value >= a.value && value <= b.value) {
      const span = b.value - a.value;
      const f = span === 0 ? 0 : (value - a.value) / span;
      const ca = rgb(a);
      const cb = rgb(b);
      return [
        ca[0] + (cb[0] - ca[0]) * f,
        ca[1] + (cb[1] - ca[1]) * f,
        ca[2] + (cb[2] - ca[2]) * f,
      ];
    }
  }
  return rgb(sorted[sorted.length - 1]);
}

function rgb(stop: LegendStop): [number, number, number] {
  const [r, g, b] = stop.color;
  return [r, g, b];
}

export function cssColor(c: [number, number, number], alpha = 1): string {
  const r = Math.round(Math.max(0, Math.min(255, c[0])));
  const g = Math.round(Math.max(0, Math.min(255, c[1])));
  const b = Math.round(Math.max(0, Math.min(255, c[2])));
  return alpha >= 1 ? `rgb(${r}, ${g}, ${b})` : `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/**
 * 画一条色条。宽度 width 像素，逐列填充。
 * 两端颜色相同（例如雪冰覆盖）时色条就是一整块纯色，这是数据本来的意思。
 */
export function drawLegendBar(
  ctx: CanvasRenderingContext2D,
  stops: LegendStop[],
  width: number,
  height: number,
): void {
  for (let x = 0; x < width; x++) {
    const t = width <= 1 ? 0 : x / (width - 1);
    ctx.fillStyle = cssColor(legendColorAt(stops, t));
    ctx.fillRect(x, 0, 1, height);
  }
}
