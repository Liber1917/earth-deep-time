/**
 * 2D 地图的着色器。逆投影的公式和 logic/naturalEarth.ts 是同一套（照 PROJ 的 natearth），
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
uniform sampler2D uBaseMap;
uniform float uHasMap;
uniform float uHasBase;
uniform float uLayerAlpha;
uniform float uFlipY;
uniform vec2 uUnitsPerPixel;
uniform vec3 uNoDataColor;
uniform vec3 uBaseColor;
uniform vec3 uOutlineColor;
varying vec2 vProj;

const float PI = 3.141592653589793;
// Natural Earth 的极线 y（= 0.8707 · 0.52 · PI，地图上下边界）。照 PROJ natearth.cpp 的 MAX_Y。
const float MAX_Y = 1.422390506731;

// x 的长度多项式 l(phi)。Horner 嵌套照抄 PROJ natearth.cpp，次数不对称（phi2/phi4/phi8/phi10），一层都不能改。
float neLength(float phi) {
  float phi2 = phi * phi;
  return 0.8707 + phi2 * (-0.131979 + phi2 * (-0.013791 + phi2 * phi2 * phi2 * (0.003971 + phi2 * (-0.001529))));
}

// Natural Earth 的逆投影，球面公式。返回经纬度（弧度）。落在投影轮廓之外时返回 false。
// y 方向没有解析式，用牛顿迭代（公式照 PROJ natearth.cpp 的 B/C 系数，导数是 B 的 3/7/9/11 倍）。
bool naturalEarthInverse(vec2 p, out vec2 lonlat) {
  if (abs(p.y) > MAX_Y) {
    lonlat = vec2(0.0);
    return false;
  }
  // 牛顿迭代解 y = Y(phi)，初值取 y 本身。30 次 + eps 1e-7：高纬（±60 纬线附近）
  // 导数变平，10 次迭代在 float32 下差 1~2 个像素（verify-eng 实测），加深迭代消除。
  float phi = p.y;
  for (int i = 0; i < 30; i++) {
    float phi2 = phi * phi;
    float phi4 = phi2 * phi2;
    float f = phi * (1.007226 + phi2 * (0.015085 + phi4 * (-0.044475 + 0.028874 * phi2 - 0.005916 * phi4))) - p.y;
    float fDerivative = 1.007226 + phi2 * (0.045255 + phi4 * (-0.311325 + 0.259866 * phi2 - 0.065076 * phi4));
    float step = f / fDerivative;
    phi -= step;
    if (abs(step) < 1e-7) break;
  }
  // 轮廓之外的点，经度会超出 180 度。显卡用的是 32 位浮点，轮廓线上的误差比 CPU 上大，容差放宽一些。
  float lon = p.x / neLength(phi);
  lonlat = vec2(lon, phi);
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
  bool centerInside = naturalEarthInverse(vProj, centerLonLat);

  // 轮廓的抗锯齿：一个像素里再取四个点，看有几个落在轮廓里。
  vec2 quarter = 0.25 * uUnitsPerPixel;
  vec2 edgeLonLat = centerLonLat;
  float coverage = centerInside ? 0.0 : 0.0;
  for (int i = 0; i < 4; i++) {
    vec2 offset = vec2((i == 0 || i == 2) ? -quarter.x : quarter.x, (i < 2) ? -quarter.y : quarter.y);
    vec2 sampleLonLat;
    if (naturalEarthInverse(vProj + offset, sampleLonLat)) {
      coverage += 0.25;
      // 正中那个点落在轮廓外（像素正好压在边上）：取第一个落在轮廓里的取样点。
      if (!centerInside) edgeLonLat = sampleLonLat;
    }
  }
  if (coverage <= 0.0) discard;
  vec2 lonlat = centerInside ? centerLonLat : edgeLonLat;
  // 贴图是等距圆柱投影：u 随经度从 -180 度到 180 度，v 随纬度从南到北。
  vec2 uv = vec2(lonlat.x / (2.0 * PI) + 0.5, lonlat.y / PI + 0.5);
  if (uFlipY < 0.5) uv.y = 1.0 - uv.y;

  vec4 content;
  if (uHasMap > 0.5) {
    content = texture2D(uMap, uv);
  } else {
    content = vec4(uNoDataColor, 1.0);
  }

  // 垫了地形时：先画地形，再把图层按"像素透明度 × 图层不透明度"叠上去，这一块不透明。
  // 没垫地形时：保持原来的半透明叠深色底。
  vec3 rgb;
  float alpha;
  if (uHasBase > 0.5) {
    vec4 base = texture2D(uBaseMap, uv);
    rgb = mix(base.rgb, content.rgb, clamp(content.a * uLayerAlpha, 0.0, 1.0));
    alpha = 1.0;
  } else {
    rgb = mix(uBaseColor, content.rgb, content.a);
    alpha = mix(0.55, 1.0, content.a);
  }

  // 经纬网，30 度一根，淡淡地画在内容上面。
  float grid = max(gridLine(degrees(lonlat.x), 30.0), gridLine(degrees(lonlat.y), 30.0));
  rgb = mix(rgb, vec3(1.0), 0.1 * grid);

  // 投影的轮廓：压在边上的那圈半透明像素，描成一道细线。
  rgb = mix(uOutlineColor, rgb, smoothstep(0.0, 1.0, coverage));
  gl_FragColor = vec4(rgb, alpha * coverage);

  #include <colorspace_fragment>
}
`;
