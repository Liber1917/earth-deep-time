/**
 * 叠在视图上的状态层：没有数据、出错的大提示。
 * "X Ma：没有数据"是硬规定，必须显眼，不能悄悄换成别的时间。
 * 顶部的时间说明和读取提示搬去了 view/StageTopbar.tsx（2D 和 3D 共用）。
 */

import type { GlobeState, LayerId } from '../../types/app';
import { FIXED_NOTICES, LAYER_LABELS_ZH, formatMa, noDataTitle } from '../../logic/labels';

interface GlobeOverlayProps {
  state: GlobeState;
  /** 这个情景有数据的时间，给"跳到"按钮用。 */
  dataTimes: number[];
  /** 当前时间有数据的图层，给"显示某图层"按钮用。 */
  availableLayers: LayerId[];
  onJumpTo: (timeMa: number) => void;
  onPickLayer: (layer: LayerId) => void;
}

export function GlobeOverlay({ state, dataTimes, availableLayers, onJumpTo, onPickLayer }: GlobeOverlayProps) {
  return (
    <div className="globe-overlay" aria-live="polite">
      {state.kind === 'no-data-time' && (
        <div className="globe-message globe-message--nodata" role="status">
          <p className="globe-message__title">{noDataTitle(state.timeMa)}</p>
          <p className="globe-message__hint">{FIXED_NOTICES.noDataMeaning}</p>
          {dataTimes.length > 0 && (
            <div className="chip-row">
              <span className="chip-row__label">有数据的时间：</span>
              {dataTimes.map((t) => (
                <button key={t} type="button" className="chip" onClick={() => onJumpTo(t)}>
                  跳到 {formatMa(t)}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {state.kind === 'no-data-layer' && (
        <div className="globe-message globe-message--nodata" role="status">
          <p className="globe-message__title">{noDataTitle(state.timeMa, state.layer)}</p>
          <p className="globe-message__hint">{FIXED_NOTICES.noDataMeaning}</p>
          {availableLayers.length > 0 && (
            <div className="chip-row">
              <span className="chip-row__label">这个时间有数据的图层：</span>
              {availableLayers.map((layer) => (
                <button key={layer} type="button" className="chip" onClick={() => onPickLayer(layer)}>
                  显示{LAYER_LABELS_ZH[layer]}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {state.kind === 'error' && (
        <div className="globe-message globe-message--error" role="alert">
          <p className="globe-message__title">取不到数据</p>
          <p className="globe-message__hint">{state.message}</p>
        </div>
      )}
    </div>
  );
}

export default GlobeOverlay;
