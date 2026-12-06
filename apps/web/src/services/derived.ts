/**
 * derived/ 下的推导数据。陆占比、板块速度、城市漂移是 paleomap_v1 的派生产品（来自它的已发表板块模型）；
 * 纬向剖线按情景分放，哪个情景有本地气候就有哪个（compare_sets 也跨情景）。
 * 内容已在管线里生成并核对过；这里只做界面需要的轻量校验和取数。
 */

import type { ScenarioId } from '../types/app';
import { fetchJson } from './fetchJson';

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v);
}

function num(x: unknown): number {
  if (typeof x !== 'number' || !Number.isFinite(x)) throw new Error('数值字段缺失或不是数字');
  return x;
}

function numArray(v: unknown, name: string): number[] {
  if (!Array.isArray(v) || v.some((x) => typeof x !== 'number')) throw new Error(`${name} 不是数字数组`);
  return v;
}

// ---------- 陆占比 ----------

export interface LandFractionPoint {
  timeMa: number;
  landFraction: number;
}

export interface LandFraction {
  scenarioId: string;
  unit: string;
  note: string;
  series: LandFractionPoint[];
}

export function validateLandFraction(raw: unknown): LandFraction {
  if (!isObject(raw)) throw new Error('顶层不是对象');
  if (typeof raw.scenario_id !== 'string') throw new Error('缺少 scenario_id');
  if (!Array.isArray(raw.series) || raw.series.length === 0) throw new Error('series 是空的');
  const series = raw.series.map((p) => {
    if (!isObject(p)) throw new Error('series 里有不是对象的项');
    return { timeMa: num(p.time_ma), landFraction: num(p.land_fraction) };
  });
  return {
    scenarioId: raw.scenario_id,
    unit: typeof raw.unit === 'string' ? raw.unit : 'fraction',
    note: typeof raw.note === 'string' ? raw.note : '',
    series,
  };
}

// ---------- 板块速度 ----------

export interface PlateArrow {
  plate: number;
  lon: number;
  lat: number;
  ve: number;
  vn: number;
  speed: number;
}

export interface PlateVelocityFrame {
  timeMa: number;
  arrows: PlateArrow[];
}

export interface PlateVelocities {
  scenarioId: string;
  unit: string;
  note: string;
  frames: PlateVelocityFrame[];
}

export function validatePlateVelocities(raw: unknown): PlateVelocities {
  if (!isObject(raw)) throw new Error('顶层不是对象');
  if (typeof raw.scenario_id !== 'string') throw new Error('缺少 scenario_id');
  if (!Array.isArray(raw.frames)) throw new Error('frames 不是数组');
  const frames = raw.frames.map((f) => {
    if (!isObject(f)) throw new Error('frames 里有不是对象的项');
    const timeMa = num(f.time_ma);
    if (!Array.isArray(f.arrows)) throw new Error('arrows 不是数组');
    const arrows = f.arrows.map((a) => {
      if (!isObject(a)) throw new Error('arrows 里有不是对象的项');
      return { plate: num(a.plate), lon: num(a.lon), lat: num(a.lat), ve: num(a.ve), vn: num(a.vn), speed: num(a.speed) };
    });
    return { timeMa, arrows };
  });
  return {
    scenarioId: raw.scenario_id,
    unit: typeof raw.unit === 'string' ? raw.unit : 'cm/yr',
    note: typeof raw.note === 'string' ? raw.note : '',
    frames,
  };
}

// ---------- 纬向温度剖线 ----------

export interface ZonalProfileEntry {
  timeMa: number;
  lat: number[];
  tsurf: number[];
}

/** 一个情景的纬向剖线。profile 可以是空数组，界面不画图。 */
export interface ZonalProfile {
  scenarioId: string;
  profile: ZonalProfileEntry[];
}

/** derived/zonal_profile.json：按情景分开放。没有本地气候的情景不在 scenarios 里，
 *  所以这张小图跟着哪个情景走，只看数据，不看写死的情景名单（2026-12-06 之前只给 PALEOMAP 画）。 */
export interface ZonalProfileFile {
  unit: string;
  note: string;
  scenarios: Record<string, ZonalProfile>;
}

export function validateZonalProfileFile(raw: unknown): ZonalProfileFile {
  if (!isObject(raw)) throw new Error('顶层不是对象');
  if (!isObject(raw.scenarios)) throw new Error('缺少 scenarios');
  const scenarios: Record<string, ZonalProfile> = {};
  for (const [key, value] of Object.entries(raw.scenarios)) {
    if (!isObject(value)) throw new Error(`scenarios.${key} 不是对象`);
    if (!Array.isArray(value.profile)) throw new Error(`scenarios.${key} 的 profile 不是数组`);
    const profile = value.profile.map((e) => {
      if (!isObject(e)) throw new Error('profile 里有不是对象的项');
      const lat = numArray(e.lat, 'lat');
      const tsurf = numArray(e.tsurf, 'tsurf');
      if (lat.length !== tsurf.length) throw new Error('lat 和 tsurf 长度不一致');
      return { timeMa: num(e.time_ma), lat, tsurf };
    });
    scenarios[key] = { scenarioId: typeof value.scenario_id === 'string' ? value.scenario_id : key, profile };
  }
  return {
    unit: typeof raw.unit === 'string' ? raw.unit : 'C',
    note: typeof raw.note === 'string' ? raw.note : '',
    scenarios,
  };
}

// ---------- 城市漂移轨迹 ----------

export interface DriftPoint {
  t: number;
  lon: number;
  lat: number;
}

export interface DriftCity {
  name: string;
  modernLon: number;
  modernLat: number;
  path: DriftPoint[];
}

export interface DriftPaths {
  note: string;
  cities: DriftCity[];
}

export function validateDriftPaths(raw: unknown): DriftPaths {
  if (!isObject(raw)) throw new Error('顶层不是对象');
  if (!Array.isArray(raw.cities) || raw.cities.length === 0) throw new Error('cities 是空的');
  const cities = raw.cities.map((c) => {
    if (!isObject(c)) throw new Error('cities 里有不是对象的项');
    if (typeof c.name !== 'string') throw new Error('城市缺名字');
    if (!Array.isArray(c.path) || c.path.length === 0) throw new Error(`${String(c.name)} 的 path 是空的`);
    const path = c.path.map((p) => {
      if (!isObject(p)) throw new Error('path 里有不是对象的项');
      return { t: num(p.t), lon: num(p.lon), lat: num(p.lat) };
    });
    return {
      name: c.name,
      modernLon: num(c.modern_lon),
      modernLat: num(c.modern_lat),
      path,
    };
  });
  return { note: typeof raw.note === 'string' ? raw.note : '', cities };
}

// ---------- 三情景并排 ----------

export interface CompareSet {
  scenarioId: ScenarioId;
  timeMa: number;
}

export interface CompareSets {
  note: string;
  sets: CompareSet[];
}

export function validateCompareSets(raw: unknown): CompareSets {
  if (!isObject(raw)) throw new Error('顶层不是对象');
  if (!Array.isArray(raw.sets) || raw.sets.length === 0) throw new Error('sets 是空的');
  const sets = raw.sets.map((s) => {
    if (!isObject(s)) throw new Error('sets 里有不是对象的项');
    if (typeof s.scenario_id !== 'string') throw new Error('缺少 scenario_id');
    return { scenarioId: s.scenario_id as ScenarioId, timeMa: num(s.time_ma) };
  });
  return { note: typeof raw.note === 'string' ? raw.note : '', sets };
}

// ---------- 取数 ----------

export function derivedUrl(fileName: string): string {
  const BASE = import.meta.env.BASE_URL;
  const path = fileName.replace(/^\//, '');
  return path.startsWith(BASE) ? path : `${BASE}${path}`;
}

export function loadLandFraction(): Promise<LandFraction> {
  return fetchJson(derivedUrl('derived/land_fraction.json'), validateLandFraction);
}

export function loadPlateVelocities(): Promise<PlateVelocities> {
  return fetchJson(derivedUrl('derived/plate_velocities.json'), validatePlateVelocities);
}

export function loadZonalProfileFile(): Promise<ZonalProfileFile> {
  return fetchJson(derivedUrl('derived/zonal_profile.json'), validateZonalProfileFile);
}

export function loadDriftPaths(): Promise<DriftPaths> {
  return fetchJson(derivedUrl('derived/drift_paths.json'), validateDriftPaths);
}

export function loadCompareSets(): Promise<CompareSets> {
  return fetchJson(derivedUrl('derived/compare_sets.json'), validateCompareSets);
}
