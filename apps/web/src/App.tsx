/**
 * 页面组装。状态只有三个：情景、时间、图层。其余全部由此推导。
 *
 * 硬规定：时间只认 timeline.points 里精确列出的点。拖到别的时间就是"没有数据"，
 * 不找最近的有数据的点，也不换图层。
 */

import { useEffect, useState } from 'react';
import type { Texture } from 'three';
import Globe from './components/globe/Globe';
import GlobeOverlay from './components/globe/GlobeOverlay';
import Timeline from './components/timeline/Timeline';
import LayerPicker from './components/layers/LayerPicker';
import Legend from './components/layers/Legend';
import ScenarioSwitch from './components/scenario/ScenarioSwitch';
import InfoPanel from './components/info/InfoPanel';
import ErrorBanner from './components/info/ErrorBanner';
import { LAYER_IDS, type AsyncStatus, type GlobeState, type LayerId, type ScenarioId } from './types/app';
import { useAsync } from './hooks/useAsync';
import type { DataSource } from './services/DataSource';
import { USE_PLACEHOLDER, createDataSource } from './services/createDataSource';
import { dataTimes, findPoint, maxTimeMa, pointHasLayer, timeKey } from './logic/timeline';
import { metaUrl, resolveTextureUrl } from './logic/urls';
import { LAYER_LABELS_ZH, formatMa, scenarioLabelZh } from './logic/labels';

export default function App() {
  const [dataSource, setDataSource] = useState<DataSource | null>(null);
  const [sourceError, setSourceError] = useState<string | null>(null);
  const [scenarioId, setScenarioId] = useState<ScenarioId>('aurica_v1');
  const [timeMa, setTimeMa] = useState(0);
  const [layer, setLayer] = useState<LayerId>('terrain');

  useEffect(() => {
    let active = true;
    createDataSource().then(
      (ds) => {
        if (active) setDataSource(ds);
      },
      (err: unknown) => {
        if (active) setSourceError(err instanceof Error ? err.message : String(err));
      },
    );
    return () => {
      active = false;
    };
  }, []);

  // 时间轴：每个情景一份，键里带情景 id，不会串。
  const timelineAsync = useAsync(
    dataSource ? `timeline:${scenarioId}` : null,
    dataSource ? () => dataSource.loadTimeline(scenarioId) : null,
  );
  const timeline = timelineAsync.data;
  const point = findPoint(timeline, timeMa);
  const hasData = point !== undefined;
  const availableLayers = LAYER_IDS.filter((l) => pointHasLayer(point, l));
  const maxTime = maxTimeMa(timeline);
  const tk = timeKey(scenarioId, timeMa);

  // 快照和元数据：只对有数据的时间读。没有数据的时间不去请求，直接显示"没有数据"。
  const snapshotAsync = useAsync(
    dataSource && hasData ? `snapshot:${tk}` : null,
    dataSource && hasData ? () => dataSource.loadSnapshot(scenarioId, timeMa) : null,
  );
  const snapshot = snapshotAsync.data;

  const metaAsync = useAsync(
    dataSource && hasData ? `meta:${tk}` : null,
    dataSource && hasData ? () => dataSource.loadMeta(scenarioId, timeMa) : null,
  );
  const meta = metaAsync.data;

  const layerAvailable = pointHasLayer(point, layer);
  const textureUrl =
    layerAvailable && dataSource
      ? resolveTextureUrl(snapshot, metaUrl(scenarioId, timeMa), meta?.layers?.[layer]?.asset, layer)
      : undefined;
  const textureAsync = useAsync<Texture>(
    dataSource && textureUrl ? `texture:${textureUrl}` : null,
    dataSource && textureUrl ? () => dataSource.loadTexture(textureUrl) : null,
  );

  // 球体此刻显示什么。按"先看有没有，再看取没取到"的顺序推导。
  const globeState = deriveGlobeState({
    timeMa,
    layer,
    timelineStatus: timelineAsync.status,
    timelineError: timelineAsync.error,
    hasTimeData: hasData,
    layerAvailable,
    snapshotStatus: snapshotAsync.status,
    snapshotError: snapshotAsync.error,
    metaStatus: metaAsync.status,
    metaError: metaAsync.error,
    textureUrl,
    textureStatus: textureAsync.status,
    textureError: textureAsync.error,
    ready: dataSource !== null && sourceError === null,
  });
  const texture = globeState.kind === 'showing' ? textureAsync.data : null;

  const errors = [
    sourceError ? { error: { key: 'source', message: sourceError }, onRetry: () => window.location.reload() } : null,
    timelineAsync.error ? { error: timelineAsync.error, onRetry: timelineAsync.retry } : null,
    snapshotAsync.error ? { error: snapshotAsync.error, onRetry: snapshotAsync.retry } : null,
    metaAsync.error ? { error: metaAsync.error, onRetry: metaAsync.retry } : null,
    textureAsync.error ? { error: textureAsync.error, onRetry: textureAsync.retry } : null,
  ].filter((e): e is NonNullable<typeof e> => e !== null);

  const layerMeta = meta?.layers?.[layer] ?? null;

  return (
    <div className="app">
      <header className="topbar">
        <h1 className="topbar__title">未来地球 · 深时演示</h1>
        {USE_PLACEHOLDER && <span className="topbar__badge">正在使用占位数据，不是真实数据</span>}
        <ScenarioSwitch
          selected={scenarioId}
          versions={{ [scenarioId]: timeline?.scenario_version }}
          onChange={setScenarioId}
        />
      </header>

      <ErrorBanner errors={errors} />

      <main className="stage">
        <section className="globe-area" aria-label="地球">
          <Globe texture={texture} />
          <GlobeOverlay
            state={globeState}
            scenarioName={scenarioLabelZh(scenarioId)}
            dataTimes={hasData ? [] : dataTimes(timeline)}
            availableLayers={availableLayers}
            onJumpTo={setTimeMa}
            onPickLayer={setLayer}
          />
          {globeState.kind === 'showing' && layerMeta && <Legend layer={layerMeta} />}
        </section>

        <InfoPanel
          scenarioId={scenarioId}
          scenarioVersion={timeline?.scenario_version ?? snapshot?.scenario_version ?? null}
          timeMa={timeMa}
          pointStatus={point?.status ?? null}
          layer={layer}
          snapshot={snapshot}
          meta={meta}
          hasData={hasData}
          timelineFailed={timelineAsync.status === 'error'}
        />
      </main>

      <footer className="controls">
        <Timeline timeline={timeline} timeMa={timeMa} maxTime={maxTime} hasData={hasData} onChange={setTimeMa} />
        <LayerPicker selected={layer} available={availableLayers} onChange={setLayer} />
      </footer>
    </div>
  );
}

interface GlobeStateInput {
  timeMa: number;
  layer: LayerId;
  ready: boolean;
  timelineStatus: AsyncStatus;
  timelineError: { message: string } | null;
  hasTimeData: boolean;
  layerAvailable: boolean;
  snapshotStatus: AsyncStatus;
  snapshotError: { message: string } | null;
  metaStatus: AsyncStatus;
  metaError: { message: string } | null;
  textureUrl: string | undefined;
  textureStatus: AsyncStatus;
  textureError: { message: string } | null;
}

function deriveGlobeState(input: GlobeStateInput): GlobeState {
  const { timeMa, layer } = input;
  if (!input.ready || input.timelineStatus === 'loading' || input.timelineStatus === 'idle') {
    return { kind: 'loading', timeMa, layer };
  }
  if (input.timelineStatus === 'error') {
    return { kind: 'error', timeMa, layer, message: input.timelineError?.message ?? '时间轴取不到。' };
  }
  if (!input.hasTimeData) return { kind: 'no-data-time', timeMa };
  if (!input.layerAvailable) return { kind: 'no-data-layer', timeMa, layer };
  if (input.snapshotStatus === 'error') {
    return { kind: 'error', timeMa, layer, message: input.snapshotError?.message ?? '快照取不到。' };
  }
  if (input.metaStatus === 'error') {
    return { kind: 'error', timeMa, layer, message: input.metaError?.message ?? '元数据取不到。' };
  }
  if (input.snapshotStatus !== 'ready' || input.metaStatus !== 'ready') {
    return { kind: 'loading', timeMa, layer };
  }
  if (!input.textureUrl) {
    return {
      kind: 'error',
      timeMa,
      layer,
      message: `时间轴说 ${formatMa(timeMa)} 有${LAYER_LABELS_ZH[layer]}，但快照里没有贴图地址。`,
    };
  }
  if (input.textureStatus === 'error') {
    return { kind: 'error', timeMa, layer, message: input.textureError?.message ?? '贴图取不到。' };
  }
  if (input.textureStatus !== 'ready') return { kind: 'loading', timeMa, layer };
  return { kind: 'showing', timeMa, layer };
}
