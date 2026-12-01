/**
 * 点选探针的像素取样。把贴图的原图画到一张隐藏 canvas 上（每张贴图只画一次），
 * 按经纬度取一个像素的颜色。贴图是无损 PNG，取到的是管线画上去的原始颜色。
 */

const canvasCache = new WeakMap<object, { canvas: HTMLCanvasElement; ctx: CanvasRenderingContext2D }>();

export function sampleTexturePixel(
  image: HTMLImageElement,
  lon: number,
  lat: number,
): [number, number, number, number] | null {
  let entry = canvasCache.get(image);
  if (!entry) {
    const canvas = document.createElement('canvas');
    canvas.width = image.naturalWidth || image.width;
    canvas.height = image.naturalHeight || image.height;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    if (!ctx || !canvas.width || !canvas.height) return null;
    ctx.drawImage(image, 0, 0);
    entry = { canvas, ctx };
    canvasCache.set(image, entry);
  }
  const w = entry.canvas.width;
  const h = entry.canvas.height;
  const x = Math.min(w - 1, Math.max(0, Math.floor(((lon + 180) / 360) * w)));
  const y = Math.min(h - 1, Math.max(0, Math.floor(((90 - lat) / 180) * h)));
  const data = entry.ctx.getImageData(x, y, 1, 1).data;
  return [data[0], data[1], data[2], data[3]];
}
