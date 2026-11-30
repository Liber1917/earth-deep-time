/**
 * 2D 平面地图（Equal Earth 投影）。做法是逐像素逆投影回经纬度再取色，见 mapShaders.ts。
 *
 * three.js 的对象放在 ref 里，不进 React 状态，只在挂载时建一次场景。
 * 和球体不同，这里只在需要时重绘：平移、缩放、改尺寸、换贴图才画一帧，
 * 不开 requestAnimationFrame 循环。
 */

import { useEffect, useRef } from 'react';
import * as THREE from 'three';
import type { Texture } from 'three';
import { EQUAL_EARTH_X_MAX, EQUAL_EARTH_Y_MAX } from '../../logic/equalEarth';
import {
  MAP_VIEW_FIT,
  clampMapView,
  panBy,
  pixelsPerUnit,
  zoomAt,
  type MapView as MapViewSpec,
} from '../../logic/mapView';
import { fragmentShader, vertexShader } from './mapShaders';

interface Map2DProps {
  /** 要贴的贴图。null 表示没有数据，画面显示中性灰的投影轮廓。 */
  texture: Texture | null;
  /** 挂载时读一次的初始视图。切走再切回来时用它恢复上次的缩放和平移。 */
  initialView: MapViewSpec;
  /** 数字每变一次，视图就回到全图。 */
  resetToken: number;
  onViewChange: (view: MapViewSpec) => void;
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

export function MapView({ texture, initialView, resetToken, onViewChange }: Map2DProps) {
  const containerRef = useRef<HTMLDivElement>(null);

  // onViewChange 用 ref 存最新值，建场景的 effect 不用跟着重建。
  const onViewChangeRef = useRef(onViewChange);
  useEffect(() => {
    onViewChangeRef.current = onViewChange;
  });

  const threeRef = useRef<{
    canvas: HTMLCanvasElement;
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

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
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

    const geometry = new THREE.PlaneGeometry(2 * EQUAL_EARTH_X_MAX, 2 * EQUAL_EARTH_Y_MAX);
    const material = new THREE.ShaderMaterial({
      vertexShader,
      fragmentShader,
      uniforms: {
        uMap: { value: null },
        uHasMap: { value: 0 },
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

    let rafId: number | null = null;
    const requestRender = () => {
      if (rafId !== null) return;
      rafId = requestAnimationFrame(() => {
        rafId = null;
        renderer.render(scene, camera);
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
      if (canvas.hasPointerCapture(event.pointerId)) canvas.releasePointerCapture(event.pointerId);
      pointers.delete(event.pointerId);
      if (pointers.size === 1) {
        // 从捏合回到拖动：以剩下的那根手指重新为基准。
        const p = [...pointers.values()][0];
        dragBase = { x: p.x, y: p.y, view };
        pinchPrev = null;
      } else {
        dragBase = null;
        pinchPrev = null;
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
