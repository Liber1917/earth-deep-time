/**
 * 2D 地图的视图：缩放几倍、中心对着哪里。纯计算，不碰 DOM，方便测试。
 *
 * 坐标是 Natural Earth 的投影坐标（见 naturalEarth.ts），单位是单位球面上的长度。
 * 屏幕坐标是 CSS 像素，原点在画面左上角。
 */

import { NATURAL_EARTH_X_MAX, NATURAL_EARTH_Y_MAX } from './naturalEarth';

export interface MapView {
  /** 1 表示整张地图刚好放进画面。只能放大，不能缩小。 */
  zoom: number;
  centerX: number;
  centerY: number;
}

/** 整张地图刚好放进画面。 */
export const MAP_VIEW_FIT: MapView = { zoom: 1, centerX: 0, centerY: 0 };
export const MAP_MAX_ZOOM = 32;
/** 地图和画面边缘之间留的空。 */
export const MAP_PADDING = 16;

export interface Pixel {
  px: number;
  py: number;
}

export interface ProjXY {
  x: number;
  y: number;
}

/** zoom 为 1 时，一个投影单位占多少像素。取宽高两个方向里较小的那个，地图才放得下。 */
export function fitScale(width: number, height: number): number {
  const byWidth = (width - 2 * MAP_PADDING) / (2 * NATURAL_EARTH_X_MAX);
  const byHeight = (height - 2 * MAP_PADDING) / (2 * NATURAL_EARTH_Y_MAX);
  // 画面还没量出尺寸（宽或高是 0）的时候，别让它是 0 或负数，免得除零。
  return Math.max(1e-6, Math.min(byWidth, byHeight));
}

export function pixelsPerUnit(view: MapView, width: number, height: number): number {
  return fitScale(width, height) * view.zoom;
}

/** 把一个数夹到正负 limit 之间。limit 是 0 的时候返回正的 0，不要负的 0。 */
function clampCenter(value: number, limit: number): number {
  if (limit === 0) return 0;
  return Math.min(limit, Math.max(-limit, value));
}

/** 把视图收进合理范围：缩放在 1 到最大值之间；放大以后地图不会被拖出画面。 */
export function clampMapView(view: MapView, width: number, height: number): MapView {
  const zoom = Math.min(MAP_MAX_ZOOM, Math.max(1, view.zoom));
  const halfWidth = width / (2 * fitScale(width, height) * zoom);
  const halfHeight = height / (2 * fitScale(width, height) * zoom);
  // 画面比地图还宽的时候，这个方向不许挪，地图保持在正中。
  const maxX = Math.max(0, NATURAL_EARTH_X_MAX - halfWidth);
  const maxY = Math.max(0, NATURAL_EARTH_Y_MAX - halfHeight);
  return {
    zoom,
    centerX: clampCenter(view.centerX, maxX),
    centerY: clampCenter(view.centerY, maxY),
  };
}

/** 画面上的像素 → 投影坐标。 */
export function pixelToProj(px: number, py: number, view: MapView, width: number, height: number): ProjXY {
  const s = pixelsPerUnit(view, width, height);
  return { x: view.centerX + (px - width / 2) / s, y: view.centerY - (py - height / 2) / s };
}

/** 投影坐标 → 画面上的像素。 */
export function projToPixel(x: number, y: number, view: MapView, width: number, height: number): Pixel {
  const s = pixelsPerUnit(view, width, height);
  return { px: width / 2 + (x - view.centerX) * s, py: height / 2 - (y - view.centerY) * s };
}

/**
 * 缩放。画面上 (px, py) 处的内容，缩放前后不动：滚轮指着哪里，就以哪里为中心放大。
 * 放大到头或者缩到底的时候原样返回。
 */
export function zoomAt(view: MapView, width: number, height: number, px: number, py: number, factor: number): MapView {
  const zoom = Math.min(MAP_MAX_ZOOM, Math.max(1, view.zoom * factor));
  if (zoom === view.zoom) return view;
  const anchor = pixelToProj(px, py, view, width, height);
  const s = fitScale(width, height) * zoom;
  return clampMapView(
    { zoom, centerX: anchor.x - (px - width / 2) / s, centerY: anchor.y + (py - height / 2) / s },
    width,
    height,
  );
}

/** 把地图内容在画面上挪动 dx、dy 个像素（向右、向下为正），也就是拖动的方向。 */
export function panBy(view: MapView, width: number, height: number, dx: number, dy: number): MapView {
  const s = pixelsPerUnit(view, width, height);
  return clampMapView(
    { ...view, centerX: view.centerX - dx / s, centerY: view.centerY + dy / s },
    width,
    height,
  );
}
