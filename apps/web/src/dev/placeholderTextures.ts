/**
 * 占位贴图：用 Canvas 画一张等距圆柱投影的假地图。
 * 第 0 行在最北边，第 0 列是 -180 度经线，和真实贴图的方向约定一致。
 * 内容是随机生成的大陆色块，不是任何真实或科学上的地形。
 */

import { CanvasTexture } from 'three';
import type { ScenarioMeta } from '../types/contract';
import { cssColor, legendColorForValue } from '../logic/legend';
import { prepareTexture } from '../services/DataSource';
import { PLACEHOLDER_METAS, PLACEHOLDER_MODERN_META } from './placeholderData';

const WIDTH = 1440;
const HEIGHT = 720;

/** 固定种子的随机数，每次刷新画出来一样。 */
function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hash2(ix: number, iy: number, seed: number): number {
  let h = (ix * 374761393 + iy * 668265263 + seed * 2246822519) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

function smooth(t: number): number {
  return t * t * (3 - 2 * t);
}

/** 平滑的格点噪声，0 到 1。 */
function valueNoise(x: number, y: number, seed: number): number {
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const fx = smooth(x - ix);
  const fy = smooth(y - iy);
  const a = hash2(ix, iy, seed);
  const b = hash2(ix + 1, iy, seed);
  const c = hash2(ix, iy + 1, seed);
  const d = hash2(ix + 1, iy + 1, seed);
  return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
}

function fbm(x: number, y: number, seed: number, octaves = 4): number {
  let sum = 0;
  let amp = 0.5;
  let freq = 1;
  let norm = 0;
  for (let o = 0; o < octaves; o++) {
    sum += amp * valueNoise(x * freq, y * freq, seed + o * 17);
    norm += amp;
    amp *= 0.5;
    freq *= 2;
  }
  return sum / norm;
}

interface Seed {
  lon: number;
  lat: number;
  sigma: number;
  amp: number;
}

/** 每个情景的大陆种子点不同，所以两个情景的地图看起来不一样。 */
function continentSeeds(kind: string, scenarioId: string): Seed[] {
  const rng = mulberry32(scenarioId === 'aurica_v1' ? 11 : scenarioId === 'amasia_v1' ? 23 : 7);
  const seeds: Seed[] = [];
  const count = kind === 'modern' ? 9 : 6;
  for (let i = 0; i < count; i++) {
    const latBand = kind === 'modern' ? [-55, 60] : scenarioId === 'aurica_v1' ? [-28, 28] : [30, 68];
    seeds.push({
      lon: rng() * 360 - 180,
      lat: latBand[0] + rng() * (latBand[1] - latBand[0]),
      sigma: 12 + rng() * 18,
      amp: 0.6 + rng() * 0.6,
    });
  }
  return seeds;
}

/** 经度差按最短方向算，这样跨过 180 度的大陆不会被切断。 */
function lonDelta(a: number, b: number): number {
  let d = Math.abs(a - b);
  if (d > 180) d = 360 - d;
  return d;
}

interface Cell {
  land: boolean;
  elevation: number;
  tsurf: number;
  prec: number;
  snow: number;
}

function buildField(kind: string, scenarioId: string): { nx: number; ny: number; cells: Cell[] } {
  const nx = kind === 'modern' ? 180 : 72;
  const ny = kind === 'modern' ? 90 : 36;
  const seeds = continentSeeds(kind, scenarioId);
  const cells: Cell[] = [];
  for (let j = 0; j < ny; j++) {
    const lat = 90 - ((j + 0.5) * 180) / ny;
    for (let i = 0; i < nx; i++) {
      const lon = -180 + ((i + 0.5) * 360) / nx;
      let v = 0;
      for (const s of seeds) {
        const dl = lonDelta(lon, s.lon) * Math.cos((lat * Math.PI) / 180);
        const dp = lat - s.lat;
        const d2 = (dl * dl + dp * dp) / (s.sigma * s.sigma);
        v += s.amp * Math.exp(-d2 / 2);
      }
      v += 0.45 * (fbm(i / 7, j / 7, 3) - 0.5);
      const land = v > 0.42;
      const n = fbm(i / 5 + 100, j / 5, 9);
      const elevation = land ? 200 + (v - 0.42) * 5500 + n * 600 : -200 - (0.42 - v) * 9000 - n * 400;
      const latFactor = Math.pow(Math.abs(lat) / 90, 1.4);
      const tsurf = 29 - 52 * latFactor + 10 * (n - 0.5) + (land ? 5 * (1 - latFactor) - 7 * latFactor : 0);
      const prec = Math.max(0, (1 - latFactor) * 7 * (0.35 + fbm(i / 4, j / 4, 21)) - (land ? 1.5 : 0));
      const snow = tsurf < 0 ? Math.min(100, (-tsurf / 22) * 100) : 0;
      cells.push({ land, elevation, tsurf, prec, snow });
    }
  }
  return { nx, ny, cells };
}

const fieldCache = new Map<string, ReturnType<typeof buildField>>();

function field(kind: string, scenarioId: string) {
  const key = `${kind}:${scenarioId}`;
  let f = fieldCache.get(key);
  if (!f) {
    f = buildField(kind, scenarioId);
    fieldCache.set(key, f);
  }
  return f;
}

function legendOf(layer: string, meta: ScenarioMeta) {
  return meta.layers[layer]?.legend ?? [];
}

function metaFor(scenarioId: string, timeMa: number): ScenarioMeta {
  if (timeMa === 0) return PLACEHOLDER_MODERN_META;
  return PLACEHOLDER_METAS[`${scenarioId}@${timeMa}`] ?? PLACEHOLDER_MODERN_META;
}

/** 在 canvas 上一个色块一个色块地画。粗网格不做平滑，免得编出细节。 */
export function drawPlaceholderMap(layer: string, scenarioId: string, timeMa: number): HTMLCanvasElement {
  const kind = timeMa === 0 ? 'modern' : 'future';
  const { nx, ny, cells } = field(kind, scenarioId);
  const legend = legendOf(layer, metaFor(scenarioId, timeMa));
  const canvas = document.createElement('canvas');
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('浏览器不支持 canvas，画不出占位贴图。');
  const cw = WIDTH / nx;
  const ch = HEIGHT / ny;
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      const cell = cells[j * nx + i];
      const [x, y] = [i * cw, j * ch];
      if (layer === 'terrain') {
        ctx.fillStyle = cssColor(legendColorForValue(legend, cell.elevation));
        ctx.fillRect(x, y, cw + 0.5, ch + 0.5);
      } else if (layer === 'tsurf') {
        ctx.fillStyle = cssColor(legendColorForValue(legend, cell.tsurf));
        ctx.fillRect(x, y, cw + 0.5, ch + 0.5);
      } else if (layer === 'prec') {
        ctx.fillStyle = cssColor(legendColorForValue(legend, cell.prec));
        ctx.fillRect(x, y, cw + 0.5, ch + 0.5);
      } else if (layer === 'snowice') {
        const c = legendColorForValue(legend, cell.snow);
        ctx.fillStyle = cssColor(c, cell.snow / 100);
        if (cell.snow > 0) ctx.fillRect(x, y, cw + 0.5, ch + 0.5);
      }
    }
  }
  // 标明是占位：在图的角落写一行字，免得被当成真实地形截图。
  ctx.fillStyle = 'rgba(0, 0, 0, 0.55)';
  ctx.fillRect(0, HEIGHT - 34, WIDTH, 34);
  ctx.fillStyle = '#ffffff';
  ctx.font = '22px sans-serif';
  ctx.textBaseline = 'middle';
  ctx.fillText(`占位贴图（不是真实数据） ${layer} ${scenarioId} ${timeMa} Ma`, 16, HEIGHT - 17);
  return canvas;
}

export interface ParsedPlaceholderUrl {
  layer: string;
  scenarioId: string;
  timeMa: number;
}

/** 解析真实资产的地址，只认契约里的几种形式。 */
export function parseAssetUrl(url: string): ParsedPlaceholderUrl | null {
  if (url === '/modern/terrain.png') return { layer: 'terrain', scenarioId: 'modern', timeMa: 0 };
  const m = /^\/scenarios\/([a-z0-9_]+)\/(\d+)\/([a-z]+)\.png$/.exec(url);
  if (m) return { layer: m[3], scenarioId: m[1], timeMa: Number(m[2]) };
  // paleomap_v1 的本地气候贴图：/scenarios/<id>/climate/<t>/<layer>.png
  const c = /^\/scenarios\/([a-z0-9_]+)\/climate\/(\d+)\/([a-z]+)\.png$/.exec(url);
  if (c) return { layer: c[3], scenarioId: c[1], timeMa: Number(c[2]) };
  // 变体贴图（ctrl/pd/local）：/scenarios/<id>/variants/<variant>/<t>/<layer>.png，
  // 逐月文件带 _m<两位月> 后缀（local 气候层）。
  const v = /^\/scenarios\/([a-z0-9_]+)\/variants\/[a-z]+\/(\d+)\/([a-z]+)(?:_m\d{2})?\.png$/.exec(url);
  if (v) return { layer: v[3], scenarioId: v[1], timeMa: Number(v[2]) };
  return null;
}

const textureCache = new Map<string, CanvasTexture>();

export function makePlaceholderTexture(url: string): CanvasTexture {
  const cached = textureCache.get(url);
  if (cached) return cached;
  const parsed = parseAssetUrl(url);
  if (!parsed) throw new Error(`占位数据里没有这个地址：${url}`);
  const canvas = drawPlaceholderMap(parsed.layer, parsed.scenarioId, parsed.timeMa);
  const texture = new CanvasTexture(canvas);
  prepareTexture(texture);
  textureCache.set(url, texture);
  return texture;
}
