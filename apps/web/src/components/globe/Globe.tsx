/**
 * 3D 地球。直接用 three.js 原生 API：SphereGeometry + OrbitControls。
 *
 * 贴图方向：贴图是等距圆柱投影，第 0 行在最北。SphereGeometry 默认就是
 * 经度 0 度在 +X、东经 90 度在 -Z、北极在 +Y，所以不旋转球体，直接贴。
 * 颜色：贴图设为 sRGB，渲染输出也是 sRGB，球上的颜色和图例一致。
 * 不加光照，灯光会改变颜色，图例就对不上了。
 */

import { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import type { Texture } from 'three';

interface GlobeProps {
  /** 要贴的贴图。null 表示没有数据，球体显示中性灰。 */
  texture: Texture | null;
}

const RADIUS = 1;
/** 没有数据时的中性灰。 */
const NO_DATA_COLOR = 0x767b84;
/** 贴图下面那层深色球，雪冰覆盖的透明处露出它。 */
const BASE_COLOR = 0x1d222a;

export function Globe({ texture }: GlobeProps) {
  const containerRef = useRef<HTMLDivElement>(null);

  // three.js 的对象放在 ref 里，不进 React 状态。
  const threeRef = useRef<{
    renderer: THREE.WebGLRenderer;
    scene: THREE.Scene;
    camera: THREE.PerspectiveCamera;
    controls: OrbitControls;
    overlayMaterial: THREE.MeshBasicMaterial;
    baseMaterial: THREE.MeshStandardMaterial;
    grayMaterial: THREE.MeshStandardMaterial;
    baseMesh: THREE.Mesh;
    overlayMesh: THREE.Mesh;
    resizeObserver: ResizeObserver;
  } | null>(null);

  // 建场景。只在挂载时跑一次。
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, 1, 0.05, 50);
    camera.position.set(0, 0.6, 3.2);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.setClearColor(0x000000, 0);
    renderer.domElement.tabIndex = 0;
    renderer.domElement.setAttribute('role', 'img');
    renderer.domElement.setAttribute('aria-label', '3D 地球。拖动或按方向键旋转，滚轮或双指缩放。');
    renderer.domElement.className = 'globe-canvas';
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.enablePan = false;
    controls.minDistance = 1.35;
    controls.maxDistance = 6;
    controls.rotateSpeed = 0.6;
    controls.zoomSpeed = 0.8;

    const geometry = new THREE.SphereGeometry(RADIUS, 128, 64);
    const overlayGeometry = new THREE.SphereGeometry(RADIUS * 1.002, 128, 64);

    const baseMaterial = new THREE.MeshStandardMaterial({ color: BASE_COLOR, roughness: 1 });
    const grayMaterial = new THREE.MeshStandardMaterial({ color: NO_DATA_COLOR, roughness: 0.95 });
    const overlayMaterial = new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false });

    const baseMesh = new THREE.Mesh(geometry, baseMaterial);
    const overlayMesh = new THREE.Mesh(overlayGeometry, overlayMaterial);
    overlayMesh.visible = false;
    scene.add(baseMesh);
    scene.add(overlayMesh);

    // 灯光只照亮灰色球。灯跟着相机走，亮的一侧永远朝向看的人。
    scene.add(new THREE.AmbientLight(0xffffff, 0.9));
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.6);
    keyLight.position.set(2, 1.5, 3);
    camera.add(keyLight);
    scene.add(camera);

    // 键盘旋转：方向键各转 6 度。OrbitControls 自己不支持键盘。
    const spherical = new THREE.Spherical();
    const rotateCamera = (deltaTheta: number, deltaPhi: number) => {
      spherical.setFromVector3(camera.position);
      spherical.theta += deltaTheta;
      spherical.phi = THREE.MathUtils.clamp(spherical.phi + deltaPhi, 0.05, Math.PI - 0.05);
      camera.position.setFromSpherical(spherical);
      camera.lookAt(0, 0, 0);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      const step = THREE.MathUtils.degToRad(6);
      let handled = true;
      if (event.key === 'ArrowLeft') rotateCamera(-step, 0);
      else if (event.key === 'ArrowRight') rotateCamera(step, 0);
      else if (event.key === 'ArrowUp') rotateCamera(0, -step);
      else if (event.key === 'ArrowDown') rotateCamera(0, step);
      else handled = false;
      if (handled) event.preventDefault();
    };
    renderer.domElement.addEventListener('keydown', onKeyDown);

    // 演示时慢慢自转，一有操作就停。系统设了"减少动态效果"就不转。
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    controls.autoRotate = !reduceMotion;
    controls.autoRotateSpeed = 0.3;
    const stopAutoRotate = () => {
      controls.autoRotate = false;
    };
    controls.addEventListener('start', stopAutoRotate);

    const resizeObserver = new ResizeObserver(() => {
      const w = container.clientWidth;
      const h = container.clientHeight;
      if (w === 0 || h === 0) return;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    });
    resizeObserver.observe(container);

    renderer.setAnimationLoop(() => {
      controls.update();
      renderer.render(scene, camera);
    });

    threeRef.current = {
      renderer,
      scene,
      camera,
      controls,
      overlayMaterial,
      baseMaterial,
      grayMaterial,
      baseMesh,
      overlayMesh,
      resizeObserver,
    };

    return () => {
      renderer.domElement.removeEventListener('keydown', onKeyDown);
      controls.removeEventListener('start', stopAutoRotate);
      resizeObserver.disconnect();
      renderer.setAnimationLoop(null);
      controls.dispose();
      geometry.dispose();
      overlayGeometry.dispose();
      baseMaterial.dispose();
      grayMaterial.dispose();
      overlayMaterial.dispose();
      renderer.dispose();
      renderer.domElement.remove();
      threeRef.current = null;
    };
  }, []);

  // 贴图变化时换贴图，或者换成灰球。
  useEffect(() => {
    const three = threeRef.current;
    if (!three) return;
    const { overlayMesh, overlayMaterial, baseMesh, baseMaterial, grayMaterial, renderer } = three;
    if (texture) {
      texture.anisotropy = renderer.capabilities.getMaxAnisotropy();
      overlayMaterial.map = texture;
      overlayMaterial.needsUpdate = true;
      overlayMesh.visible = true;
      baseMesh.material = baseMaterial;
    } else {
      overlayMaterial.map = null;
      overlayMaterial.needsUpdate = true;
      overlayMesh.visible = false;
      baseMesh.material = grayMaterial;
    }
  }, [texture]);

  return <div ref={containerRef} className="globe-container" />;
}

export default Globe;
