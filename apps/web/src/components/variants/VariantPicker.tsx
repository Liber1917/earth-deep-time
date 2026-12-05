/**
 * 地形版本切换。只在 timeline point.variants 列出的时间点出现（现阶段是 Aurica 250、
 * Amasia 200 两个情景端点）；0 Ma 和没有该字段的点、paleomap_v1 整个情景都没有。
 * 版本名和顺序照管线：local=本地模拟（本项目数据，端点默认），mtns=带山版（论文主版本），
 * ctrl=平原版，pd=现代高度版。
 * 下面的一句话说明当前版本的数据是谁家的（local 是本项目的，其余是论文的）。
 */

import type { VariantId } from '../../types/app';
import { VARIANT_LABELS_ZH } from '../../logic/labels';

interface VariantPickerProps {
  /** 当前时间可选的版本，顺序照 timeline 的 variants 字段。 */
  available: VariantId[];
  selected: VariantId;
  /** 当前选中版本的说明（VARIANT_NOTES_ZH）。 */
  note: string;
  onChange: (variant: VariantId) => void;
}

export function VariantPicker({ available, selected, note, onChange }: VariantPickerProps) {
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
      <p className="variants__note">{note}</p>
    </div>
  );
}

export default VariantPicker;
