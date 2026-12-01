/**
 * 陆占比曲线小图。横轴是时间（0 到 max），纵轴是陆地占比。
 * 一个竖线加圆点标出当前时间。数据来自 derived/land_fraction.json（paleomap_v1）。
 */

import type { LandFraction } from '../../services/derived';

interface LandFractionChartProps {
  data: LandFraction;
  maxTime: number;
  currentTime: number;
}

const W = 300;
const H = 64;
const PAD_X = 4;

export function LandFractionChart({ data, maxTime, currentTime }: LandFractionChartProps) {
  const values = data.series.map((p) => p.landFraction);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = Math.max(1e-9, max - min);
  const x = (t: number) => PAD_X + (t / maxTime) * (W - 2 * PAD_X);
  const y = (v: number) => 6 + (1 - (v - min) / span) * (H - 16);
  const points = data.series.map((p) => `${x(p.timeMa).toFixed(2)},${y(p.landFraction).toFixed(2)}`).join(' ');
  const current = data.series.reduce((best, p) => (Math.abs(p.timeMa - currentTime) < Math.abs(best.timeMa - currentTime) ? p : best), data.series[0]);
  const currentText = `${(current.landFraction * 100).toFixed(1)}%`;
  const inRange = currentTime >= 0 && currentTime <= maxTime;

  return (
    <div className="chart-block" aria-label="陆占比随时间变化">
      <p className="chart-block__title layers__label">
        陆占比 {inRange && <strong className="chart-block__value">{currentText}</strong>}
      </p>
      <svg className="chart-block__svg" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img"
        aria-label={`陆占比曲线，当前 ${inRange ? currentText : '范围外'}`}>
        <polyline points={points} fill="none" stroke="var(--accent)" strokeWidth="1.5" opacity="0.9" />
        {inRange && (
          <>
            <line x1={x(currentTime)} x2={x(currentTime)} y1={4} y2={H - 12} stroke="var(--amber)" strokeWidth="1" />
            <circle cx={x(currentTime)} cy={y(current.landFraction)} r="2.5" fill="var(--amber)" />
          </>
        )}
        <text x={PAD_X} y={H - 1} fontSize="9" fill="var(--muted)">0</text>
        <text x={W - PAD_X} y={H - 1} fontSize="9" fill="var(--muted)" textAnchor="end">{maxTime}</text>
      </svg>
    </div>
  );
}

export default LandFractionChart;
