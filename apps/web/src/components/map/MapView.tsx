/**
 * 2D 平面地图（Natural Earth 投影）。做法是逐像素逆投影回经纬度再取色，见 mapShaders.ts。
 *
 * three.js 的对象放在 ref 里，不进 React 状态，只在挂载时建一次场景。
 * 和球体不同，这里只在需要时重绘：平移、缩放、改尺寸、换贴图才画一帧，
 * 不开 requestAnimationFrame 循环。
 *
 * 附加能力：
 * - 垫底地形 + 图层不透明度（气候层半透明时透出地形）；
 * - 单击（没有拖动）回调经纬度，给点选探针用；
 * - 一张叠加画布画板块速度箭头和城市漂移轨迹（不接鼠标事件）。
 */

import { useEffect, useRef } from 'react';
import * as THREE from 'three';
import type { Texture } from 'three';
import { NATURAL_EARTH_X_MAX, NATURAL_EARTH_Y_MAX, naturalEarthForward, naturalEarthInverse } from '../../logic/naturalEarth';
import {
  MAP_VIEW_FIT,
  clampMapView,
  panBy,
  pixelsPerUnit,
  projToPixel,
  zoomAt,
  type MapView as MapViewSpec,
} from '../../logic/mapView';
import { fragmentShader, vertexShader } from './mapShaders';

/** 板块速度箭头的数据（只挑画箭头要用的字段）。 */
export interface MapArrow {
  lon: number;
  lat: number;
  ve: number;
  vn: number;
  speed: number;
}

/** 城市漂移轨迹的数据。 */
export interface MapDriftPath {
  name: string;
  path: { t: number; lon: number; lat: number }[];
}

interface Map2DProps {
  /** 要贴的贴图。null 表示没有数据，画面显示中性灰的投影轮廓。 */
  texture: Texture | null;
  /** 挂载时读一次的初始视图。切走再切回来时用它恢复上次的缩放和平移。 */
  initialView: MapViewSpec;
  /** 数字每变一次，视图就回到全图。 */
  resetToken: number;
  onViewChange: (view: MapViewSpec) => void;
  /** 垫在图层下面的地形贴图（气候层半透明时透出地形）。null 不垫。 */
  baseTexture?: Texture | null;
  /** 图层的不透明度 0~1，默认 1。 */
  layerAlpha?: number;
  /** 在地图上单击（没有拖动）时回调经纬度。 */
  onProbe?: (lon: number, lat: number) => void;
  /** 板块速度箭头（paleomap_v1）。null 不画。 */
  arrows?: MapArrow[] | null;
  /** 城市漂移轨迹（paleomap_v1）。null 不画。 */
  drift?: MapDriftPath[] | null;
  /** 漂移轨迹标注当前时间的位置。 */
  driftTime?: number;
}

/** 没有数据时的中性灰。和球体一致。 */
const NO_DATA_COLOR = 0x767b84;
/** 透明格子下面的深色底。和球体一致。 */
const BASE_COLOR = 0x1d222a;
/** 投影轮廓的描边色。偏灰蓝的暗色。 */
const OUTLINE_COLOR = 0x5c6b85;
/** 方向键一次平移多少像素。 */
const KEY_PAN_PX = 80;
/** 键盘加号减号一次缩放多少倍。 */
const KEY_ZOOM_FACTOR = 1.5;
/** 双击一次放大多少倍。 */
const DOUBLE_CLICK_ZOOM = 2;
/** 滚轮灵敏度。按住 Ctrl 是触控板的捏合手势，delta 小，系数要大一些。 */
const WHEEL_K = 0.0015;
const WHEEL_K_PINCH = 0.01;
/** deltaMode 是"行"时，一行算 16 像素。 */
const WHEEL_LINE_PX = 16;
/** 单击判定：按下到抬起挪动不超过这个像素数就算单击（拖动不算）。 */
const CLICK_MAX_PX = 6;
/** 箭头长度：每 cm/yr 多少 CSS 像素，以及上下限。 */
const ARROW_PX_PER_SPEED = 4;
const ARROW_MIN_PX = 10;
const ARROW_MAX_PX = 90;

export function MapView({
  texture,
  initialView,
  resetToken,
  onViewChange,
  baseTexture = null,
  layerAlpha = 1,
  onProbe,
  arrows = null,
  drift = null,
  driftTime = 0,
}: Map2DProps) {
  const containerRef = useRef<HTMLDivElement>(null);

  // 回调类 props 用 ref 存最新值，建场景的 effect 不用跟着重建。
  const onViewChangeRef = useRef(onViewChange);
  useEffect(() => {
    onViewChangeRef.current = onViewChange;
  });
  const onProbeRef = useRef(onProbe);
  useEffect(() => {
    onProbeRef.current = onProbe;
  });
  // 箭头/轨迹数据也走 ref：叠加画布的重绘在 rAF 里读最新值。
  const arrowsRef = useRef(arrows);
  arrowsRef.current = arrows;
  const driftRef = useRef(drift);
  driftRef.current = drift;
  const driftTimeRef = useRef(driftTime);
  driftTimeRef.current = driftTime;

  const threeRef = useRef<{
    canvas: HTMLCanvasElement;
    overlay: HTMLCanvasElement;
    renderer: THREE.WebGLRenderer;
    geometry: THREE.PlaneGeometry;
    material: THREE.ShaderMaterial;
    resizeObserver: ResizeObserver;
    /** 现在的视图。改完要 commit。 */
    setView: (view: MapViewSpec) => void;
    requestRender: () => void;
  } | null>(null);

  // 建场景。只在挂载时跑一次。开发模式的 StrictMode 会连着跑两遍，清理必须干净。
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const scene = new THREE.Scene();
    // 正交相机。视野就是画面上那块投影坐标，中心是 view 的中心点，大小由缩放决定。
    const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 10);
    camera.position.set(0, 0, 1);

    // preserveDrawingBuffer 让"导出图片"随时能读画布内容。
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.setClearColor(0x000000, 0);
    const canvas = renderer.domElement;
    canvas.tabIndex = 0;
    canvas.className = 'globe-canvas map-canvas';
    canvas.setAttribute('role', 'img');
    canvas.setAttribute(
      'aria-label',
      '平面地图。拖动平移，滚轮或双指缩放，方向键平移，加号减号缩放，Home 键回到全图。',
    );
    container.appendChild(canvas);

    // 叠加画布：画板块速度箭头和城市漂移轨迹，浮在贴图上面，不接鼠标事件。
    const overlay = document.createElement('canvas');
    overlay.className = 'map-overlay';
    container.appendChild(overlay);
    const overlayCtx = overlay.getContext('2d');

    const geometry = new THREE.PlaneGeometry(2 * NATURAL_EARTH_X_MAX, 2 * NATURAL_EARTH_Y_MAX);
    const material = new THREE.ShaderMaterial({
      vertexShader,
      fragmentShader,
      uniforms: {
        uMap: { value: null },
        uBaseMap: { value: null },
        uHasMap: { value: 0 },
        uHasBase: { value: 0 },
        uLayerAlpha: { value: layerAlpha },
        uFlipY: { value: 1 },
        uUnitsPerPixel: { value: new THREE.Vector2(1, 1) },
        uNoDataColor: { value: new THREE.Color(NO_DATA_COLOR) },
        uBaseColor: { value: new THREE.Color(BASE_COLOR) },
        uOutlineColor: { value: new THREE.Color(OUTLINE_COLOR) },
      },
      transparent: true,
      depthTest: false,
      depthWrite: false,
    });
    scene.add(new THREE.Mesh(geometry, material));

    // ---- 视图与重绘 ----

    let size = { w: container.clientWidth, h: container.clientHeight };
    let view = initialView;

    /** 把经纬度换算成画布上的 CSS 像素位置。 */
    const lonLatToPx = (lon: number, lat: number) => {
      const proj = naturalEarthForward(lon, lat);
      return projToPixel(proj.x, proj.y, view, size.w, size.h);
    };

    /** 画叠加层：板块速度箭头 + 城市漂移轨迹。空数据就清空。 */
    const drawOverlay = () => {
      if (!overlayCtx) return;
      const dpr = Math.min(window.devicePixelRatio, 2);
      overlay.width = Math.max(1, Math.round(size.w * dpr));
      overlay.height = Math.max(1, Math.round(size.h * dpr));
      overlayCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
      overlayCtx.clearRect(0, 0, size.w, size.h);

      const currentArrows = arrowsRef.current;
      if (currentArrows && currentArrows.length > 0) {
        overlayCtx.strokeStyle = '#ffd166';
        overlayCtx.fillStyle = '#ffd166';
        overlayCtx.lineWidth = 2;
        for (const arrow of currentArrows) {
          const { px, py } = lonLatToPx(arrow.lon, arrow.lat);
          if (px < -40 || py < -40 || px > size.w + 40 || py > size.h + 40) continue;
          const len = Math.min(ARROW_MAX_PX, Math.max(ARROW_MIN_PX, arrow.speed * ARROW_PX_PER_SPEED));
          const norm = Math.max(1e-6, Math.hypot(arrow.ve, arrow.vn));
          const dx = (arrow.ve / norm) * len;
          const dy = (-arrow.vn / norm) * len;
          overlayCtx.beginPath();
          overlayCtx.moveTo(px, py);
          overlayCtx.lineTo(px + dx, py + dy);
          overlayCtx.stroke();
          // 箭头头部：两根短线。
          const angle = Math.atan2(dy, dx);
          overlayCtx.beginPath();
          overlayCtx.moveTo(px + dx, py + dy);
          overlayCtx.lineTo(px + dx - 7 * Math.cos(angle - 0.5), py + dy - 7 * Math.sin(angle - 0.5));
          overlayCtx.moveTo(px + dx, py + dy);
          overlayCtx.lineTo(px + dx - 7 * Math.cos(angle + 0.5), py + dy - 7 * Math.sin(angle + 0.5));
          overlayCtx.stroke();
        }
      }

      const currentDrift = driftRef.current;
      if (currentDrift && currentDrift.length > 0) {
        for (const city of currentDrift) {
          const walked = city.path.filter((p) => p.t <= driftTimeRef.current);
          const at = walked[walked.length - 1] ?? city.path[0];
          if (walked.length >= 2) {
            overlayCtx.strokeStyle = 'rgba(232, 236, 242, 0.4)';
            overlayCtx.lineWidth = 1;
            overlayCtx.beginPath();
            walked.forEach((p, i) => {
              const { px, py } = lonLatToPx(p.lon, p.lat);
              if (i === 0) overlayCtx.moveTo(px, py);
              else overlayCtx.lineTo(px, py);
            });
            overlayCtx.stroke();
          }
          const { px, py } = lonLatToPx(at.lon, at.lat);
          overlayCtx.fillStyle = '#e8ecf2';
          overlayCtx.strokeStyle = 'rgba(11, 14, 19, 0.8)';
          overlayCtx.lineWidth = 2;
          overlayCtx.beginPath();
          overlayCtx.arc(px, py, 3.5, 0, Math.PI * 2);
          overlayCtx.fill();
          overlayCtx.stroke();
          overlayCtx.font = '12px system-ui, sans-serif';
          overlayCtx.lineWidth = 3;
          overlayCtx.strokeText(city.name, px + 6, py - 4);
          overlayCtx.fillText(city.name, px + 6, py - 4);
        }
      }
    };

    let rafId: number | null = null;
    const requestRender = () => {
      if (rafId !== null) return;
      rafId = requestAnimationFrame(() => {
        rafId = null;
        renderer.render(scene, camera);
        drawOverlay();
      });
    };

    /** 把视图写进相机的视野和像素比例。视图本身要先夹进合理范围。 */
    const applyView = () => {
      const s = pixelsPerUnit(view, size.w, size.h);
      camera.left = view.centerX - size.w / (2 * s);
      camera.right = view.centerX + size.w / (2 * s);
      camera.top = view.centerY + size.h / (2 * s);
      camera.bottom = view.centerY - size.h / (2 * s);
      camera.updateProjectionMatrix();
      material.uniforms.uUnitsPerPixel.value.set(1 / s, 1 / s);
      requestRender();
    };

    /** 收下一个新视图：夹进合理范围，画一帧，通知外面。 */
    const commitView = (next: MapViewSpec) => {
      view = clampMapView(next, size.w, size.h);
      applyView();
      onViewChangeRef.current(view);
    };

    // ---- 鼠标和触摸 ----

    const pointers = new Map<number, { x: number; y: number }>();
    // 单指拖动时，按下那一刻的位置和视图。拖动以它为基准。
    let dragBase: { x: number; y: number; view: MapViewSpec } | null = null;
    // 两指捏合时，上一次的中点和指间距。
    let pinchPrev: { midX: number; midY: number; dist: number } | null = null;

    const localPos = (event: { clientX: number; clientY: number }) => {
      const rect = canvas.getBoundingClientRect();
      return { x: event.clientX - rect.left, y: event.clientY - rect.top };
    };

    const pinchState = () => {
      const [a, b] = [...pointers.values()];
      return {
        midX: (a.x + b.x) / 2,
        midY: (a.y + b.y) / 2,
        dist: Math.max(1, Math.hypot(b.x - a.x, b.y - a.y)),
      };
    };

    const onPointerDown = (event: PointerEvent) => {
      canvas.setPointerCapture(event.pointerId);
      pointers.set(event.pointerId, localPos(event));
      if (pointers.size === 1) {
        const p = pointers.get(event.pointerId)!;
        dragBase = { x: p.x, y: p.y, view };
      } else if (pointers.size === 2) {
        dragBase = null;
        pinchPrev = pinchState();
      }
    };

    const onPointerMove = (event: PointerEvent) => {
      if (!pointers.has(event.pointerId)) return;
      pointers.set(event.pointerId, localPos(event));
      if (pointers.size === 1 && dragBase) {
        const p = pointers.get(event.pointerId)!;
        commitView(panBy(dragBase.view, size.w, size.h, p.x - dragBase.x, p.y - dragBase.y));
      } else if (pointers.size === 2 && pinchPrev) {
        const cur = pinchState();
        // 先让地图跟着两指中点走，再以中点为中心按指间距缩放。
        commitView(panBy(view, size.w, size.h, cur.midX - pinchPrev.midX, cur.midY - pinchPrev.midY));
        commitView(zoomAt(view, size.w, size.h, cur.midX, cur.midY, cur.dist / pinchPrev.dist));
        pinchPrev = cur;
      }
    };

    const onPointerUp = (event: PointerEvent) => {
      if (!pointers.has(event.pointerId)) return;
      const p = localPos(event);
      const base = dragBase;
      if (canvas.hasPointerCapture(event.pointerId)) canvas.releasePointerCapture(event.pointerId);
      pointers.delete(event.pointerId);
      if (pointers.size === 1) {
        // 从捏合回到拖动：以剩下的那根手指重新为基准。
        const rest = [...pointers.values()][0];
        dragBase = { x: rest.x, y: rest.y, view };
        pinchPrev = null;
      } else {
        dragBase = null;
        pinchPrev = null;
        // 单击（没有拖动、没有捏合）回调经纬度，给探针用。
        if (base && p && Math.hypot(p.x - base.x, p.y - base.y) <= CLICK_MAX_PX && onProbeRef.current) {
          const proj = (() => {
            const s = pixelsPerUnit(view, size.w, size.h);
            return {
              x: view.centerX + (p.x - size.w / 2) / s,
              y: view.centerY - (p.y - size.h / 2) / s,
            };
          })();
          const lonlat = naturalEarthInverse(proj.x, proj.y);
          if (lonlat) onProbeRef.current(lonlat.lon, lonlat.lat);
        }
      }
    };

    // ---- 滚轮 ----

    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      // deltaMode：0 是像素，1 是行，2 是页。先换算成像素。
      const unit =
        event.deltaMode === 1 ? WHEEL_LINE_PX : event.deltaMode === 2 ? Math.max(WHEEL_LINE_PX, window.innerHeight) : 1;
      const delta = event.deltaY * unit;
      const k = event.ctrlKey ? WHEEL_K_PINCH : WHEEL_K;
      const p = localPos(event);
      commitView(zoomAt(view, size.w, size.h, p.x, p.y, Math.exp(-delta * k)));
    };

    // ---- 键盘和双击 ----

    const onKeyDown = (event: KeyboardEvent) => {
      let handled = true;
      switch (event.key) {
        case 'ArrowLeft':
          commitView(panBy(view, size.w, size.h, KEY_PAN_PX, 0));
          break;
        case 'ArrowRight':
          commitView(panBy(view, size.w, size.h, -KEY_PAN_PX, 0));
          break;
        case 'ArrowUp':
          commitView(panBy(view, size.w, size.h, 0, -KEY_PAN_PX));
          break;
        case 'ArrowDown':
          commitView(panBy(view, size.w, size.h, 0, KEY_PAN_PX));
          break;
        case '+':
        case '=':
          commitView(zoomAt(view, size.w, size.h, size.w / 2, size.h / 2, KEY_ZOOM_FACTOR));
          break;
        case '-':
        case '_':
          commitView(zoomAt(view, size.w, size.h, size.w / 2, size.h / 2, 1 / KEY_ZOOM_FACTOR));
          break;
        case 'Home':
        case '0':
          commitView(MAP_VIEW_FIT);
          break;
        default:
          handled = false;
      }
      if (handled) event.preventDefault();
    };

    const onDoubleClick = (event: MouseEvent) => {
      const p = localPos(event);
      commitView(zoomAt(view, size.w, size.h, p.x, p.y, DOUBLE_CLICK_ZOOM));
    };

    // ---- 尺寸 ----

    const resizeObserver = new ResizeObserver(() => {
      const w = container.clientWidth;
      const h = container.clientHeight;
      if (w === 0 || h === 0) return;
      size = { w, h };
      renderer.setSize(w, h, false);
      // 尺寸变了 fitScale 也变了，要把现在的视图重新夹一遍。
      commitView(view);
    });
    resizeObserver.observe(container);

    canvas.addEventListener('pointerdown', onPointerDown);
    canvas.addEventListener('pointermove', onPointerMove);
    canvas.addEventListener('pointerup', onPointerUp);
    canvas.addEventListener('pointercancel', onPointerUp);
    canvas.addEventListener('wheel', onWheel, { passive: false });
    canvas.addEventListener('keydown', onKeyDown);
    canvas.addEventListener('dblclick', onDoubleClick);

    // 首次渲染。尺寸还没量出来就让 ResizeObserver 接手。
    if (size.w > 0 && size.h > 0) {
      renderer.setSize(size.w, size.h, false);
    }
    commitView(initialView);

    threeRef.current = {
      canvas,
      overlay,
      renderer,
      geometry,
      material,
      resizeObserver,
      setView: commitView,
      requestRender,
    };

    return () => {
      canvas.removeEventListener('pointerdown', onPointerDown);
      canvas.removeEventListener('pointermove', onPointerMove);
      canvas.removeEventListener('pointerup', onPointerUp);
      canvas.removeEventListener('pointercancel', onPointerUp);
      canvas.removeEventListener('wheel', onWheel);
      canvas.removeEventListener('keydown', onKeyDown);
      canvas.removeEventListener('dblclick', onDoubleClick);
      resizeObserver.disconnect();
      if (rafId !== null) cancelAnimationFrame(rafId);
      geometry.dispose();
      material.dispose();
      renderer.dispose();
      canvas.remove();
      overlay.remove();
      threeRef.current = null;
    };
    // initialView 只在挂载时读一次，后面切视图回来靠 props 重新挂载。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 贴图变了：换贴图，或者换成灰色的投影轮廓。
  useEffect(() => {
    const three = threeRef.current;
    if (!three) return;
    const { material, renderer } = three;
    if (texture) {
      texture.anisotropy = renderer.capabilities.getMaxAnisotropy();
      material.uniforms.uMap.value = texture;
      material.uniforms.uHasMap.value = 1;
      // 贴图的第 0 行在最北。flipY 为 false 时着色器自己翻转 uv。
      material.uniforms.uFlipY.value = texture.flipY ? 1 : 0;
    } else {
      material.uniforms.uMap.value = null;
      material.uniforms.uHasMap.value = 0;
    }
    three.requestRender();
  }, [texture]);

  // 垫底地形变了。
  useEffect(() => {
    const three = threeRef.current;
    if (!three) return;
    const { material, renderer } = three;
    if (baseTexture) {
      baseTexture.anisotropy = renderer.capabilities.getMaxAnisotropy();
      material.uniforms.uBaseMap.value = baseTexture;
      material.uniforms.uHasBase.value = 1;
    } else {
      material.uniforms.uBaseMap.value = null;
      material.uniforms.uHasBase.value = 0;
    }
    three.requestRender();
  }, [baseTexture]);

  // 不透明度变了：只更新 uniform，重画一帧。
  useEffect(() => {
    const three = threeRef.current;
    if (!three) return;
    three.material.uniforms.uLayerAlpha.value = layerAlpha;
    three.requestRender();
  }, [layerAlpha]);

  // 箭头/轨迹数据变了：重画叠加层。
  useEffect(() => {
    threeRef.current?.requestRender();
  }, [arrows, drift, driftTime]);

  // resetToken 变了就回到全图。挂载时那个值已经体现在 initialView 里，跳过。
  const seenResetRef = useRef(resetToken);
  useEffect(() => {
    if (resetToken === seenResetRef.current) return;
    seenResetRef.current = resetToken;
    threeRef.current?.setView(MAP_VIEW_FIT);
  }, [resetToken]);

  return <div ref={containerRef} className="globe-container" />;
}

export default MapView;
