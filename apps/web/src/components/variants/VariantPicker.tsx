/**
 * 地形版本切换。只在 timeline point.variants 列出的时间点出现（现阶段是 Aurica 250、
 * Amasia 200 两个情景端点）；0 Ma 和没有该字段的点、paleomap_v1 整个情景都没有。
 * 版本名和顺序照管线：mtns=带山版（论文主版本），ctrl=平原版，pd=现代高度版。
 */

import type { VariantId } from '../../types/app';
import { VARIANT_LABELS_ZH } from '../../logic/labels';

interface VariantPickerProps {
  /** 当前时间可选的版本，顺序照 timeline 的 variants 字段。 */
  available: VariantId[];
  selected: VariantId;
  onChange: (variant: VariantId) => void;
}

export function VariantPicker({ available, selected, onChange }: VariantPickerProps) {
  if (available.length === 0) return null;
  return (
    <div className="variants" role="group" aria-label="地形版本">
      <p className="variants__label layers__label">地形版本</p>
      <div className="variants__buttons">
        {available.map((variant) => {
          const isSelected = variant === selected;
          return (
            <button
              key={variant}
              type="button"
              className={`variant-btn ${isSelected ? 'variant-btn--selected' : ''}`}
              aria-pressed={isSelected}
              onClick={() => onChange(variant)}
            >
              {VARIANT_LABELS_ZH[variant]}
            </button>
          );
        })}
      </div>
    </div>
  );
}

export default VariantPicker;
