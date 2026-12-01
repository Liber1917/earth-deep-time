/**
 * 变体地址的测试。地形版本 ctrl/pd 走 variants/ 目录，mtns 主版本走原路径；
 * 变体贴图一律以变体 meta 所在目录为准，不能拿主 snapshot 的 assets。
 */

import { describe, expect, it } from 'vitest';
import { metaUrl, resolveTextureUrl } from './urls';
import type { Snapshot } from '../types/contract';

describe('metaUrl 的地形版本路径', () => {
  it('ctrl/pd 走 variants/<variant>/<time>/ 目录', () => {
    expect(metaUrl('aurica_v1', 250, 'ctrl')).toBe('/scenarios/aurica_v1/variants/ctrl/250/meta.json');
    expect(metaUrl('amasia_v1', 200, 'pd')).toBe('/scenarios/amasia_v1/variants/pd/200/meta.json');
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
