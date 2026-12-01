/**
 * Natural Earth 投影的测试。标准答案来自 PROJ，由 scripts/natural_earth_fixture.py 生成，
 * 和这里的实现不共享任何代码。
 */

import { describe, expect, it } from 'vitest';
import {
  NATURAL_EARTH_X_MAX,
  NATURAL_EARTH_Y_MAX,
  naturalEarthForward,
  naturalEarthInverse,
} from './naturalEarth';
import fixture from './__fixtures__/naturalEarth.proj.json';

type ForwardFixture = [lon: number, lat: number, x: number, y: number];
type InverseFixture = [x: number, y: number, lon: number, lat: number, inside: boolean];

const forward = fixture.forward as ForwardFixture[];
const inverse = fixture.inverse as unknown as InverseFixture[];

describe('naturalEarthForward', () => {
  it('和 PROJ 的正变换一致（度到 1e-9）', () => {
    for (const [lon, lat, x, y] of forward) {
      const got = naturalEarthForward(lon, lat);
      expect(got.x, `x at (${lon}, ${lat})`).toBeCloseTo(x, 9);
      expect(got.y, `y at (${lon}, ${lat})`).toBeCloseTo(y, 9);
    }
  });

  it('原点、赤道和本初子午线是直的', () => {
    expect(naturalEarthForward(0, 0)).toEqual({ x: 0, y: 0 });
    for (let lon = -180; lon <= 180; lon += 37) {
      expect(naturalEarthForward(lon, 0).y).toBe(0);
    }
    for (let lat = -90; lat <= 90; lat += 13) {
      expect(naturalEarthForward(0, lat).x).toBe(0);
    }
    expect(naturalEarthForward(-90, 0).x).toBe(-naturalEarthForward(90, 0).x);
  });

  it('投影范围和 PROJ 的一致', () => {
    expect(NATURAL_EARTH_X_MAX).toBeCloseTo(fixture.x_max, 9);
    expect(NATURAL_EARTH_Y_MAX).toBeCloseTo(fixture.y_max, 9);
    expect(NATURAL_EARTH_X_MAX).toBeCloseTo(2.735384723481, 12);
    expect(NATURAL_EARTH_Y_MAX).toBeCloseTo(1.422390506731, 12);
  });

  it('宽高比约 1.9232', () => {
    expect(NATURAL_EARTH_X_MAX / NATURAL_EARTH_Y_MAX).toBeCloseTo(1.9232, 3);
  });

  it('上下对称：纬度取反，y 取反，x 不变', () => {
    for (let lon = -170; lon <= 180; lon += 37) {
      for (let lat = 1; lat <= 89; lat += 13) {
        const a = naturalEarthForward(lon, lat);
        const b = naturalEarthForward(lon, -lat);
        expect(b.x).toBeCloseTo(a.x, 12);
        expect(b.y).toBeCloseTo(-a.y, 12);
      }
    }
  });
});

describe('naturalEarthInverse', () => {
  it('轮廓以内，和 PROJ 的逆变换一致（度到 1e-6）', () => {
    const rows = inverse.filter((row) => row[4]).map(([x, y, lon, lat]) => [x, y, lon, lat] as ForwardFixture);
    expect(rows.length).toBeGreaterThan(100);
    for (const [x, y, lon, lat] of rows) {
      const got = naturalEarthInverse(x, y);
      expect(got, `(${x}, ${y}) 应该在轮廓以内`).not.toBeNull();
      expect(got!.lon).toBeCloseTo(lon, 6);
      expect(got!.lat).toBeCloseTo(lat, 6);
    }
  });

  it('轮廓以外返回 null，和 PROJ 的判断一致', () => {
    let outside = 0;
    for (const [x, y, , , inside] of inverse) {
      const got = naturalEarthInverse(x, y);
      if (inside) {
        expect(got, `(${x}, ${y})`).not.toBeNull();
      } else {
        outside += 1;
        expect(got, `(${x}, ${y}) 应该在轮廓以外`).toBeNull();
      }
    }
    expect(outside).toBeGreaterThan(50);
  });

  it('正变换再逆变换，回到原地', () => {
    for (let lon = -180; lon <= 180; lon += 7.3) {
      for (let lat = -90; lat <= 90; lat += 5.1) {
        const p = naturalEarthForward(lon, lat);
        const back = naturalEarthInverse(p.x, p.y);
        // 日期变更线上，经度可能回到正 180 或负 180，是同一条经线。
        const lonDiff = back ? Math.abs(Math.abs(back.lon) - Math.abs(lon)) : NaN;
        expect(lonDiff, `lon round-trip (${lon}, ${lat})`).toBeLessThan(1e-7);
        expect(back?.lat, `lat round-trip (${lon}, ${lat})`).toBeCloseTo(lat, 7);
      }
    }
  });

  it('极线、日期变更线和四个角', () => {
    // 上下边界是极线：线上任一点的纬度都是正负 90。
    expect(naturalEarthInverse(0, NATURAL_EARTH_Y_MAX)?.lat).toBeCloseTo(90, 9);
    expect(naturalEarthInverse(0, -NATURAL_EARTH_Y_MAX)?.lat).toBeCloseTo(-90, 9);
    // 极线端点（约 ±1.5056）也是正负 90 度。
    const poleEnd = 1.505556392017;
    expect(naturalEarthInverse(poleEnd, NATURAL_EARTH_Y_MAX)?.lat).toBeCloseTo(90, 6);
    expect(naturalEarthInverse(-poleEnd, -NATURAL_EARTH_Y_MAX)?.lat).toBeCloseTo(-90, 6);
    // 赤道上的左右边界是同一条经线：正 180 和负 180。
    expect(Math.abs(naturalEarthInverse(NATURAL_EARTH_X_MAX, 0)!.lon)).toBeCloseTo(180, 6);
    expect(Math.abs(naturalEarthInverse(-NATURAL_EARTH_X_MAX, 0)!.lon)).toBeCloseTo(180, 6);
    // 四个角是空的：这里不在投影轮廓里。
    expect(naturalEarthInverse(NATURAL_EARTH_X_MAX, NATURAL_EARTH_Y_MAX)).toBeNull();
    expect(naturalEarthInverse(-NATURAL_EARTH_X_MAX, -NATURAL_EARTH_Y_MAX)).toBeNull();
    // 上下边界之外。
    expect(naturalEarthInverse(0, NATURAL_EARTH_Y_MAX * 1.001)).toBeNull();
    // 不是数字也当作轮廓之外，不能返回 NaN。
    expect(naturalEarthInverse(Number.NaN, 0)).toBeNull();
  });
});
