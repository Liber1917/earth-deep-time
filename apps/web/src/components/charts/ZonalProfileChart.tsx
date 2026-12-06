/**
 * 纬向温度剖线小图。横轴是纬度（北 90 到南 -90），纵轴是纬带平均气温。
 * 有数据的几个时间点画浅色底曲线，离当前时间最近的那条用 accent 高亮。
 * 数据来自 derived/zonal_profile.json 里当前情景的那一份（本地模拟）。
 * 2026-12-06 之前只给 paleomap_v1 画，现在哪个情景有本地气候就画哪个（ADR-015）。
 */

import type { ZonalProfile } from '../../services/derived';

interface ZonalProfileChartProps {
  data: ZonalProfile;
  currentTime: number;
}

const W = 300;
const H = 84;
const PAD_X = 4;

export function ZonalProfileChart({ data, currentTime }: ZonalProfileChartProps) {
  const lats = data.profile[0]?.lat ?? [];
  const north = lats[0] ?? 90;
  const south = lats[lats.length - 1] ?? -90;
  const all = data.profile.flatMap((e) => e.tsurf);
  const min = Math.min(...all);
  const max = Math.max(...all);
  const span = Math.max(1e-9, max - min);
  const x = (lat: number) => PAD_X + ((north - lat) / (north - south)) * (W - 2 * PAD_X);
  const y = (v: number) => 6 + (1 - (v - min) / span) * (H - 22);
  const line = (entry: { lat: number[]; tsurf: number[] }) =>
    entry.lat.map((lat, i) => `${x(lat).toFixed(2)},${y(entry.tsurf[i]).toFixed(2)}`).join(' ');
  const current = data.profile.reduce(
    (best, e) => (Math.abs(e.timeMa - currentTime) < Math.abs(best.timeMa - currentTime) ? e : best),
    data.profile[0],
  );
  const inRange = data.profile.some((e) => e.timeMa === currentTime);

  return (
    <div className="chart-block" aria-label="纬向平均温度">
      <p className="chart-block__title layers__label">
        纬向平均温度（本地模拟）
        {inRange && <strong className="chart-block__value">当前 {current.timeMa} Ma</strong>}
      </p>
      <svg className="chart-block__svg" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img"
        aria-label="纬向平均温度曲线，浅色是其他时间，亮色是当前时间">
        {data.profile.map((e) =>
          e.timeMa === currentTime ? null : (
            <polyline key={e.timeMa} points={line(e)} fill="none" stroke="var(--muted)" strokeWidth="1" opacity="0.25" />
          ),
        )}
        <polyline points={line(current)} fill="none" stroke="var(--accent)" strokeWidth="1.8" />
        <text x={PAD_X} y={H - 1} fontSize="9" fill="var(--muted)">北 {Math.round(north)}°</text>
        <text x={W / 2} y={H - 1} fontSize="9" fill="var(--muted)" textAnchor="middle">0°</text>
        <text x={W - PAD_X} y={H - 1} fontSize="9" fill="var(--muted)" textAnchor="end">南 {Math.round(-south)}°</text>
      </svg>
    </div>
  );
}

export default ZonalProfileChart;
