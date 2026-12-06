/**
 * 时间轴泳道图的行定义和"空心点"。
 *
 * 铁律：实心点 = 当前情景 timeline JSON 里真实存在的数据，一律从 timeline 推导，不写死；
 * 空心点 = 有公开来源但还没导入的全局事实，每条都写清来源和"还缺什么"。
 * 不许把"有来源未导入"画成"有数据"。
 */

import type { LayerStatus, Timeline } from '../types/contract';

/** 泳道的六行，和界面上能选的图层一一对应（顺序也一致）；哪一行没有数据就如实空着。 */
export interface CoverageLayer {
  id: 'terrain' | 'tsurf' | 'prec' | 'snowice' | 'vegetation' | 'koppen';
  nameZh: string;
}

export const COVERAGE_LAYERS: CoverageLayer[] = [
  { id: 'terrain', nameZh: '地形地貌' },
  { id: 'tsurf', nameZh: '地表气温' },
  { id: 'prec', nameZh: '降水' },
  { id: 'snowice', nameZh: '雪冰覆盖' },
  { id: 'vegetation', nameZh: '植被' },
  { id: 'koppen', nameZh: '气候分区' },
];

/** 空心点：有公开来源但还没导入。悬停文案说清"有什么、缺什么"。 */
export interface HollowMark {
  layer: CoverageLayer['id'];
  timeMa: number;
  title: string;
}

// 历史备注：PALEOMAP 的 7 颗地形空心点在 paleomap_v1 情景入库后删了（实心点取代）；
// 植被行的行尾说明（"没有找到植被数据来源"）在本地模拟植被上线后也删了。

export const HOLLOW_MARKS: HollowMark[] = [
  // 现今气候 0 Ma：Beck 柯本（DOI 10.1038/s41597-023-02549-6，数据 CC BY 4.0）、
  // ERA5（DOI 10.24381/cds.f17050d7）。来源已核实，数据未下载。
  ...(['tsurf', 'prec', 'snowice'] as const).map((layer) => ({
    layer,
    timeMa: 0,
    title: '有公开来源（现今气候），还没有导入',
  })),
  // Farnsworth et al. 2023（Nature Geoscience，DOI 10.1038/s41561-023-01259-3）
  // 的 250 Ma 气候模拟：论文存在，数据是否公开未核实。
  ...(['tsurf', 'prec', 'snowice'] as const).map((layer) => ({
    layer,
    timeMa: 250,
    title: '论文里有这个模拟，数据是否公开还没核实',
  })),
];

/** 泳道用的空心点：夹进当前情景的时间范围。Amasia 只到 200 Ma，250 Ma 的空心点
 *  （Farnsworth）不画——按百分比定位会甩出轨道、把页面撑出横向滚动。 */
export function hollowMarksInRange(marks: HollowMark[], maxTime: number): HollowMark[] {
  return marks.filter((m) => m.timeMa >= 0 && m.timeMa <= maxTime);
}

/** 实心点：某个时间真的有某一层的数据。 */
export interface CoverageDot {
  timeMa: number;
  layer: string;
  status: LayerStatus;
}

/** 从 timeline 推导实心点：每个 point × layer 一颗。空 timeline 返回空数组。
 *  一个点上几层状态不一样时（paleomap_v1 的气候是本地模拟、地形是情景重建），
 *  优先用 point.layer_status 里每层的真实状态，没有才落到 point.status。 */
export function coverageDots(timeline: Timeline | null): CoverageDot[] {
  if (!timeline) return [];
  const dots: CoverageDot[] = [];
  for (const point of timeline.points) {
    for (const layer of point.layers) {
      dots.push({ timeMa: point.time_ma, layer, status: point.layer_status?.[layer] ?? point.status });
    }
  }
  return dots.sort((a, b) => a.timeMa - b.timeMa || a.layer.localeCompare(b.layer));
}
