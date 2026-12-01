import { describe, expect, it } from 'vitest';
import { NATURAL_EARTH_X_MAX, NATURAL_EARTH_Y_MAX } from './naturalEarth';
import {
  MAP_MAX_ZOOM,
  MAP_VIEW_FIT,
  clampMapView,
  fitScale,
  panBy,
  pixelToProj,
  projToPixel,
  zoomAt,
} from './mapView';

// 和桌面端画面差不多的大小：宽 960、高 632。这个比例下地图受宽度限制，上下有余量。
const W = 960;
const H = 632;

describe('fitScale', () => {
  it('zoom 为 1 时，整张地图正好放进画面，四周留白', () => {
    const s = fitScale(W, H) * MAP_VIEW_FIT.zoom;
    expect(2 * NATURAL_EARTH_X_MAX * s).toBeCloseTo(W - 32, 6);
    // 高度方向有多余的空间，地图居中。
    expect(2 * NATURAL_EARTH_Y_MAX * s).toBeLessThan(H - 32);
    expect(projToPixel(-NATURAL_EARTH_X_MAX, 0, MAP_VIEW_FIT, W, H).px).toBeCloseTo(16, 6);
    expect(projToPixel(NATURAL_EARTH_X_MAX, 0, MAP_VIEW_FIT, W, H).px).toBeCloseTo(W - 16, 6);
    expect(projToPixel(0, NATURAL_EARTH_Y_MAX, MAP_VIEW_FIT, W, H).py).toBeCloseTo((H - 2 * NATURAL_EARTH_Y_MAX * s) / 2, 6);
    expect(projToPixel(0, 0, MAP_VIEW_FIT, W, H)).toEqual({ px: W / 2, py: H / 2 });
  });

  it('画面很扁的时候受高度限制；很窄的时候受宽度限制', () => {
    const wide = 1200;
    const flat = 300;
    expect(2 * NATURAL_EARTH_Y_MAX * fitScale(wide, flat)).toBeCloseTo(flat - 32, 6);
    const narrow = 320;
    const tall = 900;
    expect(2 * NATURAL_EARTH_X_MAX * fitScale(narrow, tall)).toBeCloseTo(narrow - 32, 6);
  });

  it('画面尺寸还没量出来的时候不会是 0 或负数', () => {
    expect(fitScale(0, 0)).toBeGreaterThan(0);
    expect(fitScale(10, 10)).toBeGreaterThan(0);
  });
});

describe('clampMapView', () => {
  it('zoom 为 1 时中心锁在原点：整张地图都在，没有可挪的余地', () => {
    expect(clampMapView({ zoom: 1, centerX: 5, centerY: -5 }, W, H)).toEqual(MAP_VIEW_FIT);
  });

  it('缩放被限制在 1 到最大值之间', () => {
    expect(clampMapView({ zoom: 0.2, centerX: 0, centerY: 0 }, W, H).zoom).toBe(1);
    expect(clampMapView({ zoom: 1e9, centerX: 0, centerY: 0 }, W, H).zoom).toBe(MAP_MAX_ZOOM);
  });

  it('放大以后怎么拖，拖到头时地图的边正好对齐画面的边，不会露出空白', () => {
    const v = { zoom: 8, centerX: 0, centerY: 0 };
    const halfW = W / (2 * fitScale(W, H) * 8);
    const halfH = H / (2 * fitScale(W, H) * 8);
    // 向右拖到头：地图的左边对齐画面的左边。
    expect(panBy(v, W, H, 1e6, 0).centerX - halfW).toBeCloseTo(-NATURAL_EARTH_X_MAX, 6);
    // 向左拖到头：地图的右边对齐画面的右边。
    expect(panBy(v, W, H, -1e6, 0).centerX + halfW).toBeCloseTo(NATURAL_EARTH_X_MAX, 6);
    // 向下拖到头：地图整体下移，它的上边对齐画面的上边。
    expect(panBy(v, W, H, 0, 1e6).centerY + halfH).toBeCloseTo(NATURAL_EARTH_Y_MAX, 6);
    // 向上拖到头：地图的下边对齐画面的下边。
    expect(panBy(v, W, H, 0, -1e6).centerY - halfH).toBeCloseTo(-NATURAL_EARTH_Y_MAX, 6);
    // 无论怎么拖，画面都落在外接矩形之内。
    for (const [dx, dy] of [[1e6, 1e6], [-1e6, 1e6], [1e6, -1e6], [-1e6, -1e6], [37, -91]]) {
      const m = panBy(v, W, H, dx, dy);
      expect(m.centerX - halfW).toBeGreaterThanOrEqual(-NATURAL_EARTH_X_MAX - 1e-9);
      expect(m.centerX + halfW).toBeLessThanOrEqual(NATURAL_EARTH_X_MAX + 1e-9);
      expect(m.centerY - halfH).toBeGreaterThanOrEqual(-NATURAL_EARTH_Y_MAX - 1e-9);
      expect(m.centerY + halfH).toBeLessThanOrEqual(NATURAL_EARTH_Y_MAX + 1e-9);
    }
  });

  it('只放大到地图仍然比画面矮的时候，上下不能挪，左右能挪', () => {
    // 960×632 的画面里，地图约 928×452 像素。放大 1.2 倍以后比画面宽，但仍然比画面矮。
    const v = { zoom: 1.2, centerX: 0, centerY: 0 };
    const moved = panBy(v, W, H, 50, 50);
    // 向右拖，中心往西走。
    expect(moved.centerX).toBeLessThan(0);
    expect(moved.centerY).toBe(0);
  });
});

describe('像素和投影坐标', () => {
  it('互为逆运算', () => {
    const v = { zoom: 5.5, centerX: 0.4, centerY: -0.2 };
    for (const [px, py] of [[0, 0], [W, H], [12.5, 600.25], [480, 316]]) {
      const p = pixelToProj(px, py, v, W, H);
      const back = projToPixel(p.x, p.y, v, W, H);
      expect(back.px).toBeCloseTo(px, 9);
      expect(back.py).toBeCloseTo(py, 9);
    }
  });

  it('y 轴朝上：画面越往上，纬度越高', () => {
    const up = pixelToProj(W / 2, 10, MAP_VIEW_FIT, W, H);
    const down = pixelToProj(W / 2, H - 10, MAP_VIEW_FIT, W, H);
    expect(up.y).toBeGreaterThan(down.y);
    expect(up.x).toBeCloseTo(down.x, 9);
  });
});

describe('zoomAt', () => {
  // 960×632 的画面里，地图占 x 16…944、y 约 90…542。下面几个点都在地图里面，离边有距离。
  const interior: Array<[number, number]> = [
    [W / 2, H / 2],
    [300, 250],
    [650, 400],
  ];

  it('指针指着的那一点，缩放前后不动', () => {
    for (const [px, py] of interior) {
      const before = pixelToProj(px, py, MAP_VIEW_FIT, W, H);
      const v = zoomAt(MAP_VIEW_FIT, W, H, px, py, 3);
      expect(v.zoom).toBeCloseTo(3, 9);
      const after = pixelToProj(px, py, v, W, H);
      expect(after.x, `x at pointer (${px}, ${py})`).toBeCloseTo(before.x, 9);
      expect(after.y, `y at pointer (${px}, ${py})`).toBeCloseTo(before.y, 9);
    }
  });

  it('贴着边放大时保不住那一点：以画面的边为准，地图的边对齐画面的边', () => {
    const v = zoomAt(MAP_VIEW_FIT, W, H, 5, 5, 20);
    const s = fitScale(W, H) * v.zoom;
    expect(v.centerX - W / (2 * s)).toBeCloseTo(-NATURAL_EARTH_X_MAX, 6);
    expect(v.centerY + H / (2 * s)).toBeCloseTo(NATURAL_EARTH_Y_MAX, 6);
  });

  it('放大有上限，缩小有下限，到头了原样返回', () => {
    expect(zoomAt(MAP_VIEW_FIT, W, H, 480, 316, 0.5)).toBe(MAP_VIEW_FIT);
    const top = zoomAt(MAP_VIEW_FIT, W, H, 480, 316, 1e9);
    expect(top.zoom).toBe(MAP_MAX_ZOOM);
    expect(zoomAt(top, W, H, 480, 316, 10)).toBe(top);
  });

  it('每放大一步，指针下的点都不动：连着放大也一样', () => {
    // 放大不多的时候，地图还比画面矮，上下不能挪（见上面 clampMapView 的测试）。
    // 所以指针选在画面的水平中线上，一路都不会碰到边。
    const px = W / 2 + 60;
    const py = H / 2;
    let v = MAP_VIEW_FIT;
    const anchor = pixelToProj(px, py, v, W, H);
    expect(anchor.y).toBe(0);
    for (let i = 0; i < 12; i++) {
      v = zoomAt(v, W, H, px, py, 1.3);
      const now = pixelToProj(px, py, v, W, H);
      expect(now.x).toBeCloseTo(anchor.x, 9);
      expect(now.y).toBeCloseTo(anchor.y, 9);
    }
    expect(v.zoom).toBeCloseTo(1.3 ** 12, 9);
  });

  it('放得很大以后再以同一个点为中心放大，那一点照样不动', () => {
    // 贴边的点第一次放大会被边界卡住；但只要放大以后有了余地，之后再放大就不再卡。
    let v = zoomAt(MAP_VIEW_FIT, W, H, 300, 250, 3);
    const anchor = pixelToProj(300, 250, v, W, H);
    for (let i = 0; i < 6; i++) {
      v = zoomAt(v, W, H, 300, 250, 1.5);
      const now = pixelToProj(300, 250, v, W, H);
      expect(now.x).toBeCloseTo(anchor.x, 9);
      expect(now.y).toBeCloseTo(anchor.y, 9);
    }
  });
});

describe('panBy', () => {
  it('拖多少像素，内容就走多少像素（没有碰到边的时候）', () => {
    const v = { zoom: 4, centerX: 0, centerY: 0 };
    const p = { x: 0.1, y: -0.2 };
    const before = projToPixel(p.x, p.y, v, W, H);
    const after = projToPixel(p.x, p.y, panBy(v, W, H, 30, -20), W, H);
    expect(after.px - before.px).toBeCloseTo(30, 6);
    expect(after.py - before.py).toBeCloseTo(-20, 6);
  });

  it('缩放不变', () => {
    expect(panBy({ zoom: 3, centerX: 0, centerY: 0 }, W, H, 999, 999).zoom).toBe(3);
  });
});
