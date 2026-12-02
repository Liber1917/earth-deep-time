/**
 * 图例。两种形态：
 * - 连续色标（气温等）：按 meta.json 里 layers[图层].legend 的控制点画色条，
 *   相邻两点之间线性插值，两端标数值，旁边写单位和图层的中文名。
 * - 离散色标（生物群系示意，legend 项带 name_zh）：逐项画色块 + 中文名。
 */

import { useEffect, useRef } from 'react';
import type { LayerMeta } from '../../types/contract';
import { cssColor, drawLegendBar, legendRange } from '../../logic/legend';
import { formatNumber, statusLabelZh } from '../../logic/labels';

interface LegendProps {
  layer: LayerMeta | null;
  /** 逐月视图当前选中的月份；null 是年均。选了月份时全球平均值要注明是年均值。 */
  month?: number | null;
}

const BAR_WIDTH = 320;
const BAR_HEIGHT = 14;

/** 离散色标：每个控制点都带中文名。 */
function isNamedLegend(layer: LayerMeta): boolean {
  return layer.legend.length > 0 && layer.legend.every((s) => typeof s.name_zh === 'string' && s.name_zh !== '');
}

export function Legend({ layer, month }: LegendProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const named = layer !== null && isNamedLegend(layer);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !layer || named) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(BAR_WIDTH * dpr);
    canvas.height = Math.round(BAR_HEIGHT * dpr);
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.scale(dpr, dpr);
    drawLegendBar(ctx, layer.legend, BAR_WIDTH, BAR_HEIGHT);
  }, [layer, named]);

  if (!layer) return null;
  const range = named ? null : legendRange(layer.legend);
  const unit = layer.units ? `单位：${layer.units}` : layer.units_note ?? '单位：文件里没有提供';

  return (
    <section className="legend" aria-label={`图例：${layer.label_zh}`}>
      <div className="legend__head">
        <h2 className="legend__title">{layer.label_zh}</h2>
        <span className="legend__status">{statusLabelZh(layer.status)}</span>
      </div>
      {named ? (
        <ul className="legend__swatches" aria-label={`${layer.label_zh}的分类`}>
          {[...layer.legend]
            .sort((a, b) => a.value - b.value)
            .map((s) => (
              <li key={s.value} className="legend__swatch-row">
                <span className="legend__swatch" style={{ background: cssColor(s.color as [number, number, number]) }} aria-hidden="true" />
                {s.name_zh}
              </li>
            ))}
        </ul>
      ) : (
        <div className="legend__bar-row">
          <span className="legend__end">{range ? formatNumber(range.min) : ''}</span>
          <canvas ref={canvasRef} className="legend__bar" role="img" aria-label={`色条，从 ${range ? formatNumber(range.min) : ''} 到 ${range ? formatNumber(range.max) : ''}`} />
          <span className="legend__end">{range ? formatNumber(range.max) : ''}</span>
        </div>
      )}
      <p className="legend__unit">{unit}</p>
      {layer.legend_note && <p className="legend__note">{layer.legend_note}</p>}
      {/* 管线对算不出全球平均值的地形会写 null（paleomap_v1），按没有处理。 */}
      {layer.global_mean != null && (
        <p className="legend__note">
          {/* meta 里的全球平均值是年平均值；逐月视图下注明，免得被当成当月的平均值。 */}
          {month != null ? '全球平均值（年均）：' : '全球平均值：'}
          {formatNumber(layer.global_mean)}
          {layer.units ? ` ${layer.units}` : ''}
        </p>
      )}
    </section>
  );
}

export default Legend;
