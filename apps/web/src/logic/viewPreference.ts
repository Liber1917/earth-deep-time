/**
 * 记住上一次选的视图。存在浏览器的 localStorage 里，下次打开还是那个视图。
 * 存不了（比如隐私模式）也不报错，下次回到默认的 2D 地图。
 */

import type { ViewId } from '../types/app';

const KEY = 'earth-deep-time.view';

export function loadViewPreference(): ViewId {
  try {
    const saved = window.localStorage.getItem(KEY);
    if (saved === 'map' || saved === 'globe') return saved;
  } catch {
    // 读不了就用默认值。
  }
  return 'map';
}

export function saveViewPreference(view: ViewId): void {
  try {
    window.localStorage.setItem(KEY, view);
  } catch {
    // 存不了就算了。
  }
}
