/**
 * 占位数据。形状和 datasets/web/ 下的 JSON 完全一致，内容是编的。
 * 只在 USE_PLACEHOLDER 打开时使用（见 dev/index.ts）。真实数据路径不经过这里。
 *
 * 色标控制点抄自 science/colormap.py，这样图例看起来和真的一样；
 * 数值、来源、假设、警告全是占位文字，不是科学数据。
 */

import type { ScenarioMeta, Snapshot, Timeline } from '../types/contract';

const PLACEHOLDER_PROVENANCE = {
  dataset_id: 'placeholder',
  title: '占位数据（不是真实来源）',
  citation: '占位：这里没有真实的论文引用。',
  license: '占位：没有真实许可证。',
  landing_page: '',
  doi: '',
  source_file: '（占位，没有源文件）',
  source_sha256: '',
  members: ['placeholder/member_a.nc', 'placeholder/member_b.nc'],
};

const PLACEHOLDER_ASSUMPTIONS = [
  '这是占位数据，用来在真实资产生成之前测试界面。',
  '这里的数值和颜色都是程序编的，不是科学数据。',
  '真实数据的假设会列在这里。每一条都是一句话。',
];

const PLACEHOLDER_WARNINGS = [
  '占位警告：真实资产还没有生成。现在看到的一切都是为了测试版式。',
];

/** 两个情景的时间轴。只有列出的时间有数据，和真实管线一样。 */
export const PLACEHOLDER_TIMELINES: Record<string, Timeline> = {
  aurica_v1: {
    scenario_id: 'aurica_v1',
    scenario_version: '1',
    time_unit: 'Ma_after_present',
    max_time_ma: 250,
    points: [
      { time_ma: 0, status: 'observed_baseline', layers: ['terrain'] },
      { time_ma: 250, status: 'published_simulation', layers: ['terrain', 'tsurf', 'prec', 'snowice'] },
    ],
  },
  amasia_v1: {
    scenario_id: 'amasia_v1',
    scenario_version: '1',
    time_unit: 'Ma_after_present',
    max_time_ma: 250,
    points: [
      { time_ma: 0, status: 'observed_baseline', layers: ['terrain'] },
      { time_ma: 200, status: 'published_simulation', layers: ['terrain', 'tsurf', 'prec', 'snowice'] },
    ],
  },
};

/** 键是 "<scenario_id>@<time_ma>"。只为有数据的时间提供。 */
export const PLACEHOLDER_SNAPSHOTS: Record<string, Snapshot> = {
  'aurica_v1@0': {
    snapshot_id: 'aurica_v1@0',
    scenario_id: 'aurica_v1',
    scenario_version: '1',
    time_ma: 0,
    layer_status: {
      terrain: 'observed_baseline',
      tsurf: 'data_unavailable',
      prec: 'data_unavailable',
      snowice: 'data_unavailable',
      plate_boundaries: 'data_unavailable',
    },
    assets: { terrain: '/modern/terrain.png' },
    provenance_refs: ['https://doi.org/10.25921/fd45-gt74'],
    assumptions: PLACEHOLDER_ASSUMPTIONS,
    warnings: [],
  },
  'aurica_v1@250': {
    snapshot_id: 'aurica_v1@250',
    scenario_id: 'aurica_v1',
    scenario_version: '1',
    time_ma: 250,
    layer_status: {
      terrain: 'published_simulation',
      tsurf: 'published_simulation',
      prec: 'published_simulation',
      snowice: 'published_simulation',
      plate_boundaries: 'data_unavailable',
    },
    assets: {
      terrain: '/scenarios/aurica_v1/250/terrain.png',
      tsurf: '/scenarios/aurica_v1/250/tsurf.png',
      prec: '/scenarios/aurica_v1/250/prec.png',
      snowice: '/scenarios/aurica_v1/250/snowice.png',
    },
    provenance_refs: ['https://doi.org/10.1029/2021GC009983', 'https://doi.org/10.17605/OSF.IO/4YXNK'],
    assumptions: [...PLACEHOLDER_ASSUMPTIONS, '占位：这个时间点的说明。真实数据这里是情景文件里的备注。'],
    warnings: [],
  },
  'amasia_v1@0': {
    snapshot_id: 'amasia_v1@0',
    scenario_id: 'amasia_v1',
    scenario_version: '1',
    time_ma: 0,
    layer_status: {
      terrain: 'observed_baseline',
      tsurf: 'data_unavailable',
      prec: 'data_unavailable',
      snowice: 'data_unavailable',
      plate_boundaries: 'data_unavailable',
    },
    assets: { terrain: '/modern/terrain.png' },
    provenance_refs: ['https://doi.org/10.25921/fd45-gt74'],
    assumptions: PLACEHOLDER_ASSUMPTIONS,
    warnings: [],
  },
  'amasia_v1@200': {
    snapshot_id: 'amasia_v1@200',
    scenario_id: 'amasia_v1',
    scenario_version: '1',
    time_ma: 200,
    layer_status: {
      terrain: 'published_simulation',
      tsurf: 'published_simulation',
      prec: 'published_simulation',
      snowice: 'published_simulation',
      plate_boundaries: 'data_unavailable',
    },
    assets: {
      terrain: '/scenarios/amasia_v1/200/terrain.png',
      tsurf: '/scenarios/amasia_v1/200/tsurf.png',
      prec: '/scenarios/amasia_v1/200/prec.png',
      snowice: '/scenarios/amasia_v1/200/snowice.png',
    },
    provenance_refs: ['https://doi.org/10.1029/2021GC009983', 'https://doi.org/10.17605/OSF.IO/4YXNK'],
    assumptions: [...PLACEHOLDER_ASSUMPTIONS, '占位：这个时间点的说明。真实数据这里是情景文件里的备注。'],
    warnings: PLACEHOLDER_WARNINGS,
  },
};

const TERRAIN_LEGEND = [
  { value: -8000, color: [0, 6, 40] },
  { value: -4000, color: [8, 40, 96] },
  { value: -1000, color: [24, 96, 150] },
  { value: -200, color: [70, 160, 190] },
  { value: 0, color: [150, 205, 215] },
  { value: 250, color: [92, 150, 70] },
  { value: 1000, color: [168, 152, 86] },
  { value: 2500, color: [140, 104, 70] },
  { value: 4500, color: [160, 150, 140] },
  { value: 8848, color: [250, 250, 250] },
];

const TSURF_LEGEND = [
  { value: -35, color: [58, 30, 110] },
  { value: -20, color: [70, 100, 190] },
  { value: -10, color: [120, 175, 225] },
  { value: -0.001, color: [225, 238, 245] },
  { value: 0, color: [238, 235, 190] },
  { value: 10, color: [170, 205, 110] },
  { value: 20, color: [235, 190, 70] },
  { value: 30, color: [215, 100, 45] },
  { value: 40, color: [150, 30, 30] },
];

const PREC_LEGEND = [
  { value: 0, color: [250, 246, 236] },
  { value: 1, color: [214, 236, 226] },
  { value: 2, color: [168, 208, 228] },
  { value: 4, color: [96, 165, 218] },
  { value: 7, color: [44, 95, 185] },
  { value: 10, color: [22, 30, 100] },
];

const SNOW_COLOUR: [number, number, number] = [245, 248, 255];

/** 0 Ma 的元数据，对应 modern/terrain_meta.json。 */
export const PLACEHOLDER_MODERN_META: ScenarioMeta = {
  scenario_id: 'modern',
  time_ma: 0,
  status: 'observed_baseline',
  resolution: '占位：现今地形分辨率。',
  layers: {
    terrain: {
      asset: 'terrain.png',
      label_zh: '地形高度',
      units: 'm',
      status: 'observed_baseline',
      legend: TERRAIN_LEGEND,
      min: -8000,
      max: 6000,
    },
  },
  assumptions: PLACEHOLDER_ASSUMPTIONS,
  warnings: [],
  provenance: PLACEHOLDER_PROVENANCE,
};

function endpointMeta(scenarioId: string, timeMa: number): ScenarioMeta {
  return {
    scenario_id: scenarioId,
    time_ma: timeMa,
    status: 'published_simulation',
    resolution: '占位：4°×5°（全球 72×46 格）',
    layers: {
      terrain: {
        asset: 'terrain.png',
        label_zh: '地形高度',
        units: null,
        units_note: '占位：文件里没有写单位。',
        status: 'published_simulation',
        legend: TERRAIN_LEGEND,
        min: -5000,
        max: 4000,
      },
      tsurf: {
        asset: 'tsurf.png',
        label_zh: '地表气温',
        units: 'C',
        status: 'published_simulation',
        legend: TSURF_LEGEND,
        global_mean: 20.56,
      },
      prec: {
        asset: 'prec.png',
        label_zh: '降水',
        units: 'mm/day',
        status: 'published_simulation',
        legend: PREC_LEGEND,
        global_mean: 3.14,
      },
      snowice: {
        asset: 'snowice.png',
        label_zh: '雪冰覆盖',
        units: '%',
        status: 'published_simulation',
        legend: [
          { value: 0, color: SNOW_COLOUR },
          { value: 100, color: SNOW_COLOUR },
        ],
        legend_note: '颜色不变，越白表示雪冰覆盖的比例越高，透明表示没有雪冰。',
        global_mean: 12.5,
      },
    },
    assumptions: PLACEHOLDER_ASSUMPTIONS,
    warnings: PLACEHOLDER_WARNINGS,
    provenance: PLACEHOLDER_PROVENANCE,
  };
}

/** 键是 "<scenario_id>@<time_ma>"。 */
export const PLACEHOLDER_METAS: Record<string, ScenarioMeta> = {
  'aurica_v1@0': PLACEHOLDER_MODERN_META,
  'amasia_v1@0': PLACEHOLDER_MODERN_META,
  'aurica_v1@250': endpointMeta('aurica_v1', 250),
  'amasia_v1@200': endpointMeta('amasia_v1', 200),
};
