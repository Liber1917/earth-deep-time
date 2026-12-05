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
export function assetUrl(logicalPath: string): string {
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

/** meta 里记的 asset 文件名 → 请求地址。以 "/" 开头的是站内逻辑路径，直接加前缀；
 *  否则是相对 meta.json 所在目录的文件名，先拼目录。 */
export function assetFromMeta(metaUrlUsed: string, fileName: string): string {
  if (fileName.startsWith('/')) return assetUrl(fileName);
  const dir = metaUrlUsed.slice(0, metaUrlUsed.lastIndexOf('/'));
  return assetUrl(`${dir}/${fileName}`);
}

/** 0 Ma 用 modern/terrain_meta.json；别的时间用 scenarios/<id>/<time>/meta.json。
 *  地形版本 ctrl/pd 存在 variants/<variant>/<time>/ 下；mtns 主版本走原路径（meta 里也没有 variant 字段）。 */
export function metaUrl(scenarioId: ScenarioId, timeMa: number, variant?: string): string {
  if (variant && variant !== 'mtns') {
    return assetUrl(`/scenarios/${scenarioId}/variants/${variant}/${formatTime(timeMa)}/meta.json`);
  }
  if (timeMa === 0) return MODERN_META_URL;
  return assetUrl(`/scenarios/${scenarioId}/${formatTime(timeMa)}/meta.json`);
}

/**
 * 贴图地址。主版本优先用 snapshot.assets 里给的（JSON 里记的也是逻辑路径），那是管线明确指定的文件；
 * 没有的话退回到 meta.json 的 asset 字段（可能是站内逻辑路径，也可能是相对 meta.json 所在目录的
 * 文件名，见 assetFromMeta）。
 * 变体（ctrl/pd/local）不走 snapshot.assets——主 snapshot 记的是论文主版本的地址，变体贴图一律
 * 以变体 meta.json 的 asset 为准。
 * 逐月（month 1~12）：把年平均贴图地址的文件名换成 <layer>_m<两位月>.png，逐月贴图和年平均放在
 * 同一目录。基准地址跟上面同一条规则：变体用变体 meta 的 asset；非变体优先 snapshot.assets
 * （它记的是真实位置），没有才退回 meta 的 asset。
 */
export function resolveTextureUrl(
  snapshot: Snapshot | null,
  metaUrlUsed: string,
  metaAsset: string | undefined,
  layer: LayerId,
  variant?: string,
  month?: number | null,
): string | undefined {
  if (month != null) {
    const mm = String(month).padStart(2, '0');
    const monthly = (base: string) => base.replace(/\.png$/, `_m${mm}.png`);
    if (variant && variant !== 'mtns') {
      if (!metaAsset) return undefined;
      return assetFromMeta(metaUrlUsed, monthly(metaAsset));
    }
    const fromSnapshot = snapshot?.assets?.[layer];
    if (typeof fromSnapshot === 'string' && fromSnapshot.length > 0) {
      return assetUrl(monthly(fromSnapshot));
    }
    if (!metaAsset) return undefined;
    return assetFromMeta(metaUrlUsed, monthly(metaAsset));
  }
  if (!variant || variant === 'mtns') {
    const fromSnapshot = snapshot?.assets?.[layer];
    if (typeof fromSnapshot === 'string' && fromSnapshot.length > 0) return assetUrl(fromSnapshot);
  }
  if (!metaAsset) return undefined;
  return assetFromMeta(metaUrlUsed, metaAsset);
}
