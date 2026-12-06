/**
 * 情景说明的文字测试（ADR-015：气候主要给 Aurica 路线算，另外两条路线要在页面上交代各自有什么）。
 */

import { describe, expect, it } from 'vitest';
import { SCENARIO_IDS } from '../types/app';
import { SCENARIO_NOTES_ZH, scenarioLabelZh, scenarioNoteZh } from './labels';

describe('情景说明', () => {
  it('三条路线都有名字，只有 PALEOMAP 和 Amasia 有说明，Aurica 没有', () => {
    for (const id of SCENARIO_IDS) expect(scenarioLabelZh(id)).not.toBe(id);
    expect(Object.keys(SCENARIO_NOTES_ZH).sort()).toEqual(['amasia_v1', 'paleomap_v1']);
    expect(scenarioNoteZh('aurica_v1')).toBeUndefined();
  });

  it('两条说明都交代了气候主要给 Aurica 算', () => {
    for (const id of ['paleomap_v1', 'amasia_v1'] as const) {
      expect(scenarioNoteZh(id)).toMatch(/Aurica/);
      expect(scenarioNoteZh(id)).toMatch(/没有做/);
    }
  });

  it('说法和实际情况对得上：PALEOMAP 有 6 个时刻的气候，Amasia 只有终点一帧是论文里的模拟', () => {
    // PALEOMAP 算完的 6 片都放上了网，不能再说"没有做气候"
    expect(scenarioNoteZh('paleomap_v1')).toMatch(/只做了一部分/);
    expect(scenarioNoteZh('paleomap_v1')).not.toMatch(/没有做气候/);
    expect(scenarioNoteZh('paleomap_v1')).toMatch(/25、50、75、125、150、250/);
    expect(scenarioNoteZh('amasia_v1')).toMatch(/200 Ma/);
    expect(scenarioNoteZh('amasia_v1')).toMatch(/其余时刻没有做气候/);
  });

  it('不认识的情景不给说明，也不报错', () => {
    expect(scenarioNoteZh('nonsense')).toBeUndefined();
  });
});
