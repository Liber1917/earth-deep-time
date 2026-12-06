/**
 * 泳道图的数据测试。直接读 datasets/web/timeline/ 下的真实 JSON，
 * 对出"实心点 = timeline 里每个 point × layer"这条规则，防止逻辑和真实数据脱节。
 */

import { readdirSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { COVERAGE_LAYERS, HOLLOW_MARKS, coverageDots, hollowMarksInRange } from './coverage';
import { LAYER_IDS } from '../types/app';
import type { Timeline } from '../types/contract';

const TIMELINE_DIR = fileURLToPath(new URL('../../../../datasets/web/timeline', import.meta.url));

/** 已知事实：各情景 timeline 里的实心点总数（2026-12-06，ADR-015：气候主要给 Aurica 路线做，
 *  而且只做了靠近 250 Ma 的三个时刻；算完的全部上网）。每帧气候是 5 颗实心点：
 *  地表气温、降水、雪冰覆盖、植被、气候分区。三条路线的气候都齐了。 */
const KNOWN_DOT_COUNTS: Record<string, number> = {
  'amasia_v1.json': 204, // terrain@0 + 1..199 每年的地形（路线假设）+ 终点 200 的四层；这条路线不做气候
  // terrain 每 1 Ma 一颗（0..250），加 3 帧 × 5 层气候（175、200、225 Ma）
  'aurica_v1.json': 269,
  // terrain 每 1 Ma 一颗（0..250），加 6 帧 × 5 层气候（25、50、75、125、150、250 Ma）
  'paleomap_v1.json': 281,
};

describe('coverageDots 和真实 timeline JSON 一致', () => {
  const files = readdirSync(TIMELINE_DIR).filter((f) => f.endsWith('.json'));

  it('datasets/web/timeline/ 下是三份情景', () => {
    expect(files.sort()).toEqual(['amasia_v1.json', 'aurica_v1.json', 'paleomap_v1.json']);
  });

  it('timeline 为 null 时不推空心点也不炸', () => {
    expect(coverageDots(null)).toEqual([]);
  });

  it('point.layer_status 有每层状态时优先用它（paleomap 气候帧的混合状态点）', () => {
    const timeline = {
      scenario_id: 'paleomap_v1',
      scenario_version: '1',
      time_unit: 'Ma_after_present',
      max_time_ma: 250,
      points: [
        {
          time_ma: 50,
          status: 'scenario_based',
          layers: ['terrain', 'tsurf'],
          layer_status: { terrain: 'scenario_based', tsurf: 'internal_simulation' },
        },
      ],
    } as unknown as Timeline;
    const dots = coverageDots(timeline);
    expect(dots.find((d) => d.layer === 'terrain')?.status).toBe('scenario_based');
    expect(dots.find((d) => d.layer === 'tsurf')?.status).toBe('internal_simulation');
  });

  it('point.layer_status 缺某一层时，那一层落到 point.status', () => {
    const timeline = {
      scenario_id: 'x',
      scenario_version: '1',
      time_unit: 'Ma_after_present',
      max_time_ma: 250,
      points: [
        {
          time_ma: 10,
          status: 'scenario_based',
          layers: ['terrain', 'tsurf'],
          layer_status: { tsurf: 'internal_simulation' },
        },
      ],
    } as unknown as Timeline;
    const dots = coverageDots(timeline);
    expect(dots.find((d) => d.layer === 'terrain')?.status).toBe('scenario_based');
    expect(dots.find((d) => d.layer === 'tsurf')?.status).toBe('internal_simulation');
  });

  for (const file of files) {
    it(`${file}：每个 point × layer 都有一颗实心点，数量符合已知事实`, () => {
      const timeline = JSON.parse(readFileSync(`${TIMELINE_DIR}/${file}`, 'utf8')) as Timeline;
      const dots = coverageDots(timeline);
      // 期望集合直接从原始 JSON 现算（按每层状态优先的同一规则独立复算），和实现互相对照。
      const expected = timeline.points.flatMap((p) =>
        p.layers.map((layer) => ({
          timeMa: p.time_ma,
          layer,
          status: p.layer_status?.[layer] ?? p.status,
        })),
      );
      expect(dots).toHaveLength(expected.length);
      for (const exp of expected) {
        expect(dots).toContainEqual(exp);
      }
      expect(dots).toHaveLength(KNOWN_DOT_COUNTS[file]);
    });
  }

  it('paleomap_v1 的地形行中段也有实心点（不再是空心点）', () => {
    const timeline = JSON.parse(readFileSync(`${TIMELINE_DIR}/paleomap_v1.json`, 'utf8')) as Timeline;
    const dots = coverageDots(timeline).filter((d) => d.layer === 'terrain');
    for (const t of [50, 100, 150, 200]) {
      expect(dots.some((d) => d.timeMa === t)).toBe(true);
    }
  });
});

describe('hollowMarksInRange（空心点按情景时间范围过滤）', () => {
  it('Amasia（0–200）时 250 Ma 的 Farnsworth 空心点不画，现今气候保留', () => {
    const inRange = hollowMarksInRange(HOLLOW_MARKS, 200);
    expect(inRange).toHaveLength(3);
    expect(inRange.every((m) => m.timeMa <= 200)).toBe(true);
    expect(inRange.every((m) => m.layer !== 'terrain')).toBe(true);
  });

  it('Aurica/paleomap（0–250）时 6 颗全保留', () => {
    expect(hollowMarksInRange(HOLLOW_MARKS, 250)).toHaveLength(6);
  });

  it('时间范围只有 0 时，只剩现今气候的空心点', () => {
    expect(hollowMarksInRange(HOLLOW_MARKS, 0)).toHaveLength(3);
    expect(hollowMarksInRange(HOLLOW_MARKS, 0).every((m) => m.timeMa === 0)).toBe(true);
  });
});

describe('空心点', () => {
  it('泳道的行和图层选择器一一对应，空心点的 layer 都在其中，时间都在 0–250', () => {
    // 泳道图上点一下要能切到同一个图层，所以行必须就是界面上的图层，顺序也一样。
    expect(COVERAGE_LAYERS.map((l) => l.id)).toEqual([...LAYER_IDS]);
    const rowIds = COVERAGE_LAYERS.map((l) => l.id);
    for (const mark of HOLLOW_MARKS) {
      expect(rowIds).toContain(mark.layer);
      expect(mark.timeMa).toBeGreaterThanOrEqual(0);
      expect(mark.timeMa).toBeLessThanOrEqual(250);
    }
  });

  it('空心点共 6 颗：现今气候 3 加 Farnsworth 3；PALEOMAP 的地形空心已被 paleomap_v1 实心数据取代', () => {
    expect(HOLLOW_MARKS).toHaveLength(6);
    expect(HOLLOW_MARKS.filter((m) => m.layer === 'terrain')).toHaveLength(0);
    expect(HOLLOW_MARKS.filter((m) => m.title.includes('现今气候'))).toHaveLength(3);
    expect(HOLLOW_MARKS.filter((m) => m.title.includes('还没核实'))).toHaveLength(3);
  });

  it('空心点的悬停文案都不含糊其辞：都写清"还缺什么"', () => {
    for (const mark of HOLLOW_MARKS) {
      expect(mark.title).toMatch(/还没有|还没核实/);
    }
  });
});
