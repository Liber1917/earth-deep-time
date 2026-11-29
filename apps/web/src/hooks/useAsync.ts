/**
 * 一个小的异步读取 hook。没有状态管理库，所以自己处理三件事：
 * 1. 竞态：快速拖滑块时，旧请求回来后不能覆盖新状态。
 * 2. 隔离：数据带着自己的键，键不等于当前键时不露出来，两个情景的数据不会混。
 * 3. 重试：出错后可以再发一次。
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import type { AsyncError, AsyncStatus } from '../types/app';

export interface AsyncState<T> {
  status: AsyncStatus;
  data: T | null;
  error: AsyncError | null;
  retry: () => void;
}

export function useAsync<T>(key: string | null, load: (() => Promise<T>) | null): AsyncState<T> {
  const [state, setState] = useState<{ key: string; status: AsyncStatus; data: T | null; error: AsyncError | null }>(
    { key: '', status: 'idle', data: null, error: null },
  );
  const [tick, setTick] = useState(0);
  const loadRef = useRef(load);
  loadRef.current = load;

  useEffect(() => {
    if (key === null || loadRef.current === null) return;
    const loader = loadRef.current;
    let active = true;
    setState({ key, status: 'loading', data: null, error: null });
    loader().then(
      (data) => {
        if (active) setState({ key, status: 'ready', data, error: null });
      },
      (err: unknown) => {
        if (!active) return;
        const message = err instanceof Error ? err.message : String(err);
        setState({ key, status: 'error', data: null, error: { key, message } });
      },
    );
    return () => {
      active = false;
    };
  }, [key, tick]);

  const retry = useCallback(() => setTick((t) => t + 1), []);

  // 键不匹配说明这是上一个（情景，时间）的残留，不能显示。
  const current = state.key === key && key !== null;
  if (!current) {
    return key === null || load === null
      ? { status: 'idle', data: null, error: null, retry }
      : { status: 'loading', data: null, error: null, retry };
  }
  return { status: state.status, data: state.data, error: state.error, retry };
}
