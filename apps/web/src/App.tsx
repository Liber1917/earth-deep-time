/**
 * 页面组装。状态有五个：视图、情景、时间、图层、地形版本。其余全部由此推导。
 *
 * 硬规定：时间只认 timeline.points 里精确列出的点。拖到别的时间就是"没有数据"，
 * 不找最近的有数据的点，也不换图层。
 *
 * 两个视图（2D 地图是默认，3D 地球）读同一张贴图，时间、情景、图层只有一个来源。
 * 2D 的缩放和平移放在 ref 里：切到 3D 再切回来，原样恢复。
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import type { Texture } from 'three';
import Globe from './components/globe/Globe';
import GlobeOverlay from './components/globe/GlobeOverlay';
import MapView from './components/map/MapView';
import StageTopbar from './components/view/StageTopbar';
import ViewSwitch from './components/view/ViewSwitch';
import Timeline from './components/timeline/Timeline';
import LayerPicker from './components/layers/LayerPicker';
import Legend from './components/layers/Legend';
import ScenarioSwitch from './components/scenario/ScenarioSwitch';
import VariantPicker from './components/variants/VariantPicker';
import InfoPanel from './components/info/InfoPanel';
import ErrorBanner from './components/info/ErrorBanner';
import {
  LAYER_IDS,
  type AsyncStatus,
  type GlobeState,
  type LayerId,
  type ScenarioId,
  type VariantId,
  type ViewId,
  VARIANT_IDS,
} from './types/app';
import { MAP_VIEW_FIT, type MapView as MapViewSpec } from './logic/mapView';
import { loadViewPreference, saveViewPreference } from './logic/viewPreference';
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
  // 地形版本（情景端点才有得选）。切情景重置回带山版。
  const [terrainVariant, setTerrainVariant] = useState<VariantId>('mtns');

  // 视图：默认 2D 地图，记在浏览器里，下次打开还是它。
  const [view, setView] = useState<ViewId>(loadViewPreference);
  const changeView = (next: ViewId) => {
    setView(next);
    saveViewPreference(next);
  };

  // 2D 地图的缩放和平移。ref 存准确值，React 状态只留"是否放大过"给按钮用。
  const mapViewRef = useRef<MapViewSpec>(MAP_VIEW_FIT);
  const [mapZoomed, setMapZoomed] = useState(false);
  const [mapResetToken, setMapResetToken] = useState(0);
  const handleMapViewChange = useCallback((next: MapViewSpec) => {
    mapViewRef.current = next;
    const zoomed = next.zoom > 1;
    setMapZoomed((prev) => (prev === zoomed ? prev : zoomed));
  }, []);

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

  // 地形版本：只有 timeline point 列出的版本能选（现在只有情景端点有）。
  // 状态里存的版本在这个点没有时，落回 mtns 主版本（原路径）。
  const availableVariants = (point?.variants ?? []).filter((v): v is VariantId =>
    (VARIANT_IDS as readonly string[]).includes(v),
  );
  const variant = availableVariants.includes(terrainVariant) ? terrainVariant : 'mtns';

  // 快照和元数据：只对有数据的时间读。没有数据的时间不去请求，直接显示"没有数据"。
  // 快照只有主版本一份（变体没有单独的 snapshot 文件，layer_status 相同），键不用带 variant；
  // meta 按版本各有一份，键里必须带 variant，不然切换时会互相串。
  const snapshotAsync = useAsync(
    dataSource && hasData ? `snapshot:${tk}` : null,
    dataSource && hasData ? () => dataSource.loadSnapshot(scenarioId, timeMa) : null,
  );
  const snapshot = snapshotAsync.data;

  const metaAsync = useAsync(
    dataSource && hasData ? `meta:${tk}:${variant}` : null,
    dataSource && hasData ? () => dataSource.loadMeta(scenarioId, timeMa, variant) : null,
  );
  const meta = metaAsync.data;

  const layerAvailable = pointHasLayer(point, layer);
  const textureUrl =
    layerAvailable && dataSource
      ? resolveTextureUrl(snapshot, metaUrl(scenarioId, timeMa, variant), meta?.layers?.[layer]?.asset, layer, variant)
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
          onChange={(id) => {
            setScenarioId(id);
            setTerrainVariant('mtns');
          }}
        />
      </header>

      <ErrorBanner errors={errors} />

      <main className="stage">
        <section className="globe-area" aria-label={view === 'map' ? '地图' : '地球'}>
          {view === 'map' ? (
            <MapView
              texture={texture}
              initialView={mapViewRef.current}
              resetToken={mapResetToken}
              onViewChange={handleMapViewChange}
            />
          ) : (
            <Globe texture={texture} />
          )}
          <GlobeOverlay
            state={globeState}
            dataTimes={hasData ? [] : dataTimes(timeline)}
            availableLayers={availableLayers}
            onJumpTo={setTimeMa}
            onPickLayer={setLayer}
          />
          {globeState.kind === 'showing' && layerMeta && <Legend layer={layerMeta} />}
          <StageTopbar state={globeState} scenarioName={scenarioLabelZh(scenarioId)}>
            <ViewSwitch view={view} onChange={changeView} />
            {view === 'map' && mapZoomed && (
              <button type="button" className="map-btn" onClick={() => setMapResetToken((t) => t + 1)}>
                回到全图
              </button>
            )}
          </StageTopbar>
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
        <Timeline
          timeline={timeline}
          timeMa={timeMa}
          layer={layer}
          maxTime={maxTime}
          hasData={hasData}
          onChange={setTimeMa}
          onPickLayer={setLayer}
        />
        <div className="controls-side">
          <VariantPicker available={availableVariants} selected={variant} onChange={setTerrainVariant} />
          <LayerPicker selected={layer} available={availableLayers} onChange={setLayer} />
        </div>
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
