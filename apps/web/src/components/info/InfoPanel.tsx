/**
 * 信息面板。上面的说明文字全部来自 JSON 字段，只有最上面那句固定提示是写死的。
 * 面向不懂地球科学的设定人员：字号够大、对比度够高、每条一句话。
 */

import type { ReactNode } from 'react';
import type { LayerId, ScenarioId } from '../../types/app';
import type { LayerStatus, ScenarioMeta, Snapshot } from '../../types/contract';
import { FIXED_NOTICES, formatMa, formatNumber, layerLabelZh, scenarioLabelZh, scenarioNoteZh, statusLabelZh } from '../../logic/labels';

interface InfoPanelProps {
  scenarioId: ScenarioId;
  scenarioVersion: string | null;
  timeMa: number;
  /** 时间点状态，来自 timeline.points[].status。没有数据的时间是 null。 */
  pointStatus: string | null;
  layer: LayerId;
  snapshot: Snapshot | null;
  meta: ScenarioMeta | null;
  /** 没有数据时为真，面板只显示时间和情景。 */
  hasData: boolean;
  /** 时间轴本身取不到。这时"有没有数据"是无法判断的，不能写成"没有数据"。 */
  timelineFailed: boolean;
  /** 逐月视图选中的月份；null 是年均。选了月份时全球平均值要注明是年均值。 */
  climateMonth?: number | null;
}

export function InfoPanel({ scenarioId, scenarioVersion, timeMa, pointStatus, layer, snapshot, meta, hasData, timelineFailed, climateMonth }: InfoPanelProps) {
  const layerMeta = meta?.layers?.[layer] ?? null;
  const assumptions = mergeLists(snapshot?.assumptions, meta?.assumptions);
  const warnings = mergeLists(snapshot?.warnings, meta?.warnings);
  const provenance = meta?.provenance;

  return (
    <aside className="info" aria-label="信息面板">
      <p className="info__notice">{FIXED_NOTICES.notPrediction}</p>

      <section className="info__section">
        <h2 className="info__heading">当前</h2>
        <dl className="facts">
          <dt>时间</dt>
          <dd>{formatMa(timeMa)}</dd>
          <dt>情景</dt>
          <dd>
            {scenarioLabelZh(scenarioId)}
            <span className="facts__muted">
              {' '}
              （{scenarioId}
              {scenarioVersion ? `，版本 ${scenarioVersion}` : ''}）
            </span>
          </dd>
          <dt>时间点</dt>
          <dd>{timelineFailed ? '无法判断（时间轴取不到）' : hasData && pointStatus ? statusLabelZh(pointStatus) : '没有数据'}</dd>
        </dl>
        <p className="info__glossary">{FIXED_NOTICES.glossaryScenario}</p>
        {scenarioNoteZh(scenarioId) && <p className="info__scenario-note">{scenarioNoteZh(scenarioId)}</p>}
      </section>

      {!hasData && !timelineFailed && (
        <section className="info__section">
          <p className="info__nodata">
            {formatMa(timeMa)}：没有数据。
            <br />
            {FIXED_NOTICES.noDataMeaning}
          </p>
        </section>
      )}

      {hasData && snapshot && (() => {
        // 状态表跟当前数据版本走：变体 meta 里每层的真实状态优先（local 地形是假设数据、
        // 气候是本地模拟），meta 没有的层（plate_boundaries）退回 snapshot 的标注。
        const statusById: Record<string, LayerStatus> = { ...(snapshot.layer_status ?? {}) };
        if (meta) {
          for (const [id, lm] of Object.entries(meta.layers)) statusById[id] = lm.status;
        }
        return (
          <section className="info__section">
            <h2 className="info__heading">每一层的状态</h2>
            <table className="status-table">
              <thead>
                <tr>
                  <th scope="col">图层</th>
                  <th scope="col">状态</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(statusById).map(([id, status]) => (
                  <tr key={id} className={id === layer ? 'status-table__current' : ''}>
                    <th scope="row">{layerLabelZh(id)}</th>
                    <td className={status === 'data_unavailable' ? 'facts__muted' : ''}>{statusLabelZh(status)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        );
      })()}

      {hasData && meta && (
        <section className="info__section">
          <h2 className="info__heading">当前图层</h2>
          <dl className="facts">
            <dt>图层</dt>
            <dd>{layerMeta ? layerMeta.label_zh : layerLabelZh(layer)}</dd>
            <dt>状态</dt>
            <dd>{layerMeta ? statusLabelZh(layerMeta.status) : '元数据里没有这一层'}</dd>
            <dt>分辨率</dt>
            <dd>{meta.resolution}</dd>
            {layerMeta && (
              <>
                <dt>单位</dt>
                <dd>{layerMeta.units ?? layerMeta.units_note ?? '文件里没有提供'}</dd>
                {/* 管线会写 null 表示没有这个数（paleomap_v1 的地形），按没有处理。
                    meta 里的全球平均值是年平均值；逐月视图下注明，免得被当成当月的平均值。 */}
                {layerMeta.global_mean != null && (
                  <>
                    <dt>全球平均值{climateMonth != null ? '（年均）' : ''}</dt>
                    <dd>
                      {formatNumber(layerMeta.global_mean)}
                      {layerMeta.units ? ` ${layerMeta.units}` : ''}
                    </dd>
                  </>
                )}
                {layerMeta.min != null && layerMeta.max != null && (
                  <>
                    <dt>数据范围</dt>
                    <dd>
                      {formatNumber(layerMeta.min)} 到 {formatNumber(layerMeta.max)}
                      {layerMeta.units ? ` ${layerMeta.units}` : ''}
                    </dd>
                  </>
                )}
              </>
            )}
          </dl>
        </section>
      )}

      {hasData && meta && provenance && (
        <section className="info__section">
          <h2 className="info__heading">来源</h2>
          <dl className="facts">
            {provenance.title && (
              <>
                <dt>数据集</dt>
                <dd>{provenance.title}</dd>
              </>
            )}
            {provenance.citation && (
              <>
                <dt>引用</dt>
                <dd>{provenance.citation}</dd>
              </>
            )}
            <dt>许可证</dt>
            <dd>{provenance.license ?? '没有提供'}</dd>
            {provenance.doi && (
              <>
                <dt>DOI</dt>
                <dd>
                  <ExternalLink href={asUrl(provenance.doi)}>{provenance.doi}</ExternalLink>
                </dd>
              </>
            )}
            {provenance.landing_page && (
              <>
                <dt>页面</dt>
                <dd>
                  <ExternalLink href={provenance.landing_page}>{provenance.landing_page}</ExternalLink>
                </dd>
              </>
            )}
            {Array.isArray(provenance.members) && provenance.members.length > 0 && (
              <>
                <dt>用到的文件</dt>
                <dd>
                  <ul className="plain-list">
                    {provenance.members.map((m) => (
                      <li key={m}>{m}</li>
                    ))}
                  </ul>
                </dd>
              </>
            )}
          </dl>
          {snapshot && snapshot.provenance_refs.length > 0 && (
            <>
              <h3 className="info__subheading">来源链接</h3>
              <ul className="plain-list">
                {snapshot.provenance_refs.map((ref) => (
                  <li key={ref}>
                    <ExternalLink href={asUrl(ref)}>{ref}</ExternalLink>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
      )}

      {hasData && (
        <>
          <section className="info__section">
            <h2 className="info__heading">假设</h2>
            {assumptions.length > 0 ? (
              <ol className="plain-list plain-list--numbered">
                {assumptions.map((a) => (
                  <li key={a}>{a}</li>
                ))}
              </ol>
            ) : (
              <p className="facts__muted">没有列出假设。</p>
            )}
          </section>
          <section className="info__section">
            <h2 className="info__heading">警告</h2>
            {warnings.length > 0 ? (
              <ul className="plain-list">
                {warnings.map((w) => (
                  <li key={w} className="warning-item">
                    {w}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="facts__muted">没有列出警告。</p>
            )}
          </section>
        </>
      )}
    </aside>
  );
}

/** 把两个来源的列表合在一起，去掉重复的，保持先后顺序。 */
function mergeLists(first?: string[], second?: string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const item of [...(first ?? []), ...(second ?? [])]) {
    if (typeof item === 'string' && !seen.has(item)) {
      seen.add(item);
      out.push(item);
    }
  }
  return out;
}

/** DOI 可能只是 "10.xxxx/yyyy"，补成可以点的地址。 */
function asUrl(value: string): string {
  if (/^https?:\/\//i.test(value)) return value;
  return `https://doi.org/${value}`;
}

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  const empty = !href || href === 'https://doi.org/';
  if (empty) return <span>{children}</span>;
  return (
    <a className="info__link" href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  );
}

export default InfoPanel;
