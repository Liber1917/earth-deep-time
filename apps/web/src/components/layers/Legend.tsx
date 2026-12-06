/**
 * 图例。三种形态：
 * - 连续色标（气温等）：按 meta.json 里 layers[图层].legend 的控制点画色条，
 *   相邻两点之间线性插值，两端标数值，旁边写单位和图层的中文名。
 * - 离散色标（生物群系示意，legend 项带 name_zh）：逐项画色块 + 中文名。
 * - 类目很多的离散色标（气候分区，柯本 30 类）：默认排简称，按"看全名"列全名。
 *   可以整个收起，只留标题一行，不挡地图。宽屏幕默认展开，窄屏幕默认收起（盖不下）。
 *   点地图时探针显示的始终是 meta 里的全名。
 */

import { useEffect, useRef, useState } from 'react';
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
/** 图例项超过这个数就算"类目很多"（生物群系 10 项不算，柯本 30 类算）。 */
const MANY = 12;

/** 离散色标：每个控制点都带中文名。 */
function isNamedLegend(layer: LayerMeta): boolean {
  return layer.legend.length > 0 && layer.legend.every((s) => typeof s.name_zh === 'string' && s.name_zh !== '');
}

/** 简称：去掉括号里的补充说明。全名留在悬停提示和探针里。 */
function shortName(name: string): string {
  return name.replace(/（[^（）]*）/g, '');
}

export function Legend({ layer, month }: LegendProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const named = layer !== null && isNamedLegend(layer);
  const many = named && layer.legend.length > MANY;
  const [full, setFull] = useState(false); // 类目很多时：false 排简称，true 列全名
  // 类目很多时图例展没展开：宽屏幕默认展开，窄屏幕默认收起（那里盖不下）
  const [open, setOpen] = useState(() => (typeof window === 'undefined' ? true : window.innerWidth > 960));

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
  // 分类图（生物群系、气候分区）没有单位，也不写单位，免得多占一行。
  const unit = layer.units ? `单位：${layer.units}` : (layer.units_note ?? (named ? '' : '单位：文件里没有提供'));
  const sorted = [...layer.legend].sort((a, b) => a.value - b.value);
  const swatch = (color: [number, number, number] | number[]) => (
    <span className="legend__swatch" style={{ background: cssColor(color as [number, number, number]) }} aria-hidden="true" />
  );

  return (
    <section
      className={`legend ${many ? 'legend--many' : ''} ${open ? 'legend--open' : ''}`}
      aria-label={`图例：${layer.label_zh}`}
    >
      <div className="legend__head">
        <h2 className="legend__title">{layer.label_zh}</h2>
        <span className="legend__status">{statusLabelZh(layer.status)}</span>
        {/* 类目很多时的两个开关放在标题行里，不另占一行。 */}
        {many && open && (
          <button
            type="button"
            className="legend__toggle legend__toggle--full"
            onClick={() => setFull(!full)}
            aria-pressed={full}
          >
            {full ? '只看简称' : '看全名'}
          </button>
        )}
        {many && (
          <button
            type="button"
            className="legend__toggle legend__toggle--open"
            onClick={() => setOpen(!open)}
            aria-expanded={open}
          >
            {open ? '收起图例' : `展开图例（${layer.legend.length} 类）`}
          </button>
        )}
      </div>
      {named && !many && (
        <ul className="legend__swatches" aria-label={`${layer.label_zh}的分类`}>
          {sorted.map((s) => (
            <li key={s.value} className="legend__swatch-row">
              {swatch(s.color)}
              {s.name_zh}
            </li>
          ))}
        </ul>
      )}
      {named && many && (
        <ul className={`legend__chips ${full ? 'legend__chips--full' : ''}`} aria-label={`${layer.label_zh}的分类`}>
          {sorted.map((s) => (
            <li key={s.value} className="legend__chip" title={s.name_zh}>
              {swatch(s.color)}
              <span className="legend__chip-text">{full ? s.name_zh : shortName(s.name_zh ?? '')}</span>
            </li>
          ))}
        </ul>
      )}
      {!named && (
        <div className="legend__bar-row">
          <span className="legend__end">{range ? formatNumber(range.min) : ''}</span>
          <canvas
            ref={canvasRef}
            className="legend__bar"
            role="img"
            aria-label={`色条，从 ${range ? formatNumber(range.min) : ''} 到 ${range ? formatNumber(range.max) : ''}`}
          />
          <span className="legend__end">{range ? formatNumber(range.max) : ''}</span>
        </div>
      )}
      {unit && <p className="legend__unit">{unit}</p>}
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
