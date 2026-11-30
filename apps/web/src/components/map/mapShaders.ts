/**
 * 2D 地图的着色器。逆投影的公式和 logic/equalEarth.ts 是同一套（照 PROJ 的 eqearth），
 * 改一处要同时改另一处。
 *
 * 做法是反过来算：屏幕上每个像素，先逆变换得到它对应的经纬度，再去等距圆柱投影的贴图上取色。
 * 所以 2D 和 3D 用的是同一张贴图，贴图不用重做。
 */

export const vertexShader = /* glsl */ `
// 平面的顶点带着自己的投影坐标。每个像素拿到以后，在片元着色器里逆变换回经纬度。
varying vec2 vProj;

void main() {
  vProj = position.xy;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}
`;

export const fragmentShader = /* glsl */ `
uniform sampler2D uMap;
uniform float uHasMap;
uniform float uFlipY;
uniform vec2 uUnitsPerPixel;
uniform vec3 uNoDataColor;
uniform vec3 uBaseColor;
uniform vec3 uOutlineColor;
varying vec2 vProj;

const float PI = 3.141592653589793;
const float A1 = 1.340264;
const float A2 = -0.081106;
const float A3 = 0.000893;
const float A4 = 0.003796;
const float M = 0.8660254037844386;
const float MAX_Y = 1.3173627591574;

// Equal Earth 的逆投影，球面公式。返回经纬度（弧度）。落在投影轮廓之外时返回 false。
bool equalEarthInverse(vec2 p, out vec2 lonlat) {
  if (abs(p.y) > MAX_Y) {
    lonlat = vec2(0.0);
    return false;
  }
  // 牛顿迭代解 y = Y(psi)，初值取 y 本身。
  float yc = p.y;
  for (int i = 0; i < 12; i++) {
    float y2 = yc * yc;
    float y6 = y2 * y2 * y2;
    float f = yc * (A1 + A2 * y2 + y6 * (A3 + A4 * y2)) - p.y;
    float fDerivative = A1 + 3.0 * A2 * y2 + y6 * (7.0 * A3 + 9.0 * A4 * y2);
    float step = f / fDerivative;
    yc -= step;
    if (abs(step) < 1e-9) break;
  }
  float y2 = yc * yc;
  float y6 = y2 * y2 * y2;
  float lon = M * p.x * (A1 + 3.0 * A2 * y2 + y6 * (7.0 * A3 + 9.0 * A4 * y2)) / cos(yc);
  // 轮廓之外的点，经度会超出 180 度。显卡用的是 32 位浮点，轮廓线上的误差比 CPU 上大，容差放宽一些。
  lonlat = vec2(lon, asin(clamp(sin(yc) / M, -1.0, 1.0)));
  return abs(lon) <= PI + 1e-5;
}

// 经纬网的一族线：每隔 spacing 度一条，宽约 1 到 2 个像素。线挤到一起的地方（极区）淡出。
float gridLine(float coordDeg, float spacing) {
  float dist = abs(fract(coordDeg / spacing + 0.5) - 0.5) * spacing;
  float perPixel = fwidth(coordDeg);
  float line = 1.0 - smoothstep(0.5 * perPixel, 1.5 * perPixel, dist);
  float fade = smoothstep(2.0 * perPixel, 6.0 * perPixel, spacing);
  return line * fade;
}

void main() {
  // 像素正中的那个点。经纬网用它来算，这样相邻像素的取值是连续的。
  vec2 centerLonLat;
  bool centerInside = equalEarthInverse(vProj, centerLonLat);

  // 轮廓的抗锯齿：一个像素里再取四个点，看有几个落在轮廓里。
  vec2 quarter = 0.25 * uUnitsPerPixel;
  vec2 edgeLonLat = centerLonLat;
  float coverage = centerInside ? 0.0 : 0.0;
  for (int i = 0; i < 4; i++) {
    vec2 offset = vec2((i == 0 || i == 2) ? -quarter.x : quarter.x, (i < 2) ? -quarter.y : quarter.y);
    vec2 sampleLonLat;
    if (equalEarthInverse(vProj + offset, sampleLonLat)) {
      coverage += 0.25;
      // 正中那个点落在轮廓外（像素正好压在边上）：取第一个落在轮廓里的取样点。
      if (!centerInside) edgeLonLat = sampleLonLat;
    }
  }
  if (coverage <= 0.0) discard;
  vec2 lonlat = centerInside ? centerLonLat : edgeLonLat;

  vec4 content;
  if (uHasMap > 0.5) {
    // 贴图是等距圆柱投影：u 随经度从 -180 度到 180 度，v 随纬度从南到北。
    vec2 uv = vec2(lonlat.x / (2.0 * PI) + 0.5, lonlat.y / PI + 0.5);
    if (uFlipY < 0.5) uv.y = 1.0 - uv.y;
    content = texture2D(uMap, uv);
  } else {
    content = vec4(uNoDataColor, 1.0);
  }

  // 透明的格子（雪冰覆盖、缺测值）露出底色。底色和 3D 球体里那层深色球一样。
  vec3 rgb = mix(uBaseColor, content.rgb, content.a);
  float alpha = mix(0.55, 1.0, content.a);

  // 经纬网，30 度一根，淡淡地画在内容上面。
  float grid = max(gridLine(degrees(lonlat.x), 30.0), gridLine(degrees(lonlat.y), 30.0));
  rgb = mix(rgb, vec3(1.0), 0.1 * grid);

  // 投影的轮廓：压在边上的那圈半透明像素，描成一道细线。
  rgb = mix(uOutlineColor, rgb, smoothstep(0.0, 1.0, coverage));
  gl_FragColor = vec4(rgb, alpha * coverage);

  #include <colorspace_fragment>
}
`;
