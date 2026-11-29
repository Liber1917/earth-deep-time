/**
 * 选数据源。
 *
 * 占位开关：环境变量 VITE_USE_PLACEHOLDER=true（或 `npm run dev:placeholder`，它用 .env.placeholder）。
 * 打开时从 src/dev/ 读示例数据和程序生成的贴图；默认关闭，从 /timeline/... 等真实地址读。
 * 占位代码只在开关打开时才被动态 import，不影响真实数据路径。
 */

import { type DataSource, HttpDataSource } from './DataSource';

export const USE_PLACEHOLDER: boolean = import.meta.env.VITE_USE_PLACEHOLDER === 'true';

let instance: Promise<DataSource> | null = null;

export function createDataSource(): Promise<DataSource> {
  if (instance) return instance;
  if (USE_PLACEHOLDER) {
    instance = import('../dev').then((m) => new m.PlaceholderDataSource());
  } else {
    instance = Promise.resolve(new HttpDataSource());
  }
  return instance;
}
