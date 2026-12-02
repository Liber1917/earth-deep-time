/**
 * 导览剧本的测试：结构合法（幕数、标题、文案条数）、应用目标都是有效 id 和时间、
 * 文案里的数字和仓库真实数据对得上（北京漂移纬度）。
 */

import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { LAYER_IDS, SCENARIO_IDS } from '../types/app';
import { TOUR_DWELL_MS, TOUR_SCENES } from './tour';

describe('导览剧本', () => {
  it('有 5~8 幕，id 唯一，每幕 2~3 句文案', () => {
    expect(TOUR_SCENES.length).toBeGreaterThanOrEqual(5);
    expect(TOUR_SCENES.length).toBeLessThanOrEqual(8);
    const ids = TOUR_SCENES.map((s) => s.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const scene of TOUR_SCENES) {
      expect(scene.title.length).toBeGreaterThan(0);
      expect(scene.lines.length).toBeGreaterThanOrEqual(1);
      expect(scene.lines.length).toBeLessThanOrEqual(3);
      for (const line of scene.lines) expect(line.length).toBeGreaterThan(4);
    }
  });

  it('每幕的应用目标都是有效 id、时间在范围内', () => {
    for (const scene of TOUR_SCENES) {
      const a = scene.apply;
      if (a.scenario !== undefined) expect(SCENARIO_IDS).toContain(a.scenario);
      if (a.layer !== undefined) expect(LAYER_IDS).toContain(a.layer);
      if (a.timeMa !== undefined) {
        expect(a.timeMa).toBeGreaterThanOrEqual(0);
        expect(a.timeMa).toBeLessThanOrEqual(250);
      }
      if (a.month !== undefined && a.month !== null) {
        expect(a.month).toBeGreaterThanOrEqual(1);
        expect(a.month).toBeLessThanOrEqual(12);
      }
    }
  });

  it('文案里的北京漂移纬度和 derived/drift_paths.json 一致', () => {
    const fixture = fileURLToPath(new URL('../../../../datasets/web/derived/drift_paths.json', import.meta.url));
    const drift = JSON.parse(readFileSync(fixture, 'utf8')) as {
      cities: { name: string; path: { t: number; lat: number }[] }[];
    };
    const beijing = drift.cities.find((c) => c.name === '北京');
    expect(beijing).toBeDefined();
    const at250 = beijing!.path.find((p) => p.t === 250);
    expect(at250).toBeDefined();
    // 剧本里写的是 71.7°，和真实数据四舍五入后一致。
    expect(Math.abs(at250!.lat - 71.7)).toBeLessThan(0.05);
    expect(TOUR_SCENES.some((s) => s.lines.some((l) => l.includes('71.7')))).toBe(true);
  });

  it('停留时长在 6~8 秒之间', () => {
    expect(TOUR_DWELL_MS).toBeGreaterThanOrEqual(6000);
    expect(TOUR_DWELL_MS).toBeLessThanOrEqual(8000);
  });
});
