/**
 * 情景说明的文字测试（ADR-015：气候只给 Aurica 路线算，另外两条路线要在页面上交代）。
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

  it('说明里交代了两件事：这条路线没有气候，气候只给 Aurica 算', () => {
    expect(scenarioNoteZh('paleomap_v1')).toMatch(/没有做气候/);
    expect(scenarioNoteZh('paleomap_v1')).toMatch(/Aurica/);
    // Amasia 的终点一帧是论文里的模拟结果，这句要如实说出来，不能说成"什么气候都没有"
    expect(scenarioNoteZh('amasia_v1')).toMatch(/200 Ma/);
    expect(scenarioNoteZh('amasia_v1')).toMatch(/没有做气候/);
  });

  it('不认识的情景不给说明，也不报错', () => {
    expect(scenarioNoteZh('nonsense')).toBeUndefined();
  });
});
