/**
 * 时间轴。0 到 250 Ma 的滑块，下面标出有数据的时间点。
 * 滑块的值就是用户选的时间，界面不会把它改成最近的有数据的点。
 */

import type { Timeline as TimelineData } from '../../types/contract';
import { FIXED_NOTICES, formatMa } from '../../logic/labels';
import { dataTimes } from '../../logic/timeline';

interface TimelineProps {
  timeline: TimelineData | null;
  timeMa: number;
  maxTime: number;
  hasData: boolean;
  onChange: (timeMa: number) => void;
}

export function Timeline({ timeline, timeMa, maxTime, hasData, onChange }: TimelineProps) {
  const times = dataTimes(timeline);
  const valueText = hasData ? formatMa(timeMa) : `${formatMa(timeMa)}，没有数据`;
  const maxIsDataPoint = times.includes(maxTime);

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
        {times.map((t) => {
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
      <p id="time-glossary" className="timeline__glossary">
        {FIXED_NOTICES.glossaryMa}
        {times.length > 0 && <> 有数据的时间点：{times.map((t) => `${t} Ma`).join('、')}。</>}
      </p>
    </div>
  );
}

export default Timeline;
