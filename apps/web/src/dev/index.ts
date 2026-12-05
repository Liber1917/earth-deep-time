/**
 * 占位数据源。只在 USE_PLACEHOLDER 打开时被动态 import（见 services/createDataSource.ts），
 * 所以默认构建里不会包含这个目录的任何代码。
 */

import type { Texture } from 'three';
import type { ScenarioId } from '../types/app';
import type { ScenarioMeta, Snapshot, Timeline } from '../types/contract';
import type { DataSource } from '../services/DataSource';
import { PLACEHOLDER_METAS, PLACEHOLDER_SNAPSHOTS, PLACEHOLDER_TIMELINES } from './placeholderData';
import { makePlaceholderTexture, parseAssetUrl } from './placeholderTextures';

/** 模拟一点网络延迟，好看到"加载中"的状态。 */
const FAKE_LATENCY_MS = 120;

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

export class PlaceholderDataSource implements DataSource {
  readonly mode = 'placeholder' as const;

  async loadTimeline(scenarioId: ScenarioId): Promise<Timeline> {
    await sleep(FAKE_LATENCY_MS);
    const timeline = PLACEHOLDER_TIMELINES[scenarioId];
    if (!timeline) throw new Error(`占位数据里没有情景 ${scenarioId}。`);
    return structuredClone(timeline);
  }

  async loadSnapshot(scenarioId: ScenarioId, timeMa: number): Promise<Snapshot> {
    await sleep(FAKE_LATENCY_MS);
    const snapshot = PLACEHOLDER_SNAPSHOTS[`${scenarioId}@${timeMa}`];
    if (!snapshot) throw new Error(`占位数据里没有 ${scenarioId} 在 ${timeMa} Ma 的快照。`);
    return structuredClone(snapshot);
  }

  async loadMeta(scenarioId: ScenarioId, timeMa: number, variant?: string): Promise<ScenarioMeta> {
    await sleep(FAKE_LATENCY_MS);
    // 变体（ctrl/pd/local）的 meta 键带变体名；没有对应占位数据时回落到主版本。
    const variantMeta = variant && variant !== 'mtns' ? PLACEHOLDER_METAS[`${scenarioId}@${timeMa}:${variant}`] : undefined;
    const meta = variantMeta ?? PLACEHOLDER_METAS[`${scenarioId}@${timeMa}`];
    if (!meta) throw new Error(`占位数据里没有 ${scenarioId} 在 ${timeMa} Ma 的元数据。`);
    return structuredClone(meta);
  }

  async loadTexture(url: string): Promise<Texture> {
    await sleep(FAKE_LATENCY_MS);
    if (!parseAssetUrl(url)) throw new Error(`占位数据里没有贴图 ${url}。`);
    return makePlaceholderTexture(url);
  }
}
