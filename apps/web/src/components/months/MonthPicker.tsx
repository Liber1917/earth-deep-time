/**
 * 逐月控制。只给 meta 里 layers[图层].months 存在的气候图层用（现阶段是 paleomap_v1
 * 的本地模拟气候）；没有 months 的图层整个不渲染。
 *
 * "年均" 是年平均贴图（meta 的 asset）；选月份看约定地址的逐月贴图。
 * "播放" 让 12 个月自动循环，播放中按钮变成"暂停"，速度可选 0.5×/1×/2×。
 */

export type MonthSpeed = 0.5 | 1 | 2;

const SPEEDS: MonthSpeed[] = [0.5, 1, 2];

interface MonthPickerProps {
  /** 可选月份，来自 meta 的 layers[图层].months。 */
  months: number[];
  /** 当前选中的月份；null 是年均。 */
  selected: number | null;
  playing: boolean;
  /** 播放速度的倍率。 */
  speed: MonthSpeed;
  onSelect: (month: number | null) => void;
  onPlayToggle: () => void;
  onSpeedChange: (speed: MonthSpeed) => void;
}

const SPEED_LABEL: Record<MonthSpeed, string> = { 0.5: '0.5×', 1: '1×', 2: '2×' };

export function MonthPicker({ months, selected, playing, speed, onSelect, onPlayToggle, onSpeedChange }: MonthPickerProps) {
  if (months.length === 0) return null;
  return (
    <div className="months" role="group" aria-label="月份">
      <p className="months__label layers__label">月份</p>
      <div className="months__buttons">
        <button
          type="button"
          className={`month-btn ${selected === null ? 'month-btn--selected' : ''}`}
          aria-pressed={selected === null}
          onClick={() => onSelect(null)}
        >
          年均
        </button>
        {months.map((m) => (
          <button
            key={m}
            type="button"
            className={`month-btn ${selected === m ? 'month-btn--selected' : ''}`}
            aria-pressed={selected === m}
            onClick={() => onSelect(m)}
          >
            {m}月
          </button>
        ))}
        <button
          type="button"
          className="month-btn month-btn--play"
          aria-pressed={playing}
          onClick={onPlayToggle}
        >
          {playing ? '暂停' : '播放'}
        </button>
        {SPEEDS.map((s) => (
          <button
            key={s}
            type="button"
            className={`month-btn month-btn--speed ${s === speed ? 'month-btn--speed-on' : ''}`}
            aria-pressed={s === speed}
            aria-label={`播放速度 ${SPEED_LABEL[s]}`}
            onClick={() => onSpeedChange(s)}
          >
            {SPEED_LABEL[s]}
          </button>
        ))}
      </div>
    </div>
  );
}

export default MonthPicker;
