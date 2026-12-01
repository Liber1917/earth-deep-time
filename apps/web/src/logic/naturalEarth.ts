/**
 * Natural Earth 投影（Šavrič、Patterson、Jenny，2015；Natural Earth I），球面公式。
 *
 * 系数和 Horner 嵌套照 PROJ 的 src/projections/natearth.cpp（2026-12-01 取，
 * 和随 rasterio 安装的 PROJ 9.7.1 逐点核对一致）。
 * 注意：x 和 y 的多项式次数不对称（x 的长度多项式用 φ²/φ⁴/φ⁸/φ¹⁰，
 * y 用 φ¹/φ³/φ⁷/φ⁹/φ¹¹），Horner 的嵌套层次是公式的一部分，抄的时候一层都不能动。
 * 逆投影没有解析式：y 方向牛顿迭代（PROJ MAX_ITER 100、EPS 1e-11），x 再除以长度多项式。
 * 标准答案由 rasterio 打包的 PROJ 算出（scripts/natural_earth_fixture.py），见 naturalEarth.test.ts。
 *
 * 单位：经纬度是"度"，投影坐标是单位球面上的长度（PROJ 用 +R=1 时的输出）。
 * 方向：x 向东为正，y 向北为正。(0°, 0°) 落在原点。
 * 上下边界是"极线"：地图顶部和底部各是一条横线（PROJ 的 MAX_Y = 0.8707·0.52·π）。
 *
 * 网页上真正干活的是 MapView 着色器里同一套公式（显卡逐像素算逆变换）。
 * 这里的 TypeScript 版本用来算投影范围、写测试。
 */

const A0 = 0.8707;
const A1 = -0.131979;
const A2 = -0.013791;
const A3 = 0.003971;
const A4 = -0.001529;
const B0 = 1.007226;
const B1 = 0.015085;
const B2 = -0.044475;
const B3 = 0.028874;
const B4 = -0.005916;
/** y 的多项式的导数系数（B 的 3/7/9/11 倍，照 PROJ 的 C0..C4）。 */
const C1 = 3 * B1;
const C2 = 7 * B2;
const C3 = 9 * B3;
const C4 = 11 * B4;
const MAX_ITER = 100;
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

/** x 的长度多项式 l(φ)：经度乘上它得到 x。逆变换里反向用（除回去）。 */
function lengthPoly(phi: number): number {
  const phi2 = phi * phi;
  return A0 + phi2 * (A1 + phi2 * (A2 + phi2 * phi2 * phi2 * (A3 + phi2 * A4)));
}

export function naturalEarthForward(lonDeg: number, latDeg: number): ProjXY {
  const lam = lonDeg * DEG2RAD;
  const phi = latDeg * DEG2RAD;
  const phi2 = phi * phi;
  const phi4 = phi2 * phi2;
  return {
    x: lam * (A0 + phi2 * (A1 + phi2 * (A2 + phi4 * phi2 * (A3 + phi2 * A4)))),
    y: phi * (B0 + phi2 * (B1 + phi4 * (B2 + B3 * phi2 + B4 * phi4))),
  };
}

/** 赤道上 180 度经线的 x。投影的左右边界。 */
export const NATURAL_EARTH_X_MAX: number = naturalEarthForward(180, 0).x;
/** 90 度纬线的 y。投影的上下边界，PROJ 里叫 MAX_Y（= 0.8707·0.52·π，极线的位置）。 */
export const NATURAL_EARTH_Y_MAX: number = naturalEarthForward(0, 90).y;

/**
 * 逆变换：投影坐标 → 经纬度。落在投影轮廓之外时返回 null。
 *
 * 上下边界之外的点，这里当作轮廓之外（PROJ 会把 y 夹到极线上，网页上那是边界外的像素）。
 * 轮廓之外但在上下边界之内的点，算出来的经度会超出正负 180 度，也当作轮廓之外。
 */
export function naturalEarthInverse(x: number, y: number): LonLat | null {
  if (!(Math.abs(y) <= NATURAL_EARTH_Y_MAX)) return null;

  // 牛顿迭代解 y = Y(φ)，初值取 y 本身。
  let phi = y;
  for (let i = 0; i < MAX_ITER; i++) {
    const phi2 = phi * phi;
    const phi4 = phi2 * phi2;
    const f = phi * (B0 + phi2 * (B1 + phi4 * (B2 + B3 * phi2 + B4 * phi4))) - y;
    const fDerivative = B0 + phi2 * (C1 + phi4 * (C2 + C3 * phi2 + C4 * phi4));
    const step = f / fDerivative;
    phi -= step;
    if (Math.abs(step) < EPS) break;
  }

  // 正变换再逆变换，落在轮廓线上的点经度会比 180 度多出一点浮点误差。留一点容差。
  const lonRad = x / lengthPoly(phi);
  if (!(Math.abs(lonRad) <= Math.PI + BOUNDARY_EPS)) return null;
  return { lon: lonRad * RAD2DEG, lat: phi * RAD2DEG };
}
