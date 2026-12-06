/**
 * 页面组装。状态有六个：视图、情景、时间、图层、地形版本、逐月。其余全部由此推导。
 * 另有一组界面开关：A/B 对比、三情景对比、板块速度箭头、城市漂移、点选探针、溯源卡。
 *
 * 硬规定：时间只认 timeline.points 里精确列出的点。拖到别的时间就是"没有数据"，
 * 不找最近的有数据的点，也不换图层。
 *
 * 两个视图（2D 地图是默认，3D 地球）读同一张贴图，时间、情景、图层只有一个来源。
 * 2D 的缩放和平移放在 ref 里：切到 3D 再切回来，原样恢复。
 *
 * 视图/情景/时间/图层/月份/地形版本会同步进地址栏，打开链接时还原（见 logic/urlState.ts）。
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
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
import MonthPicker, { type MonthSpeed } from './components/months/MonthPicker';
import ComparePane from './components/compare/ComparePane';
import LandFractionChart from './components/charts/LandFractionChart';
import ZonalProfileChart from './components/charts/ZonalProfileChart';
import ProvenanceCard from './components/provenance/ProvenanceCard';
import TourOverlay from './components/tour/TourOverlay';
import { sampleTexturePixel } from './components/map/probePixel';
import { TOUR_DWELL_MS, TOUR_SCENES } from './data/tour';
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
import type { LayerMeta, LayerStatus } from './types/contract';
import { MAP_VIEW_FIT, type MapView as MapViewSpec } from './logic/mapView';
import { loadViewPreference, saveViewPreference } from './logic/viewPreference';
import { readUrlState, writeUrlState } from './logic/urlState';
import { formatLonLat, invertLegend, invertNamedLegend } from './logic/probe';
import { useAsync } from './hooks/useAsync';
import type { DataSource } from './services/DataSource';
import { USE_PLACEHOLDER, createDataSource } from './services/createDataSource';
import {
  loadCompareSets,
  loadDriftPaths,
  loadLandFraction,
  loadPlateVelocities,
  loadZonalProfileFile,
} from './services/derived';
import { dataTimes, findPoint, maxTimeMa, pointHasLayer, timeKey } from './logic/timeline';
import { assetFromMeta, assetUrl, metaUrl, resolveTextureUrl } from './logic/urls';
import { LAYER_LABELS_ZH, VARIANT_NOTES_ZH, formatMa, formatNumber, layerLabelZh, scenarioLabelZh, statusLabelZh } from './logic/labels';

/** 地址栏里带参数时的初始状态（校验过的才用）。 */
const INITIAL_URL = readUrlState(window.location.search);

export default function App() {
  const [dataSource, setDataSource] = useState<DataSource | null>(null);
  const [sourceError, setSourceError] = useState<string | null>(null);
  const [scenarioId, setScenarioId] = useState<ScenarioId>(INITIAL_URL.scenario ?? 'aurica_v1');
  const [timeMa, setTimeMa] = useState(INITIAL_URL.timeMa ?? 0);
  const [layer, setLayer] = useState<LayerId>(INITIAL_URL.layer ?? 'terrain');
  // 地形版本（情景端点才有得选）。null = 用户没选过，按默认规则：端点有 local（本项目
  // 的本地模拟版）就默认 local，否则 mtns（论文带山版）。切情景重置回默认规则。
  const [terrainVariant, setTerrainVariant] = useState<VariantId | null>(INITIAL_URL.variant ?? null);
  // 气候图层的逐月视图：null 是年均。只有 meta 里带 months 的图层（paleomap_v1 的气候）能用。
  // 切情景重置回年均。
  const [climateMonth, setClimateMonth] = useState<number | null>(INITIAL_URL.month ?? null);
  const [monthPlaying, setMonthPlaying] = useState(false);
  const [monthSpeed, setMonthSpeed] = useState<MonthSpeed>(1);
  // 气候层的不透明度（垫底地形透出来）。1 是完全盖住。
  const [climateOpacity, setClimateOpacity] = useState(1);
  // tsurf 的距平视图：年平均 / 年较差 / 较现代（只有 meta 给了 range/delta 资产才可用）。
  const [tsurfView, setTsurfView] = useState<'normal' | 'range' | 'delta'>('normal');
  // 对比模式：关 / 双屏（当前 vs 基线，可拖分割线）/ 三情景并排。
  const [compareMode, setCompareMode] = useState<'off' | 'pair' | 'triple'>('off');
  const [compareBaseline, setCompareBaseline] = useState<{ scenario: ScenarioId; timeMa: number }>({
    scenario: INITIAL_URL.scenario ?? 'aurica_v1',
    timeMa: 0,
  });
  const [compareSplit, setCompareSplit] = useState(50);
  // 点选探针：地图上单击的位置（经纬度）。
  const [probe, setProbe] = useState<{ lon: number; lat: number } | null>(null);
  const handleProbe = useCallback((lon: number, lat: number) => setProbe({ lon, lat }), []);
  // 溯源卡开关（点泳道实心点打开）。
  const [provenanceOpen, setProvenanceOpen] = useState(false);
  // paleomap 的叠加开关：板块速度箭头、城市漂移轨迹。
  const [showArrows, setShowArrows] = useState(false);
  const [showDrift, setShowDrift] = useState(false);
  // 导览模式：激活后按 TOUR_SCENES 剧本逐幕切换界面，可暂停/上一步/下一步/退出。
  const [tourActive, setTourActive] = useState(false);
  const [tourIndex, setTourIndex] = useState(0);
  const [tourPaused, setTourPaused] = useState(false);

  // 视图：默认 2D 地图，记在浏览器里；地址栏带 v 参数时以地址为准。
  const [view, setView] = useState<ViewId>(INITIAL_URL.view ?? loadViewPreference);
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
  // 用户选过就跟着用户；没选过或选中的版本在这个点没有时，按默认规则——
  // 有 local（本项目的本地模拟版）先选 local，否则 mtns 主版本（原路径）。
  const availableVariants = (point?.variants ?? []).filter((v): v is VariantId =>
    (VARIANT_IDS as readonly string[]).includes(v),
  );
  const variant = (() => {
    if (terrainVariant !== null && availableVariants.includes(terrainVariant)) return terrainVariant;
    if (availableVariants.includes('local')) return 'local';
    return 'mtns';
  })();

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
  const layerMeta = meta?.layers?.[layer] ?? null;

  // tsurf 的距平视图：meta 给了 range/delta 资产才有得选（现在只有 paleomap_v1 的气候帧有）。
  const tsurfViewActive = layer === 'tsurf' && tsurfView !== 'normal';
  const tsurfViewAsset =
    tsurfView === 'range' ? layerMeta?.range_asset : tsurfView === 'delta' ? layerMeta?.delta_asset : undefined;
  const tsurfViewUsable = layer === 'tsurf' && (tsurfView === 'normal' || tsurfViewAsset !== undefined);
  const effectiveTsurfView: 'normal' | 'range' | 'delta' = tsurfViewUsable ? tsurfView : 'normal';

  // 距平视图下用配套的色标和说明，全球平均值是年平均的概念，不适用于年较差/较现代，隐藏。
  const displayLayerMeta: LayerMeta | null = useMemo(() => {
    if (!layerMeta || layer !== 'tsurf' || effectiveTsurfView === 'normal') return layerMeta;
    if (effectiveTsurfView === 'range' && layerMeta.range_legend) {
      return { ...layerMeta, legend: layerMeta.range_legend, legend_note: layerMeta.range_note, global_mean: undefined };
    }
    if (effectiveTsurfView === 'delta' && layerMeta.delta_legend) {
      return { ...layerMeta, legend: layerMeta.delta_legend, legend_note: layerMeta.delta_note, global_mean: undefined };
    }
    return layerMeta;
  }, [layerMeta, layer, effectiveTsurfView]);

  const displayMeta: typeof meta = useMemo(() => {
    if (!meta || !displayLayerMeta || displayLayerMeta === layerMeta) return meta;
    return { ...meta, layers: { ...meta.layers, [layer]: displayLayerMeta } };
  }, [meta, displayLayerMeta, layerMeta, layer]);

  // 当前版本 meta 里每层的真实状态（local 地形是假设数据、气候是本地模拟）。
  // 给泳道点悬停用：只对当前帧的点生效，别的帧还是 timeline 自己的标注。
  const variantStatusMap: Record<string, LayerStatus> | null = meta
    ? Object.fromEntries(Object.entries(meta.layers).map(([id, lm]) => [id, lm.status]))
    : null;

  // 逐月：meta 的 layers[图层].months 列出可选月份（paleomap_v1 的气候）。状态里存的月份
  // 这一层没有时，落回年均（null）。距平视图是年平均的派生，不提供逐月。
  const layerMonths = effectiveTsurfView === 'normal' ? displayLayerMeta?.months ?? [] : [];
  const month = layerMonths.includes(climateMonth as number) ? climateMonth : null;

  const layerAvailable = pointHasLayer(point, layer);
  const textureUrl = (() => {
    if (!layerAvailable || !dataSource) return undefined;
    if (tsurfViewActive) {
      // 距平贴图（年较差/较现代）和年平均贴图在同一个目录：优先用 snapshot 里记的年平均地址换
      // 文件名后缀（snapshot 记的是真实位置；meta 的 range_asset/delta_asset 还是旧的相对路径写法，
      // 按 meta 目录拼会拼错）。snapshot 没有才退回 meta 的字段。
      const suffix = effectiveTsurfView === 'range' ? '_range' : '_delta';
      const fromSnapshot = snapshot?.assets?.[layer];
      if (typeof fromSnapshot === 'string' && fromSnapshot.length > 0) {
        return assetUrl(fromSnapshot.replace(/\.png$/, `${suffix}.png`));
      }
      if (tsurfViewAsset) {
        return assetFromMeta(metaUrl(scenarioId, timeMa, variant), tsurfViewAsset);
      }
      return undefined;
    }
    return resolveTextureUrl(snapshot, metaUrl(scenarioId, timeMa, variant), meta?.layers?.[layer]?.asset, layer, variant, month);
  })();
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
  // 逐月播放时贴图每 0.45/speed 秒换一张：新贴图加载的几十毫秒里沿用上一帧，别闪灰轮廓。
  const lastTextureRef = useRef<Texture | null>(null);
  useEffect(() => {
    if (textureAsync.data) lastTextureRef.current = textureAsync.data;
  }, [textureAsync.data]);

  // 播放：12 个月自动循环，1× 约 450 毫秒一个月，0.5×/2× 等比例放慢加快。
  // 播放中当前层没有逐月数据就自动停。导览暂停时月份动画也一起冻结。
  useEffect(() => {
    if (!monthPlaying || tourPaused) return;
    const id = setInterval(() => {
      setClimateMonth((m) => (m === null || m >= 12 ? 1 : m + 1));
    }, 450 / monthSpeed);
    return () => clearInterval(id);
  }, [monthPlaying, monthSpeed, tourPaused]);

  // 播放中如果当前层真的没有逐月数据（meta 已加载、months 里没有），自动停。
  // meta 还在加载（layerMeta 为 null）时不急停，等数据到了再判断——导览自动切幕时
  // 逐月状态会先于 meta 到达，这里急停会把刚点开的播放掐灭。
  useEffect(() => {
    if (!monthPlaying) return;
    if (layerMeta === null) return;
    if (!(layerMeta.months ?? []).includes(climateMonth ?? -1)) setMonthPlaying(false);
  }, [monthPlaying, layerMeta, climateMonth]);

  const toggleMonthPlay = useCallback(() => {
    setMonthPlaying((playing) => {
      if (playing) return false;
      setClimateMonth((m) => m ?? 1);
      return true;
    });
  }, []);

  // 键盘快捷键：空格播放/暂停，左右方向键逐月步进。
  // 输入框、下拉框和画布不抢（画布的方向键是平移，滑块的方向键是改时间）。
  // 导览播放时这些快捷键让位给导览（导览自己接管空格和方向键）。
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const tag = target?.tagName;
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
      if (target?.classList.contains('globe-canvas')) return;
      if (layerMonths.length === 0 || tourActive) return;
      if (event.code === 'Space') {
        event.preventDefault();
        toggleMonthPlay();
      } else if (event.key === 'ArrowLeft') {
        event.preventDefault();
        setClimateMonth((m) => (m === null || m === 12 ? 12 : m - 1));
      } else if (event.key === 'ArrowRight') {
        event.preventDefault();
        setClimateMonth((m) => (m === null || m === 12 ? 1 : m + 1));
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [layerMonths.length, toggleMonthPlay, tourActive]);

  // 正在显示的贴图。逐月切换加载的几十毫秒里沿用上一帧，别闪灰轮廓。
  const texture =
    globeState.kind === 'showing'
      ? textureAsync.data
      : month !== null && textureAsync.status === 'loading'
        ? lastTextureRef.current
        : null;

  // 气候层半透明时垫底的地形贴图。不透明度拉满时不加载（和原来的显示完全一样）。
  // 垫底地形跟当前版本走：变体（ctrl/pd/local）的地形以变体 meta 的贴图为准（同一套寻址），
  // mtns 主版本用 snapshot 里记的地址。meta 还没到时不垫，等一帧。
  const terrainAssetUrl = (() => {
    if (variant === 'mtns' || meta === null) return snapshot?.assets?.terrain;
    return resolveTextureUrl(snapshot, metaUrl(scenarioId, timeMa, variant), meta.layers.terrain?.asset, 'terrain', variant);
  })();
  const baseTextureAsync = useAsync<Texture>(
    dataSource !== null && terrainAssetUrl !== undefined && layer !== 'terrain' && climateOpacity < 1
      ? `baseTexture:${terrainAssetUrl}`
      : null,
    dataSource !== null && terrainAssetUrl !== undefined ? () => dataSource.loadTexture(terrainAssetUrl) : null,
  );
  const baseTexture = climateOpacity < 1 && layer !== 'terrain' ? baseTextureAsync.data : null;

  // 推导数据：陆占比、板块速度、城市漂移只有 paleomap_v1 有（来自它的已发表板块模型）；
  // 纬向剖线按情景分放，哪个情景有本地气候就画哪个（2026-12-06 之前只给 PALEOMAP 画）；三情景清单跨情景。
  const isPaleomap = scenarioId === 'paleomap_v1';
  const landFractionAsync = useAsync(
    dataSource && isPaleomap ? 'derived:land_fraction' : null,
    dataSource ? loadLandFraction : null,
  );
  const zonalAsync = useAsync(dataSource ? 'derived:zonal_profile' : null, dataSource ? loadZonalProfileFile : null);
  const velocitiesAsync = useAsync(
    dataSource && isPaleomap ? 'derived:plate_velocities' : null,
    dataSource ? loadPlateVelocities : null,
  );
  const driftAsync = useAsync(dataSource && isPaleomap ? 'derived:drift_paths' : null, dataSource ? loadDriftPaths : null);
  const compareSetsAsync = useAsync(
    dataSource && compareMode !== 'off' ? 'derived:compare_sets' : null,
    dataSource ? loadCompareSets : null,
  );
  const landFraction = landFractionAsync.data ?? null;
  // 当前情景的纬向剖线。没有本地气候的情景在文件里没有，就是 null，不画。
  const zonalProfile = zonalAsync.data?.scenarios[scenarioId] ?? null;
  const currentArrows = velocitiesAsync.data?.frames.find((f) => f.timeMa === timeMa)?.arrows ?? null;
  const driftPaths = driftAsync.data?.cities ?? null;
  const compareSets = compareSetsAsync.data ?? null;

  // 当前时间的板块速度箭头（没有这一帧就不画）。
  const arrows = showArrows ? currentArrows : null;
  const drift = showDrift ? driftPaths : null;

  // 视图/情景/时间/图层/月份/版本变化时同步进地址栏（替换，不新增历史）。
  useEffect(() => {
    writeUrlState({ view, scenario: scenarioId, timeMa, layer, month: climateMonth, variant: terrainVariant });
  }, [view, scenarioId, timeMa, layer, climateMonth, terrainVariant]);

  // 导出图片：把当前画布加时间/图层/状态角标，存成 PNG。
  const handleExportImage = () => {
    const canvas = document.querySelector<HTMLCanvasElement>('.globe-area > .globe-container canvas');
    if (!canvas) return;
    const out = document.createElement('canvas');
    out.width = canvas.width;
    out.height = canvas.height;
    const ctx = out.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(canvas, 0, 0);
    const scale = Math.max(1, out.width / 1200);
    const caption =
      `${formatMa(timeMa)} · ${scenarioLabelZh(scenarioId)} · ${layerMeta?.label_zh ?? layerLabelZh(layer)}` +
      `${month !== null ? ` · ${month}月` : ''}${layerMeta ? ` · ${statusLabelZh(layerMeta.status)}` : ''}`;
    ctx.font = `${Math.round(16 * scale)}px system-ui, sans-serif`;
    const pad = 12 * scale;
    const lineH = 22 * scale;
    const lines = ['未来地球 · 深时演示', caption];
    const boxH = lineH * lines.length + pad * 2;
    const boxW = Math.max(...lines.map((l) => ctx.measureText(l).width)) + pad * 2;
    ctx.fillStyle = 'rgba(11, 14, 19, 0.72)';
    ctx.fillRect(0, out.height - boxH, boxW, boxH);
    ctx.fillStyle = '#e8ecf2';
    lines.forEach((l, i) => {
      ctx.fillText(l, pad, out.height - boxH + pad + lineH * (i + 0.8));
    });
    out.toBlob((blob) => {
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `earth-deep-time-${scenarioId}-${timeMa}Ma.png`;
      a.click();
      URL.revokeObjectURL(url);
    }, 'image/png');
  };

  // A/B 分割线的拖动。
  const globeAreaRef = useRef<HTMLElement | null>(null);
  const onDividerPointerDown = (event: React.PointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    const rect = globeAreaRef.current?.getBoundingClientRect();
    if (!rect) return;
    const move = (ev: PointerEvent) => {
      const pct = ((ev.clientX - rect.left) / rect.width) * 100;
      setCompareSplit(Math.min(85, Math.max(15, pct)));
    };
    const up = () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };

  // 导览模式：进入时清场（关对比/停止播放/收起卡片），按剧本逐幕应用界面状态。
  // 每幕停留 TOUR_DWELL_MS；最后一幕不自动前进，等用户退出。
  const startTour = () => {
    setView('map');
    setCompareMode('off');
    setMonthPlaying(false);
    setTsurfView('normal');
    setProvenanceOpen(false);
    setShowArrows(false);
    setShowDrift(false);
    setTourIndex(0);
    setTourPaused(false);
    setTourActive(true);
  };
  const exitTour = () => {
    setTourActive(false);
    setTourPaused(false);
  };

  useEffect(() => {
    if (!tourActive) return;
    const apply = TOUR_SCENES[tourIndex].apply;
    if (apply.scenario !== undefined) setScenarioId(apply.scenario);
    if (apply.timeMa !== undefined) setTimeMa(apply.timeMa);
    if (apply.layer !== undefined) setLayer(apply.layer);
    if (apply.month !== undefined) setClimateMonth(apply.month);
    setMonthPlaying(apply.monthPlaying ?? false);
    setTsurfView('normal');
    setShowDrift(apply.showDrift ?? false);
    setShowArrows(apply.showArrows ?? false);
    setCompareMode(apply.compareMode ?? 'off');
    setProvenanceOpen(apply.openProvenance ?? false);
    setProbe(null);
  }, [tourActive, tourIndex]);

  useEffect(() => {
    if (!tourActive || tourPaused) return;
    if (tourIndex >= TOUR_SCENES.length - 1) return;
    const id = setTimeout(() => setTourIndex((i) => Math.min(TOUR_SCENES.length - 1, i + 1)), TOUR_DWELL_MS);
    return () => clearTimeout(id);
  }, [tourActive, tourPaused, tourIndex]);

  // 导览暂停/继续：暂停时月份动画一起冻结；继续时按当前幕的设定恢复播放。
  const toggleTourPause = () => {
    if (tourPaused) {
      setMonthPlaying(TOUR_SCENES[tourIndex].apply.monthPlaying ?? false);
      setTourPaused(false);
    } else {
      setMonthPlaying(false);
      setTourPaused(true);
    }
  };

  // 导览时的键盘：空格暂停/继续，左右切幕，Esc 退出。画布聚焦时也不抢平移。
  useEffect(() => {
    if (!tourActive) return;
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target?.tagName === 'INPUT' || target?.tagName === 'SELECT' || target?.tagName === 'TEXTAREA') return;
      if (event.code === 'Space') {
        event.preventDefault();
        toggleTourPause();
      } else if (event.key === 'ArrowLeft') {
        event.preventDefault();
        setTourIndex((i) => Math.max(0, i - 1));
      } else if (event.key === 'ArrowRight') {
        event.preventDefault();
        setTourIndex((i) => Math.min(TOUR_SCENES.length - 1, i + 1));
      } else if (event.key === 'Escape') {
        event.preventDefault();
        exitTour();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [tourActive, toggleTourPause]);

  // 探针：点击位置的经纬度 + 贴图像素按色标反查的约值。
  const probeInfo = useMemo(() => {
    if (!probe) return null;
    const base = {
      lonLat: formatLonLat(probe.lon, probe.lat),
      layer: layerMeta?.label_zh ?? layerLabelZh(layer),
      statusZh: layerMeta ? statusLabelZh(layerMeta.status) : '',
      resolution: meta?.resolution ?? '',
      unit: layerMeta?.units ?? '',
    };
    const image = (texture as Texture | null)?.image;
    const px = image instanceof HTMLImageElement ? sampleTexturePixel(image, probe.lon, probe.lat) : null;
    if (!px) return { ...base, value: null as string | null, note: '贴图还没准备好，稍后再点一次。' };
    if (layer === 'snowice') {
      const alpha = px[3] / 255;
      if (alpha <= 0.02) return { ...base, value: null as string | null, note: '这里没有雪冰。' };
      return { ...base, value: null as string | null, note: `有雪冰覆盖，不透明度约 ${Math.round(alpha * 100)}%。` };
    }
    if (px[3] < 8) return { ...base, value: null as string | null, note: '这个格子没有数据。' };
    // 离散色标（生物群系示意）：按颜色精确匹配类目中文名。
    const namedLegend = (layerMeta?.legend ?? []).every((s) => typeof s.name_zh === 'string' && s.name_zh !== '');
    if (namedLegend) {
      const name = invertNamedLegend(layerMeta?.legend ?? [], [px[0], px[1], px[2]]);
      if (name) {
        return {
          ...base,
          value: name,
          note: '类目按图例颜色匹配得出。',
        } as { lonLat: string; layer: string; statusZh: string; resolution: string; unit: string; value: string | null; note: string | null };
      }
      return { ...base, value: null as string | null, note: '这个格子的颜色不在图例里，反查不了。' };
    }
    const inverted = invertLegend(layerMeta?.legend ?? [], [px[0], px[1], px[2]]);
    if (inverted.status === 'ok') {
      return {
        ...base,
        value: `约 ${formatNumber(inverted.value)}${base.unit ? ` ${base.unit}` : ''}`,
        note: '数值由色标反查得出，是近似值。',
      } as { lonLat: string; layer: string; statusZh: string; resolution: string; unit: string; value: string | null; note: string | null };
    }
    if (inverted.status === 'ambiguous') {
      return { ...base, value: null as string | null, note: '这个颜色对应多个数值，反查不了。' };
    }
    return { ...base, value: null as string | null, note: '这个格子的颜色不在色标范围里，反查不了。' };
  }, [probe, layerMeta, texture, layer, meta]);

  const errors = [
    sourceError ? { error: { key: 'source', message: sourceError }, onRetry: () => window.location.reload() } : null,
    timelineAsync.error ? { error: timelineAsync.error, onRetry: timelineAsync.retry } : null,
    snapshotAsync.error ? { error: snapshotAsync.error, onRetry: snapshotAsync.retry } : null,
    metaAsync.error ? { error: metaAsync.error, onRetry: metaAsync.retry } : null,
    textureAsync.error ? { error: textureAsync.error, onRetry: textureAsync.retry } : null,
  ].filter((e): e is NonNullable<typeof e> => e !== null);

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
            setTerrainVariant(null);
            setClimateMonth(null);
            setMonthPlaying(false);
            setTsurfView('normal');
            setCompareBaseline({ scenario: id, timeMa: 0 });
            setProbe(null);
          }}
        />
      </header>

      <ErrorBanner errors={errors} />

      <main className="stage">
        <section className="globe-area" aria-label={view === 'map' ? '地图' : '地球'} ref={globeAreaRef}>
          {view === 'map' ? (
            <MapView
              texture={texture}
              initialView={mapViewRef.current}
              resetToken={mapResetToken}
              onViewChange={handleMapViewChange}
              baseTexture={baseTexture}
              layerAlpha={climateOpacity}
              onProbe={handleProbe}
              arrows={arrows}
              drift={drift}
              driftTime={timeMa}
            />
          ) : (
            <Globe texture={texture} baseTexture={baseTexture} layerAlpha={climateOpacity} />
          )}
          <GlobeOverlay
            state={globeState}
            dataTimes={hasData ? [] : dataTimes(timeline)}
            availableLayers={availableLayers}
            onJumpTo={setTimeMa}
            onPickLayer={setLayer}
          />
          {globeState.kind === 'showing' && displayLayerMeta && <Legend layer={displayLayerMeta} month={month} />}

          {/* A/B 对比：基线画在右半边，分割线可以拖。 */}
          {view === 'map' && dataSource !== null && compareMode === 'pair' && (
            <>
              <div className="compare-pane" style={{ left: `${compareSplit}%` }}>
                <ComparePane
                  dataSource={dataSource}
                  scenarioId={compareBaseline.scenario}
                  timeMa={compareBaseline.timeMa}
                  layer={layer}
                  month={month}
                  caption={`基线 · ${scenarioLabelZh(compareBaseline.scenario)}`}
                />
                {compareSets && (
                  <label className="compare-select">
                    基线
                    <select
                      value={`${compareBaseline.scenario}@${compareBaseline.timeMa}`}
                      onChange={(e) => {
                        const [s, t] = e.currentTarget.value.split('@');
                        setCompareBaseline({ scenario: s as ScenarioId, timeMa: Number(t) });
                      }}
                    >
                      <option value={`${scenarioId}@0`}>{scenarioLabelZh(scenarioId)} 0 Ma（现今）</option>
                      {compareSets.sets.map((s) => (
                        <option key={`${s.scenarioId}@${s.timeMa}`} value={`${s.scenarioId}@${s.timeMa}`}>
                          {scenarioLabelZh(s.scenarioId)} {formatMa(s.timeMa)}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </div>
              <div
                className="compare-divider"
                role="separator"
                aria-orientation="vertical"
                aria-label="对比分割线"
                style={{ left: `calc(${compareSplit}% - 2px)` }}
                onPointerDown={onDividerPointerDown}
              />
              <p className="compare-caption compare-caption--floating">当前 · {scenarioLabelZh(scenarioId)}</p>
            </>
          )}

          {/* 三情景并排（来自 compare_sets.json）。 */}
          {view === 'map' && dataSource !== null && compareMode === 'triple' && compareSets && (
            <div className="compare-triple">
              {compareSets.sets.map((s) => (
                <div key={s.scenarioId} className="compare-triple__pane">
                  <ComparePane
                    dataSource={dataSource}
                    scenarioId={s.scenarioId}
                    timeMa={s.timeMa}
                    layer={layer}
                    month={month}
                    caption={scenarioLabelZh(s.scenarioId)}
                  />
                </div>
              ))}
            </div>
          )}

          {/* 点选探针的读数卡。 */}
          {view === 'map' && probe && probeInfo && (
            <div className="probe-card" role="status">
              <div className="probe-card__head">
                <strong>{probeInfo.layer}</strong>
                <button type="button" className="probe-card__close" onClick={() => setProbe(null)} aria-label="关闭探针">
                  关闭
                </button>
              </div>
              <p className="probe-card__lonlat">{probeInfo.lonLat}</p>
              {probeInfo.statusZh && <p>{probeInfo.statusZh}{probeInfo.resolution ? ` · ${probeInfo.resolution}` : ''}</p>}
              {probeInfo.value && <p className="probe-card__value">{probeInfo.value}</p>}
              {probeInfo.note && <p className="probe-card__note">{probeInfo.note}</p>}
            </div>
          )}

          {/* 溯源卡：点泳道实心点打开，显示 meta 里的来源/假设/警告。 */}
          {provenanceOpen && displayLayerMeta && (
            <ProvenanceCard
              layerLabel={displayLayerMeta.label_zh}
              status={displayLayerMeta.status}
              timeMa={timeMa}
              provenance={meta?.provenance ?? null}
              assumptions={[...(snapshot?.assumptions ?? []), ...(meta?.assumptions ?? [])]}
              warnings={[...(snapshot?.warnings ?? []), ...(meta?.warnings ?? [])]}
              onClose={() => setProvenanceOpen(false)}
            />
          )}

          <StageTopbar state={globeState} scenarioName={scenarioLabelZh(scenarioId)}>
            <ViewSwitch view={view} onChange={changeView} />
            {view === 'map' && mapZoomed && (
              <button type="button" className="map-btn" onClick={() => setMapResetToken((t) => t + 1)}>
                回到全图
              </button>
            )}
            {view === 'map' && (
              <>
                <button
                  type="button"
                  className="map-btn"
                  aria-pressed={compareMode === 'pair'}
                  onClick={() => setCompareMode((m) => (m === 'pair' ? 'off' : 'pair'))}
                >
                  对比
                </button>
                <button
                  type="button"
                  className="map-btn"
                  aria-pressed={compareMode === 'triple'}
                  onClick={() => setCompareMode((m) => (m === 'triple' ? 'off' : 'triple'))}
                >
                  三情景
                </button>
              </>
            )}
            {isPaleomap && velocitiesAsync.data && (
              <button
                type="button"
                className="map-btn"
                aria-pressed={showArrows}
                title="板块速度箭头（单位 cm/yr）"
                onClick={() => setShowArrows((s) => !s)}
              >
                板块速度
              </button>
            )}
            {isPaleomap && driftPaths && (
              <button
                type="button"
                className="map-btn"
                aria-pressed={showDrift}
                title="城市漂移轨迹（按现代板块刚性旋转推算）"
                onClick={() => setShowDrift((s) => !s)}
              >
                城市漂移
              </button>
            )}
            <button type="button" className="map-btn" aria-pressed={tourActive} onClick={startTour}>
              导览
            </button>
            <button type="button" className="map-btn" onClick={handleExportImage}>
              导出图片
            </button>
          </StageTopbar>

          {tourActive &&
            (() => {
              const scene = TOUR_SCENES[tourIndex];
              return (
                <TourOverlay
                  index={tourIndex}
                  total={TOUR_SCENES.length}
                  title={scene.title}
                  lines={scene.lines}
                  paused={tourPaused}
                  onPrev={() => setTourIndex((i) => Math.max(0, i - 1))}
                  onPauseToggle={() => setTourPaused((p) => !p)}
                  onNext={() => setTourIndex((i) => Math.min(TOUR_SCENES.length - 1, i + 1))}
                  onExit={exitTour}
                />
              );
            })()}
        </section>

        <InfoPanel
          scenarioId={scenarioId}
          scenarioVersion={timeline?.scenario_version ?? snapshot?.scenario_version ?? null}
          timeMa={timeMa}
          pointStatus={point?.status ?? null}
          layer={layer}
          snapshot={snapshot}
          meta={displayMeta}
          hasData={hasData}
          timelineFailed={timelineAsync.status === 'error'}
          climateMonth={month}
        />
      </main>

      <footer className="controls">
        <div className="controls-main">
          <Timeline
            timeline={timeline}
            timeMa={timeMa}
            layer={layer}
            maxTime={maxTime}
            hasData={hasData}
            onChange={setTimeMa}
            onPickLayer={setLayer}
            onOpenProvenance={() => setProvenanceOpen(true)}
            variantLayerStatus={variantStatusMap}
          />
          {((isPaleomap && landFraction) || (zonalProfile && zonalProfile.profile.length > 0)) && (
            <div className="charts-row">
              {isPaleomap && landFraction && <LandFractionChart data={landFraction} maxTime={maxTime} currentTime={timeMa} />}
              {zonalProfile && zonalProfile.profile.length > 0 && (
                <ZonalProfileChart data={zonalProfile} currentTime={timeMa} />
              )}
            </div>
          )}
        </div>
        <div className="controls-side">
          <VariantPicker
            available={availableVariants}
            selected={variant}
            note={VARIANT_NOTES_ZH[variant]}
            onChange={setTerrainVariant}
          />
          <LayerPicker selected={layer} available={availableLayers} onChange={setLayer} />
          {layer === 'tsurf' && (layerMeta?.range_asset || layerMeta?.delta_asset) && (
            <div className="tsurf-view" role="group" aria-label="距平视图">
              <p className="tsurf-view__label layers__label">距平视图</p>
              <div className="tsurf-view__buttons">
                {(
                  [
                    ['normal', '年平均'],
                    ['range', '年较差'],
                    ['delta', '较现代'],
                  ] as const
                ).map(([value, label]) => (
                  <button
                    key={value}
                    type="button"
                    className={`tsurf-view-btn ${(effectiveTsurfView as string) === value ? 'tsurf-view-btn--selected' : ''}`}
                    aria-pressed={effectiveTsurfView === value}
                    onClick={() => setTsurfView(value)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          )}
          <LayerOpacity
            visible={layer !== 'terrain' && terrainAssetUrl !== undefined}
            value={climateOpacity}
            onChange={setClimateOpacity}
          />
          <MonthPicker
            months={layerMonths}
            selected={month}
            playing={monthPlaying}
            speed={monthSpeed}
            onSelect={setClimateMonth}
            onPlayToggle={toggleMonthPlay}
            onSpeedChange={setMonthSpeed}
          />
        </div>
      </footer>
    </div>
  );
}

/** 图层不透明度滑杆。只在看了气候层且有地形可垫时出现。 */
function LayerOpacity({
  visible,
  value,
  onChange,
}: {
  visible: boolean;
  value: number;
  onChange: (v: number) => void;
}) {
  if (!visible) return null;
  return (
    <div className="layer-opacity" role="group" aria-label="图层不透明度">
      <p className="layer-opacity__label layers__label">图层不透明度</p>
      <div className="layer-opacity__row">
        <input
          type="range"
          className="layer-opacity__slider"
          min={20}
          max={100}
          step={5}
          value={Math.round(value * 100)}
          onChange={(e) => onChange(Number(e.currentTarget.value) / 100)}
          aria-label="图层不透明度"
        />
        <output className="layer-opacity__value">{Math.round(value * 100)}%</output>
      </div>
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
