/**
 * 图层选择。一次只显示一层。
 * 当前时间没有的图层按钮可以聚焦（键盘用户能发现它），但按了没反应，并标"无数据"。
 * 不悄悄换成别的图层。
 */

import type { LayerId } from '../../types/app';
import { LAYER_IDS } from '../../types/app';
import { LAYER_LABELS_ZH, STATUS_LABELS_ZH } from '../../logic/labels';

interface LayerPickerProps {
  selected: LayerId;
  /** 当前时间有数据的图层。 */
  available: LayerId[];
  onChange: (layer: LayerId) => void;
}

export function LayerPicker({ selected, available, onChange }: LayerPickerProps) {
  return (
    <div className="layers" role="group" aria-label="图层">
      <p className="layers__label">图层</p>
      <div className="layers__buttons">
        {LAYER_IDS.map((layer) => {
          const isAvailable = available.includes(layer);
          const isSelected = layer === selected;
          return (
            <button
              key={layer}
              type="button"
              className={`layer-btn ${isSelected ? 'layer-btn--selected' : ''} ${isAvailable ? '' : 'layer-btn--nodata'}`}
              aria-pressed={isSelected}
              aria-disabled={!isAvailable}
              onClick={() => {
                if (isAvailable) onChange(layer);
              }}
            >
              <span className="layer-btn__name">{LAYER_LABELS_ZH[layer]}</span>
              {!isAvailable && <span className="layer-btn__badge">{STATUS_LABELS_ZH.data_unavailable}</span>}
            </button>
          );
        })}
      </div>
    </div>
  );
}

export default LayerPicker;
