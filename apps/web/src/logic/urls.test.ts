/**
 * 变体地址的测试。地形版本 ctrl/pd 走 variants/ 目录，mtns 主版本走原路径；
 * 变体贴图一律以变体 meta 所在目录为准，不能拿主 snapshot 的 assets。
 */

import { describe, expect, it } from 'vitest';
import { metaUrl, resolveTextureUrl } from './urls';
import type { Snapshot } from '../types/contract';

describe('metaUrl 的地形版本路径', () => {
  it('ctrl/pd/local 走 variants/<variant>/<time>/ 目录', () => {
    expect(metaUrl('aurica_v1', 250, 'ctrl')).toBe('/scenarios/aurica_v1/variants/ctrl/250/meta.json');
    expect(metaUrl('amasia_v1', 200, 'pd')).toBe('/scenarios/amasia_v1/variants/pd/200/meta.json');
    expect(metaUrl('aurica_v1', 250, 'local')).toBe('/scenarios/aurica_v1/variants/local/250/meta.json');
  });

  it('mtns 和不传都走原路径；0 Ma 仍是 modern', () => {
    expect(metaUrl('aurica_v1', 250, 'mtns')).toBe('/scenarios/aurica_v1/250/meta.json');
    expect(metaUrl('aurica_v1', 250)).toBe('/scenarios/aurica_v1/250/meta.json');
    expect(metaUrl('aurica_v1', 0)).toBe('/modern/terrain_meta.json');
  });
});

describe('resolveTextureUrl 的变体取图', () => {
  // resolveTextureUrl 只读 assets，其余字段在这里无关，用 unknown 绕过完整形状。
  const snapshot = {
    assets: { terrain: '/scenarios/aurica_v1/250/terrain.png' },
  } as unknown as Snapshot;

  it('主版本优先用 snapshot.assets', () => {
    expect(resolveTextureUrl(snapshot, '/scenarios/aurica_v1/250/meta.json', 'terrain.png', 'terrain')).toBe(
      '/scenarios/aurica_v1/250/terrain.png',
    );
  });

  it('变体不理会 snapshot.assets（那记的是主版本的地址），用变体 meta 所在目录', () => {
    expect(
      resolveTextureUrl(snapshot, '/scenarios/aurica_v1/variants/ctrl/250/meta.json', 'terrain.png', 'terrain', 'ctrl'),
    ).toBe('/scenarios/aurica_v1/variants/ctrl/250/terrain.png');
    expect(
      resolveTextureUrl(snapshot, '/scenarios/amasia_v1/variants/pd/200/meta.json', 'terrain.png', 'terrain', 'pd'),
    ).toBe('/scenarios/amasia_v1/variants/pd/200/terrain.png');
  });

  it('变体 meta 没有 asset 时没有地址', () => {
    expect(
      resolveTextureUrl(snapshot, '/scenarios/aurica_v1/variants/ctrl/250/meta.json', undefined, 'terrain', 'ctrl'),
    ).toBeUndefined();
  });
});

describe('resolveTextureUrl 的逐月取图', () => {
  // paleomap_v1 气候帧：snapshot.assets 记的年平均贴图就是真实位置，逐月贴图在同目录换文件名。
  const climateSnapshot = {
    assets: { tsurf: '/scenarios/paleomap_v1/climate/50/tsurf.png' },
  } as unknown as Snapshot;

  it('选月份时把 snapshot.assets 的年平均文件名换成 _m<两位月>', () => {
    expect(
      resolveTextureUrl(climateSnapshot, '/scenarios/paleomap_v1/50/meta.json', 'climate/50/tsurf.png', 'tsurf', undefined, 3),
    ).toBe('/scenarios/paleomap_v1/climate/50/tsurf_m03.png');
    expect(
      resolveTextureUrl(climateSnapshot, '/scenarios/paleomap_v1/50/meta.json', 'climate/50/tsurf.png', 'tsurf', undefined, 12),
    ).toBe('/scenarios/paleomap_v1/climate/50/tsurf_m12.png');
  });

  it('snapshot 没有年平均地址时，退回 meta 所在目录加逐月文件名', () => {
    expect(
      resolveTextureUrl(null, '/scenarios/paleomap_v1/50/meta.json', 'climate/50/tsurf.png', 'tsurf', undefined, 3),
    ).toBe('/scenarios/paleomap_v1/50/climate/50/tsurf_m03.png');
  });

  it('月份为 null（年均）时回到主版本规则，用 snapshot.assets', () => {
    expect(
      resolveTextureUrl(climateSnapshot, '/scenarios/paleomap_v1/50/meta.json', 'climate/50/tsurf.png', 'tsurf', undefined, null),
    ).toBe('/scenarios/paleomap_v1/climate/50/tsurf.png');
  });

  it('选月份但 snapshot 和 meta 都没有年平均地址时，没有地址', () => {
    expect(resolveTextureUrl(null, '/scenarios/paleomap_v1/50/meta.json', undefined, 'tsurf', undefined, 1)).toBeUndefined();
  });

  it('meta 的 asset 是站内逻辑路径（以 / 开头）时直接用，不拼 meta 目录', () => {
    expect(
      resolveTextureUrl(null, '/scenarios/paleomap_v1/50/meta.json', '/scenarios/paleomap_v1/climate/50/tsurf.png', 'tsurf'),
    ).toBe('/scenarios/paleomap_v1/climate/50/tsurf.png');
    expect(
      resolveTextureUrl(null, '/scenarios/paleomap_v1/50/meta.json', '/scenarios/paleomap_v1/climate/50/tsurf.png', 'tsurf', undefined, 3),
    ).toBe('/scenarios/paleomap_v1/climate/50/tsurf_m03.png');
  });

  it('变体（local）的逐月不理会 snapshot.assets，用变体 meta 所在目录', () => {
    expect(
      resolveTextureUrl(climateSnapshot, '/scenarios/aurica_v1/variants/local/250/meta.json', 'tsurf.png', 'tsurf', 'local', 3),
    ).toBe('/scenarios/aurica_v1/variants/local/250/tsurf_m03.png');
  });
});
