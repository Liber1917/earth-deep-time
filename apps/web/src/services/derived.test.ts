/**
 * 纬向剖线数据的校验测试（ADR-015：面板上的附加功能跟着 Aurica 走，数据按情景分放）。
 */

import { describe, expect, it } from 'vitest';
import { validateZonalProfileFile } from './derived';

const entry = (timeMa: number) => ({ time_ma: timeMa, lat: [85, 0, -85], tsurf: [-20, 28, -20] });

describe('validateZonalProfileFile', () => {
  it('按情景取剖线：有本地气候的情景在，没有的不在', () => {
    const file = validateZonalProfileFile({
      unit: 'C',
      note: '纬带年平均地表气温',
      scenarios: {
        aurica_v1: { scenario_id: 'aurica_v1', profile: [entry(200), entry(225)] },
        paleomap_v1: { scenario_id: 'paleomap_v1', profile: [entry(50)] },
      },
    });
    expect(Object.keys(file.scenarios).sort()).toEqual(['aurica_v1', 'paleomap_v1']);
    expect(file.scenarios.aurica_v1.profile.map((e) => e.timeMa)).toEqual([200, 225]);
    expect(file.scenarios.aurica_v1.scenarioId).toBe('aurica_v1');
    expect(file.unit).toBe('C');
  });

  it('一个情景都没有也算合法数据，只是什么都不画', () => {
    const file = validateZonalProfileFile({ scenarios: {} });
    expect(file.scenarios).toEqual({});
    expect(file.unit).toBe('C');
  });

  it('情景里的 profile 可以是空的，文件缺 scenarios 才算坏数据', () => {
    expect(validateZonalProfileFile({ scenarios: { amasia_v1: { profile: [] } } }).scenarios.amasia_v1.profile).toEqual([]);
    expect(() => validateZonalProfileFile({ scenario_id: 'paleomap_v1', profile: [] })).toThrow(/缺少 scenarios/);
    expect(() => validateZonalProfileFile({ scenarios: { x: { profile: '没有' } } })).toThrow(/profile 不是数组/);
  });

  it('纬度和温度的个数对不上就算坏数据', () => {
    expect(() => validateZonalProfileFile({ scenarios: { x: { profile: [{ time_ma: 1, lat: [1, 2], tsurf: [3] }] } } })).toThrow(
      /长度不一致/,
    );
  });
});
