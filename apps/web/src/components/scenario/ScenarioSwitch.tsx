/**
 * 情景切换。两个情景各自独立，所有数据都按 scenario_id 分别读取。
 */

import type { ScenarioId } from '../../types/app';
import { SCENARIO_IDS } from '../../types/app';
import { SCENARIO_LABELS } from '../../logic/labels';

interface ScenarioSwitchProps {
  selected: ScenarioId;
  /** 每个情景的版本号，取自 timeline。取不到就不显示。 */
  versions: Partial<Record<ScenarioId, string>>;
  onChange: (scenarioId: ScenarioId) => void;
}

export function ScenarioSwitch({ selected, versions, onChange }: ScenarioSwitchProps) {
  return (
    <div className="scenario" role="group" aria-label="情景">
      <span className="scenario__label">情景</span>
      <div className="scenario__buttons">
        {SCENARIO_IDS.map((id) => {
          const isSelected = id === selected;
          const version = versions[id];
          return (
            <button
              key={id}
              type="button"
              className={`scenario-btn ${isSelected ? 'scenario-btn--selected' : ''}`}
              aria-pressed={isSelected}
              onClick={() => onChange(id)}
            >
              <span className="scenario-btn__name">{SCENARIO_LABELS[id]}</span>
              <span className="scenario-btn__meta">
                {id}
                {version ? ` · 版本 ${version}` : ''}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export default ScenarioSwitch;
