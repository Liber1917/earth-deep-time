/**
 * Equal Earth 等积投影，球面公式（Šavrič、Patterson、Jenny，2018）。
 *
 * 系数和迭代的写法照 PROJ 的 src/projections/eqearth.cpp（2026-11-29 取）。
 * 正变换、逆变换都用 PROJ 算出的结果核对过，见 equalEarth.test.ts。
 *
 * 单位：经纬度是"度"，投影坐标是单位球面上的长度（PROJ 用 +R=1 时的输出）。
 * 方向：x 向东为正，y 向北为正。(0°, 0°) 落在原点。
 *
 * 网页上真正干活的是 MapView 的着色器里同一套公式（显卡逐像素算逆变换）。
 * 这里的 TypeScript 版本用来算投影范围、写测试。
 */

const A1 = 1.340264;
const A2 = -0.081106;
const A3 = 0.000893;
const A4 = 0.003796;
const M = Math.sqrt(3) / 2;
const MAX_ITER = 12;
const EPS = 1e-11;
/** 判断"在不在轮廓里"时留的容差，单位是弧度。只用来吸收轮廓线上的浮点误差。 */
const BOUNDARY_EPS = 1e-9;
const DEG2RAD = Math.PI / 180;
const RAD2DEG = 180 / Math.PI;

export interface ProjXY {
  x: number;
  y: number;
}

export interface LonLat {
  lon: number;
  lat: number;
}

/** 中间角 psi = asin(M·sin(纬度))。 */
function psiOf(latRad: number): number {
  return Math.asin(M * Math.sin(latRad));
}

/** 只和 psi 有关的多项式，x 的分母里用到。 */
function denom(psi: number): number {
  const p2 = psi * psi;
  const p6 = p2 * p2 * p2;
  return A1 + 3 * A2 * p2 + p6 * (7 * A3 + 9 * A4 * p2);
}

/** y 只和 psi 有关。 */
function yOf(psi: number): number {
  const p2 = psi * psi;
  const p6 = p2 * p2 * p2;
  return psi * (A1 + A2 * p2 + p6 * (A3 + A4 * p2));
}

export function equalEarthForward(lonDeg: number, latDeg: number): ProjXY {
  const psi = psiOf(latDeg * DEG2RAD);
  return { x: (lonDeg * DEG2RAD * Math.cos(psi)) / (M * denom(psi)), y: yOf(psi) };
}

/** 赤道上 180 度经线的 x。投影的左右边界。 */
export const EQUAL_EARTH_X_MAX: number = equalEarthForward(180, 0).x;
/** 90 度纬度的 y。投影的上下边界，PROJ 里叫 MAX_Y。 */
export const EQUAL_EARTH_Y_MAX: number = equalEarthForward(0, 90).y;

/**
 * 逆变换：投影坐标 → 经纬度。落在投影轮廓之外时返回 null。
 *
 * 轮廓之外的点，算出来的经度会超出正负 180 度（PROJ 不报错，只是把经度绕回去）。
 * 上下边界之外的点，PROJ 把 y 夹到边界上；这里当作轮廓之外。
 */
export function equalEarthInverse(x: number, y: number): LonLat | null {
  if (!(Math.abs(y) <= EQUAL_EARTH_Y_MAX)) return null;

  // 牛顿迭代解 y = Y(psi)，初值取 y 本身。
  let psi = y;
  for (let i = 0; i < MAX_ITER; i++) {
    const p2 = psi * psi;
    const p6 = p2 * p2 * p2;
    const f = psi * (A1 + A2 * p2 + p6 * (A3 + A4 * p2)) - y;
    const fDerivative = A1 + 3 * A2 * p2 + p6 * (7 * A3 + 9 * A4 * p2);
    const step = f / fDerivative;
    psi -= step;
    if (Math.abs(step) < EPS) break;
  }

  // 正变换再逆变换，落在轮廓线上的点经度会比 180 度多出 1e-16 左右。留一点容差。
  const lonRad = (M * x * denom(psi)) / Math.cos(psi);
  if (!(Math.abs(lonRad) <= Math.PI + BOUNDARY_EPS)) return null;
  // 两极上 sin(psi) / M 会比 1 多出一点，asin 就成了 NaN。夹回 -1 到 1。
  const sinLat = Math.sin(psi) / M;
  return { lon: lonRad * RAD2DEG, lat: Math.asin(Math.min(1, Math.max(-1, sinLat))) * RAD2DEG };
}
