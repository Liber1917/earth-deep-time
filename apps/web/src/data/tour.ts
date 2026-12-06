/**
 * 导览模式剧本。六幕，每幕把面板切到一个预置状态，帮非专业评审快速看懂。
 *
 * 文案的事实全部来自仓库内核实过的材料（2026-12-01 核对）：
 * - ETOPO 2022：modern/terrain_meta.json 的 provenance（NOAA，观测基线）。
 * - PALEOMAP 路线 / 板块刚性搬运：scenarios/paleomap_v1.yaml 与 drift_paths.json 的 note。
 * - 北京 250 Ma ≈ 北纬 71.7°：drift_paths.json 的 cities.path。
 * - 超大陆增温：docs/science/climate-reconciliation-report.md 第 6 节（Aurica 减现代对照的全球年均温：
 *   论文 +7.06°C，本地模拟 +9.55°C。2026-12-06 重写对账后更正，以前写的 +7.45°C 出自作废的对账）。
 * - Aurica 低纬超大陆：scenarios/aurica_v1.yaml 的 assumptions。
 * - 季节南北半球相反：2026-11-29 起逐月贴图的目检结论（1 月北冷、7 月北暖）。
 * 改文案前先回这些材料核对，不要凭记忆写数字。
 */

import type { LayerId, ScenarioId } from '../types/app';

export interface TourSceneApply {
  scenario?: ScenarioId;
  timeMa?: number;
  layer?: LayerId;
  /** 逐月视图；null 是年均。 */
  month?: number | null;
  monthPlaying?: boolean;
  showDrift?: boolean;
  showArrows?: boolean;
  compareMode?: 'off' | 'triple';
  openProvenance?: boolean;
}

export interface TourScene {
  id: string;
  title: string;
  /** 2~3 句短文案，每句一条。 */
  lines: string[];
  apply: TourSceneApply;
}

/** 每幕停留时长（毫秒）。最后一幕不自动前进，等用户退出。 */
export const TOUR_DWELL_MS = 7000;

export const TOUR_SCENES: TourScene[] = [
  {
    id: 'present',
    title: '现今基线',
    lines: [
      '0 Ma 就是现在。',
      '地形来自 NOAA 的 ETOPO 2022 模型，是观测数据，不是模拟。',
      '右侧信息面板里，每个图层的来源和许可都能查。',
    ],
    apply: {
      scenario: 'aurica_v1',
      timeMa: 0,
      layer: 'terrain',
      month: null,
      monthPlaying: false,
      showDrift: false,
      showArrows: false,
      compareMode: 'off',
      openProvenance: false,
    },
  },
  {
    id: 'drift',
    title: '大陆在动',
    lines: [
      '大陆一直在动：PALEOMAP 路线按板块模型，把大陆摆到 2.5 亿年里的每个位置。',
      '白色轨迹是八个现代城市随板块漂移的路线，圆点是它们此刻的位置。',
      '照这条路线，北京 250 Ma 时会在北纬 71.7°。',
    ],
    apply: {
      scenario: 'paleomap_v1',
      timeMa: 150,
      layer: 'terrain',
      month: null,
      monthPlaying: false,
      showDrift: true,
      showArrows: false,
      compareMode: 'off',
      openProvenance: false,
    },
  },
  {
    id: 'seasons',
    title: '季节差异',
    lines: [
      '气候是逐月模拟的，现在正在自动播放全年。',
      '季节南北半球是反的：1 月北半球冰封，7 月轮到南半球。',
    ],
    apply: {
      scenario: 'paleomap_v1',
      timeMa: 50,
      layer: 'tsurf',
      month: 1,
      monthPlaying: true,
      showDrift: false,
      showArrows: false,
      compareMode: 'off',
      openProvenance: false,
    },
  },
  {
    id: 'supercontinent',
    title: '超大陆时刻',
    lines: [
      'Aurica 情景：2.5 亿年后，大陆聚成一块低纬超大陆。',
      '比现在暖：论文算出高 7°C，本地模拟算出高 9.5°C。',
    ],
    apply: {
      scenario: 'aurica_v1',
      timeMa: 250,
      layer: 'tsurf',
      month: null,
      monthPlaying: false,
      showDrift: false,
      showArrows: false,
      compareMode: 'off',
      openProvenance: false,
    },
  },
  {
    id: 'three',
    title: '三种未来并排',
    lines: [
      '同一段未来，三种大陆格局：Aurica、Amasia、PALEOMAP 路线，各自独立成套数据。',
      '并排一看，超大陆位置和气候的差异很直接。',
    ],
    apply: {
      scenario: 'aurica_v1',
      timeMa: 250,
      layer: 'tsurf',
      month: null,
      monthPlaying: false,
      showDrift: false,
      showArrows: false,
      compareMode: 'triple',
      openProvenance: false,
    },
  },
  {
    id: 'trust',
    title: '数据可信度',
    lines: [
      '每个图层都标着来源类型：观测基线、已发表模拟，还是本地模拟。',
      '时间轴下方的泳道画出哪些时间有数据；点开圆点能看到出处、假设和警告。',
      '没数据的时间就如实说"没有数据"，不会偷偷换成邻近的时间。',
    ],
    apply: {
      scenario: 'paleomap_v1',
      timeMa: 50,
      layer: 'snowice',
      month: null,
      monthPlaying: false,
      showDrift: false,
      showArrows: false,
      compareMode: 'off',
      openProvenance: true,
    },
  },
];
