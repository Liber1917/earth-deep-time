import { describe, expect, it } from 'vitest';
import { formatLonLat, invertLegend, invertNamedLegend } from './probe';
import type { LegendStop } from '../types/contract';

const LEGEND: LegendStop[] = [
  { value: -35, color: [58, 30, 110] },
  { value: 0, color: [238, 235, 190] },
  { value: 40, color: [150, 30, 30] },
];

function mix(a: number, b: number, t: number): number {
  return Math.round(a + (b - a) * t);
}

describe('invertLegend', () => {
  it('端点值直接命中', () => {
    expect(invertLegend(LEGEND, [58, 30, 110])).toEqual({ status: 'ok', value: -35 });
    expect(invertLegend(LEGEND, [150, 30, 30])).toEqual({ status: 'ok', value: 40 });
  });

  it('段中点的插值色反查出对应数值（像素取整带来少量偏差）', () => {
    const rgb: [number, number, number] = [mix(58, 238, 0.5), mix(30, 235, 0.5), mix(110, 190, 0.5)];
    const got = invertLegend(LEGEND, rgb);
    expect(got.status).toBe('ok');
    if (got.status === 'ok') expect(Math.abs(got.value - -17.5)).toBeLessThan(0.2);
  });

  it('不在色标范围的颜色如实说反查不了', () => {
    expect(invertLegend(LEGEND, [1, 2, 3]).status).toBe('no-match');
  });

  it('同色多解时说分不清，不给数', () => {
    const flat: LegendStop[] = [
      { value: 0, color: [245, 248, 255] },
      { value: 100, color: [245, 248, 255] },
    ];
    expect(invertLegend(flat, [245, 248, 255])).toEqual({ status: 'ambiguous' });
  });

  it('空色标反查不了', () => {
    expect(invertLegend([], [58, 30, 110]).status).toBe('no-match');
  });
});

describe('invertNamedLegend', () => {
  // 照 paleomap_v1 气候帧 meta 里植被图例的真实颜色和名字。
  const BIOMES: LegendStop[] = [
    { value: 1, color: [240, 249, 254], name_zh: '极地冰原' },
    { value: 2, color: [178, 211, 194], name_zh: '苔原' },
    { value: 10, color: [35, 119, 51], name_zh: '热带雨林' },
  ];

  it('颜色精确匹配给出中文名', () => {
    expect(invertNamedLegend(BIOMES, [240, 249, 254])).toBe('极地冰原');
    expect(invertNamedLegend(BIOMES, [178, 211, 194])).toBe('苔原');
    expect(invertNamedLegend(BIOMES, [35, 119, 51])).toBe('热带雨林');
  });

  it('对不上的颜色返回 null', () => {
    expect(invertNamedLegend(BIOMES, [200, 100, 100])).toBeNull();
    expect(invertNamedLegend([], [240, 249, 254])).toBeNull();
  });
});

describe('formatLonLat', () => {
  it('四个半球的读法', () => {
    expect(formatLonLat(121.47, 31.23)).toBe('31.2°北纬，121.5°东经');
    expect(formatLonLat(-74, 40.7)).toBe('40.7°北纬，74.0°西经');
    expect(formatLonLat(151.2, -33.9)).toBe('33.9°南纬，151.2°东经');
    expect(formatLonLat(0, 0)).toBe('0.0°北纬，0.0°东经');
  });
});
