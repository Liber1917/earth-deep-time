/**
 * 对比模式里的一格：一个固定的（情景，时间，图层，月份）组合，自己拉数据自己画。
 * 视图固定为全图（不跟随主画面的缩放平移）。
 * 数据加载走 useAsync，键里带情景和时间，和主画面的缓存互不干扰。
 */

import type { Texture } from 'three';
import type { LayerId, ScenarioId } from '../../types/app';
import type { DataSource } from '../../services/DataSource';
import { useAsync } from '../../hooks/useAsync';
import { formatMa, statusLabelZh } from '../../logic/labels';
import { metaUrl, resolveTextureUrl } from '../../logic/urls';
import { MAP_VIEW_FIT } from '../../logic/mapView';
import MapView from '../map/MapView';

interface ComparePaneProps {
  dataSource: DataSource;
  scenarioId: ScenarioId;
  timeMa: number;
  layer: LayerId;
  /** 逐月视图的月份；null 是年均。基线帧没有逐月数据时落回年均。 */
  month: number | null;
  caption: string;
}

export function ComparePane({ dataSource, scenarioId, timeMa, layer, month, caption }: ComparePaneProps) {
  const snapshotAsync = useAsync(`compare:snapshot:${scenarioId}@${timeMa}`, () =>
    dataSource.loadSnapshot(scenarioId, timeMa),
  );
  const snapshot = snapshotAsync.data;
  const layerAvailable = snapshot?.layer_status?.[layer] !== undefined && snapshot?.layer_status?.[layer] !== 'data_unavailable';

  const metaAsync = useAsync(
    layerAvailable ? `compare:meta:${scenarioId}@${timeMa}` : null,
    layerAvailable ? () => dataSource.loadMeta(scenarioId, timeMa) : null,
  );
  const meta = metaAsync.data;
  const layerMeta = layer === 'terrain' ? meta?.layers?.terrain : meta?.layers?.[layer];
  const months = layerMeta?.months ?? [];
  const effectiveMonth = months.includes(month as number) ? month : null;

  const textureUrl =
    layerAvailable && meta
      ? resolveTextureUrl(snapshot, metaUrl(scenarioId, timeMa), layerMeta?.asset, layer, undefined, effectiveMonth)
      : undefined;
  const textureAsync = useAsync<Texture>(
    textureUrl ? `compare:texture:${textureUrl}` : null,
    textureUrl ? () => dataSource.loadTexture(textureUrl) : null,
  );
  const texture = textureAsync.status === 'ready' ? textureAsync.data : null;
  const status = snapshot?.layer_status?.[layer];

  return (
    <div className="compare-pane-inner">
      <MapView texture={texture} initialView={MAP_VIEW_FIT} resetToken={0} onViewChange={() => {}} />
      <p className="compare-caption">
        {caption} · {formatMa(timeMa)} · {layerMeta?.label_zh ?? undefined}
        {status ? ` · ${statusLabelZh(status)}` : ''}
        {effectiveMonth !== null ? ` · ${effectiveMonth}月` : ''}
      </p>
      {!layerAvailable && <p className="compare-caption compare-caption--nodata">基线帧没有这一层</p>}
    </div>
  );
}

export default ComparePane;
