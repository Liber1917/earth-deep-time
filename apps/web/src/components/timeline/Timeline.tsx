/**
 * 时间轴。0 到 250 Ma 的滑块，下面标出有数据的时间点。
 * 滑块的值就是用户选的时间，界面不会把它改成最近的有数据的点。
 *
 * 滑块和刻度下面是"每层一行"的泳道图：实心点 = timeline 里真实有的数据，点了就跳过去；
 * 空心点 = 有公开来源但还没导入，只做说明不能点。数据定义见 data/coverage.ts。
 */

import type { LayerId } from '../../types/app';
import type { LayerStatus, Timeline as TimelineData } from '../../types/contract';
import { FIXED_NOTICES, formatMa, formatNumber, statusLabelZh } from '../../logic/labels';
import { dataTimes } from '../../logic/timeline';
import { COVERAGE_LAYERS, HOLLOW_MARKS, coverageDots, hollowMarksInRange } from '../../data/coverage';

interface TimelineProps {
  timeline: TimelineData | null;
  timeMa: number;
  /** 当前选中的图层，用来高亮泳道里"正好在看"的那个点。 */
  layer: LayerId;
  maxTime: number;
  hasData: boolean;
  onChange: (timeMa: number) => void;
  /** 点实心点时顺便切到该图层。 */
  onPickLayer?: (layer: LayerId) => void;
  /** 点实心点时打开这层的数据来源卡。 */
  onOpenProvenance?: () => void;
  /** 当前数据版本 meta 里每层的真实状态（local 的地形是假设数据、气候是本地模拟）。
   *  只对当前帧的泳道点生效——别的帧还是 timeline 自己的标注。 */
  variantLayerStatus?: Record<string, LayerStatus> | null;
}

/** 数据点超过这个数就按"密集时间轴"处理：刻度只画首尾，说明只列头几个。 */
const DENSE_TIME_LIMIT = 16;

export function Timeline({ timeline, timeMa, layer, maxTime, hasData, onChange, onPickLayer, onOpenProvenance, variantLayerStatus }: TimelineProps) {
  const times = dataTimes(timeline);
  const valueText = hasData ? formatMa(timeMa) : `${formatMa(timeMa)}，没有数据`;
  const maxIsDataPoint = times.includes(maxTime);
  const dots = coverageDots(timeline);

  // 数据点很密的时候（paleomap_v1 每 1 Ma 一个），逐点刻度和逐点说明都放不下：
  // 刻度只画首尾两个，说明只列首三个加总数。点少的情景行为不变。
  const isDense = times.length > DENSE_TIME_LIMIT;
  const tickTimes = isDense ? [times[0], times[times.length - 1]] : times;

  return (
    <div className="timeline">
      <div className="timeline__head">
        <label htmlFor="time-slider" className="timeline__label">
          时间
        </label>
        <output htmlFor="time-slider" className={`timeline__value ${hasData ? '' : 'timeline__value--nodata'}`}>
          {formatMa(timeMa)}
        </output>
      </div>
      <input
        id="time-slider"
        type="range"
        className="timeline__slider"
        min={0}
        max={maxTime}
        step={1}
        value={timeMa}
        onChange={(e) => onChange(Number(e.currentTarget.value))}
        aria-valuetext={valueText}
        aria-describedby="time-glossary"
      />
      <div className="timeline__ticks">
        {tickTimes.map((t) => {
          const align = t === 0 ? 'start' : t === maxTime ? 'end' : 'center';
          return (
            <button
              key={t}
              type="button"
              className={`tick ${t === timeMa ? 'tick--current' : ''}`}
              style={{ left: `${(t / maxTime) * 100}%` }}
              data-align={align}
              onClick={() => onChange(t)}
              aria-label={`跳到 ${formatMa(t)}`}
              aria-current={t === timeMa ? 'true' : undefined}
            >
              <span className="tick__mark" aria-hidden="true" />
              <span className="tick__text">{t}</span>
            </button>
          );
        })}
        {!maxIsDataPoint && (
          <span className="timeline__end-label" style={{ left: '100%' }} data-align="end" aria-hidden="true">
            {maxTime}
          </span>
        )}
      </div>

      {/* 每层一行的数据点分布。实心点可点（跳时间+切图层），空心点只是说明。 */}
      <div className="coverage" role="group" aria-label="各图层有数据的时间">
        {COVERAGE_LAYERS.map((row) => {
          const rowDots = dots.filter((d) => d.layer === row.id);
          const rowHollow = hollowMarksInRange(
            HOLLOW_MARKS.filter((m) => m.layer === row.id),
            maxTime,
          );
          return (
            <div key={row.id} className="coverage-row">
              <span className="coverage-name timeline__label">{row.nameZh}</span>
              <div className="coverage-track">
                {rowDots.map((dot) => {
                  const isCurrent = dot.timeMa === timeMa && row.id === layer;
                  // 当前帧的点跟着数据版本走：local 的地形是假设数据、气候是本地模拟。
                  // 别的帧用 timeline 自己的标注。
                  const status = (dot.timeMa === timeMa && variantLayerStatus?.[dot.layer]) || dot.status;
                  return (
                    <button
                      key={dot.timeMa}
                      type="button"
                      className={`coverage-dot coverage-dot--filled ${isCurrent ? 'coverage-dot--current' : ''}`}
                      style={{ left: `${(dot.timeMa / maxTime) * 100}%` }}
                      data-status={status}
                      title={`${row.nameZh} · ${formatMa(dot.timeMa)} · ${statusLabelZh(status)}`}
                      aria-label={`跳到 ${formatMa(dot.timeMa)} 的${row.nameZh}`}
                      aria-current={isCurrent ? 'true' : undefined}
                      onClick={() => {
                        onChange(dot.timeMa);
                        onPickLayer?.(row.id as LayerId);
                        onOpenProvenance?.();
                      }}
                    />
                  );
                })}
                {rowHollow.map((mark) => (
                  <span
                    key={`${mark.timeMa}-${mark.title}`}
                    className="coverage-dot coverage-dot--hollow"
                    style={{ left: `${(mark.timeMa / maxTime) * 100}%` }}
                    title={mark.title}
                  />
                ))}
              </div>
            </div>
          );
        })}
      </div>

      <p id="time-glossary" className="timeline__glossary">
        {FIXED_NOTICES.glossaryMa}
        {times.length > 0 && (
          <>
            {' 有数据的时间点：'}
            {isDense
              ? `${formatNumber(times[0])} Ma、${formatNumber(times[1])} Ma、${formatNumber(times[2])} Ma … ${formatNumber(times[times.length - 1])} Ma，共 ${times.length} 个。`
              : `${times.map((t) => `${t} Ma`).join('、')}。`}
          </>
        )}
      </p>
    </div>
  );
}

export default Timeline;
