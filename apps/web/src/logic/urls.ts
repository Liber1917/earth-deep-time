/**
 * 真实资产的地址。路径按 docs/architecture/web-assets.md，写的是站内逻辑路径（以 "/" 开头）。
 * 实际请求时统一加上部署前缀 BASE_URL：本地开发和默认构建是 "/"，
 * GitHub Pages 构建是 "/earth-deep-time/"（vite.config.ts 里由 VITE_BASE 决定）。
 * 开发时由 vite 的 publicDir（../../datasets/web）提供，构建时整目录拷进 dist/。
 */

import type { LayerId, ScenarioId } from '../types/app';
import type { Snapshot } from '../types/contract';

/** 部署前缀，以 "/" 结尾（vite 保证）。 */
const BASE = import.meta.env.BASE_URL;

/** 逻辑路径（"/x/y"）→ 实际请求地址（前缀 + 去掉开头斜杠）。已经带前缀的地址原样返回：
 *  快照还在加载的瞬间，贴图会先按 meta.json 的地址（已加前缀）走回退分支，
 *  快照到了再换正确地址。线上验证抓到过这条回退地址被加了两次前缀（2026-11-29）。 */
function assetUrl(logicalPath: string): string {
  if (logicalPath.startsWith(BASE)) return logicalPath;
  return `${BASE}${logicalPath.replace(/^\//, '')}`;
}

/** 0 Ma 的地形用的是现今地形，元数据固定在这个文件，不在 scenarios/ 下。 */
export const MODERN_META_URL = assetUrl('/modern/terrain_meta.json');

/** 管线写文件名用的是 "{time_ma:g}"，整数不带小数点。String() 的结果一致。 */
function formatTime(timeMa: number): string {
  return String(timeMa);
}

export function timelineUrl(scenarioId: ScenarioId): string {
  return assetUrl(`/timeline/${scenarioId}.json`);
}

export function snapshotUrl(scenarioId: ScenarioId, timeMa: number): string {
  return assetUrl(`/snapshots/${scenarioId}/${formatTime(timeMa)}.json`);
}

/** 0 Ma 用 modern/terrain_meta.json；别的时间用 scenarios/<id>/<time>/meta.json。 */
export function metaUrl(scenarioId: ScenarioId, timeMa: number): string {
  if (timeMa === 0) return MODERN_META_URL;
  return assetUrl(`/scenarios/${scenarioId}/${formatTime(timeMa)}/meta.json`);
}

/**
 * 贴图地址。优先用 snapshot.assets 里给的（JSON 里记的也是逻辑路径），那是管线明确指定的文件。
 * 没有的话退回到 meta.json 所在目录加 asset 文件名。
 */
export function resolveTextureUrl(
  snapshot: Snapshot | null,
  metaUrlUsed: string,
  metaAsset: string | undefined,
  layer: LayerId,
): string | undefined {
  const fromSnapshot = snapshot?.assets?.[layer];
  if (typeof fromSnapshot === 'string' && fromSnapshot.length > 0) return assetUrl(fromSnapshot);
  if (!metaAsset) return undefined;
  const dir = metaUrlUsed.slice(0, metaUrlUsed.lastIndexOf('/'));
  return assetUrl(`${dir}/${metaAsset}`);
}
