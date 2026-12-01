/**
 * 溯源卡。点泳道上的实心点时弹出，集中展示这一层 meta 里的
 * 来源（provenance）、假设（assumptions）和警告（warnings）。
 * 内容全部来自 JSON 字段，缺哪块就不显示哪块。
 */

import type { Provenance } from '../../types/contract';
import { formatMa, statusLabelZh } from '../../logic/labels';
import type { LayerStatus } from '../../types/contract';

interface ProvenanceCardProps {
  layerLabel: string;
  status: LayerStatus;
  timeMa: number;
  provenance: Provenance | null;
  assumptions: string[];
  warnings: string[];
  onClose: () => void;
}

function provenanceRows(provenance: Provenance): [string, string][] {
  const rows: [string, string][] = [];
  if (typeof provenance.title === 'string' && provenance.title) rows.push(['名称', provenance.title]);
  if (typeof provenance.citation === 'string' && provenance.citation) rows.push(['引用', provenance.citation]);
  if (typeof provenance.license === 'string' && provenance.license) rows.push(['许可', provenance.license]);
  if (typeof provenance.doi === 'string' && provenance.doi) rows.push(['DOI', provenance.doi]);
  if (typeof provenance.landing_page === 'string' && provenance.landing_page) rows.push(['页面', provenance.landing_page]);
  if (typeof provenance.dataset_id === 'string' && provenance.dataset_id) rows.push(['数据集', provenance.dataset_id]);
  return rows;
}

export function ProvenanceCard({ layerLabel, status, timeMa, provenance, assumptions, warnings, onClose }: ProvenanceCardProps) {
  const rows = provenance ? provenanceRows(provenance) : [];
  return (
    <aside className="provenance-card" role="dialog" aria-label="数据来源">
      <div className="provenance-card__head">
        <strong>
          {layerLabel} · {formatMa(timeMa)} · {statusLabelZh(status)}
        </strong>
        <button type="button" className="provenance-card__close" onClick={onClose} aria-label="关闭数据来源">
          关闭
        </button>
      </div>
      {rows.length > 0 && (
        <>
          <h3 className="provenance-card__heading">来源</h3>
          <dl className="facts provenance-card__facts">
            {rows.map(([k, v]) => (
              <div key={k} className="provenance-card__row">
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
      {assumptions.length > 0 && (
        <>
          <h3 className="provenance-card__heading">假设</h3>
          <ul className="plain-list provenance-card__list">
            {assumptions.map((a, i) => (
              <li key={i}>{a}</li>
            ))}
          </ul>
        </>
      )}
      {warnings.length > 0 && (
        <>
          <h3 className="provenance-card__heading">警告</h3>
          <ul className="plain-list provenance-card__list">
            {warnings.map((w, i) => (
              <li key={i} className="warning-item">
                {w}
              </li>
            ))}
          </ul>
        </>
      )}
      {rows.length === 0 && assumptions.length === 0 && warnings.length === 0 && (
        <p className="provenance-card__empty">这一层的 meta 里没有来源、假设和警告信息。</p>
      )}
    </aside>
  );
}

export default ProvenanceCard;
