/**
 * 情景说明的文字测试（ADR-015：三条路线的气候都只做了一部分，页面上各自交代做到哪一步）。
 */

import { describe, expect, it } from 'vitest';
import { SCENARIO_IDS } from '../types/app';
import { SCENARIO_NOTES_ZH, scenarioLabelZh, scenarioNoteZh } from './labels';

describe('情景说明', () => {
  it('三条路线都有名字，也都有说明', () => {
    for (const id of SCENARIO_IDS) {
      expect(scenarioLabelZh(id)).not.toBe(id);
      expect(scenarioNoteZh(id)).toBeTruthy();
    }
    expect(Object.keys(SCENARIO_NOTES_ZH).sort()).toEqual([...SCENARIO_IDS].sort());
  });

  it('每句说明都交代了"其余时刻没有做"', () => {
    for (const id of SCENARIO_IDS) expect(scenarioNoteZh(id)).toMatch(/没有做/);
  });

  it('说法和实际情况对得上：Aurica 只有靠近 250 Ma 的三个时刻，PALEOMAP 有 6 个时刻，Amasia 只有终点一帧是论文里的模拟', () => {
    expect(scenarioNoteZh('aurica_v1')).toMatch(/175、200、225/);
    expect(scenarioNoteZh('paleomap_v1')).toMatch(/只做了一部分/);
    expect(scenarioNoteZh('paleomap_v1')).toMatch(/25、50、75、125、150、250/);
    expect(scenarioNoteZh('paleomap_v1')).not.toMatch(/没有做气候/);
    expect(scenarioNoteZh('amasia_v1')).toMatch(/200 Ma/);
    expect(scenarioNoteZh('amasia_v1')).toMatch(/其余时刻没有做气候/);
    expect(scenarioNoteZh('amasia_v1')).toMatch(/Aurica/);
  });

  it('不认识的情景不给说明，也不报错', () => {
    expect(scenarioNoteZh('nonsense')).toBeUndefined();
  });
});
