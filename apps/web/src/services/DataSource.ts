/**
 * 数据来源接口。真实资产走 HTTP（/timeline/... 等），占位数据在 dev/ 里另有一份实现。
 * 界面只认这个接口，不知道数据从哪来。
 */

import {
  ClampToEdgeWrapping,
  RepeatWrapping,
  SRGBColorSpace,
  Texture,
  TextureLoader,
  type LoadingManager,
} from 'three';
import type { ScenarioId } from '../types/app';
import type { ScenarioMeta, Snapshot, Timeline } from '../types/contract';
import { isLayerStatus } from '../logic/labels';
import { metaUrl, snapshotUrl, timelineUrl } from '../logic/urls';
import { fetchJson } from './fetchJson';

export interface DataSource {
  readonly mode: 'http' | 'placeholder';
  loadTimeline(scenarioId: ScenarioId): Promise<Timeline>;
  /** 只对有数据的时间调用。 */
  loadSnapshot(scenarioId: ScenarioId, timeMa: number): Promise<Snapshot>;
  /** 只对有数据的时间调用。0 Ma 取 modern/terrain_meta.json。
   *  variant 是地形版本（"ctrl"/"pd"，mtns 主版本不传），走 variants/<variant>/<time>/meta.json。 */
  loadMeta(scenarioId: ScenarioId, timeMa: number, variant?: string): Promise<ScenarioMeta>;
  /** 取贴图。失败时 reject，错误信息是中文。 */
  loadTexture(url: string): Promise<Texture>;
}

// ---------- 轻量校验：只检查界面依赖的字段 ----------

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v);
}

function fail(what: string): never {
  throw new Error(what);
}

export function validateTimeline(raw: unknown): Timeline {
  if (!isObject(raw)) fail('顶层不是对象');
  if (!Array.isArray(raw.points)) fail('缺少 points 数组');
  for (const p of raw.points) {
    if (!isObject(p)) fail('points 里有不是对象的项');
    if (typeof p.time_ma !== 'number') fail('point 缺少 time_ma');
    if (typeof p.status !== 'string' || !isLayerStatus(p.status)) fail(`point 的 status 不认识：${String(p.status)}`);
    if (!Array.isArray(p.layers) || p.layers.some((l) => typeof l !== 'string')) fail('point 的 layers 不是字符串数组');
  }
  return raw as unknown as Timeline;
}

export function validateSnapshot(raw: unknown): Snapshot {
  if (!isObject(raw)) fail('顶层不是对象');
  if (typeof raw.scenario_id !== 'string') fail('缺少 scenario_id');
  if (typeof raw.time_ma !== 'number') fail('缺少 time_ma');
  if (!isObject(raw.layer_status)) fail('缺少 layer_status');
  for (const [layer, status] of Object.entries(raw.layer_status)) {
    if (typeof status !== 'string' || !isLayerStatus(status)) fail(`layer_status.${layer} 的状态不认识：${String(status)}`);
  }
  if (!Array.isArray(raw.provenance_refs)) fail('缺少 provenance_refs');
  if (raw.assets !== undefined && !isObject(raw.assets)) fail('assets 不是对象');
  return raw as unknown as Snapshot;
}

export function validateMeta(raw: unknown): ScenarioMeta {
  if (!isObject(raw)) fail('顶层不是对象');
  if (!isObject(raw.layers)) fail('缺少 layers');
  for (const [id, layer] of Object.entries(raw.layers)) {
    if (!isObject(layer)) fail(`layers.${id} 不是对象`);
    if (typeof layer.asset !== 'string') fail(`layers.${id}.asset 不是字符串`);
    if (typeof layer.label_zh !== 'string') fail(`layers.${id}.label_zh 不是字符串`);
    if (typeof layer.status !== 'string' || !isLayerStatus(layer.status)) fail(`layers.${id}.status 不认识`);
    if (!Array.isArray(layer.legend) || layer.legend.length === 0) fail(`layers.${id}.legend 是空的`);
    for (const stop of layer.legend) {
      if (!isObject(stop) || typeof stop.value !== 'number' || !Array.isArray(stop.color)) {
        fail(`layers.${id}.legend 里有不合格的控制点`);
      }
    }
  }
  return raw as unknown as ScenarioMeta;
}

// ---------- 真实资产 ----------

/**
 * 从 datasets/web/ 读文件。地址以 "/" 开头，所以应用要挂在站点根目录。
 * 贴图按地址缓存，拖回去时不重新下载。
 */
export class HttpDataSource implements DataSource {
  readonly mode = 'http' as const;
  private readonly timelineCache = new Map<ScenarioId, Promise<Timeline>>();
  private readonly metaCache = new Map<string, Promise<ScenarioMeta>>();
  private readonly textureCache = new Map<string, Promise<Texture>>();
  private readonly loader: TextureLoader;

  constructor(manager?: LoadingManager) {
    this.loader = new TextureLoader(manager);
  }

  loadTimeline(scenarioId: ScenarioId): Promise<Timeline> {
    const cached = this.timelineCache.get(scenarioId);
    if (cached) return cached;
    const url = timelineUrl(scenarioId);
    // 失败不缓存，这样"重试"能再发一次请求。
    const pending = fetchJson(url, validateTimeline).catch((err: unknown) => {
      this.timelineCache.delete(scenarioId);
      throw err;
    });
    this.timelineCache.set(scenarioId, pending);
    return pending;
  }

  loadSnapshot(scenarioId: ScenarioId, timeMa: number): Promise<Snapshot> {
    return fetchJson(snapshotUrl(scenarioId, timeMa), validateSnapshot);
  }

  loadMeta(scenarioId: ScenarioId, timeMa: number, variant?: string): Promise<ScenarioMeta> {
    // 按地址缓存：地形版本来回切换时（mtns↔ctrl↔pd）不重复发请求。
    const url = metaUrl(scenarioId, timeMa, variant);
    const cached = this.metaCache.get(url);
    if (cached) return cached;
    const pending = fetchJson(url, validateMeta).catch((err: unknown) => {
      this.metaCache.delete(url);
      throw err;
    });
    this.metaCache.set(url, pending);
    return pending;
  }

  loadTexture(url: string): Promise<Texture> {
    const cached = this.textureCache.get(url);
    if (cached) return cached;
    const pending = this.loader.loadAsync(url).then((texture) => {
      prepareTexture(texture);
      return texture;
    }).catch((err: unknown) => {
      this.textureCache.delete(url);
      // TextureLoader 失败时传进来的是一个 Event，不是 Error，没有可读的信息。
      const detail = err instanceof Error && err.message ? err.message : '文件可能不存在，或者不是能解码的图片。';
      throw new Error(`贴图加载失败：${url}。${detail}`);
    });
    this.textureCache.set(url, pending);
    return pending;
  }
}

/** 贴图约定：等距圆柱投影，第 0 行在最北。SphereGeometry 默认方向就是它，不旋转球体。 */
export function prepareTexture(texture: Texture): Texture {
  texture.colorSpace = SRGBColorSpace;
  // 左右边缘首尾相接，经度 0 度贴在 +X 方向。
  texture.wrapS = RepeatWrapping;
  texture.wrapT = ClampToEdgeWrapping;
  texture.needsUpdate = true;
  return texture;
}
