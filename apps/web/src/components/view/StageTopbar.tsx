/**
 * 画面顶部的一条，2D 和 3D 共用：左边是当前显示什么（时间、情景、图层），
 * 读取中时中间有一条提示，右边放切换视图等小工具。
 * 文字原来在 GlobeOverlay 里，搬到这里以后一个字都没改。
 */

import type { ReactNode } from 'react';
import type { GlobeState } from '../../types/app';
import { LAYER_LABELS_ZH, formatMa } from '../../logic/labels';

interface StageTopbarProps {
  state: GlobeState;
  scenarioName: string;
  children?: ReactNode;
}

export function StageTopbar({ state, scenarioName, children }: StageTopbarProps) {
  return (
    <div className="stage-topbar">
      <p className="globe-caption">
        {formatMa(state.timeMa)} · {scenarioName}
        {state.kind === 'showing' ? ` · ${LAYER_LABELS_ZH[state.layer]}` : ''}
      </p>
      {state.kind === 'loading' && (
        <div className="globe-loading" role="status">
          <span className="globe-loading__dot" aria-hidden="true" />
          正在读取 {formatMa(state.timeMa)} 的{LAYER_LABELS_ZH[state.layer]}贴图…
        </div>
      )}
      <div className="stage-tools">{children}</div>
    </div>
  );
}

export default StageTopbar;
