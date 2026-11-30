/**
 * 2D 地图和 3D 地球的切换按钮。顺序按 VIEW_IDS：平面地图在前，3D 地球在后。
 */

import { VIEW_IDS, type ViewId } from '../../types/app';

/** 按钮上的文字。 */
const VIEW_LABELS_ZH: Record<ViewId, string> = {
  map: '平面地图',
  globe: '3D 地球',
};

interface ViewSwitchProps {
  view: ViewId;
  onChange: (view: ViewId) => void;
}

export function ViewSwitch({ view, onChange }: ViewSwitchProps) {
  return (
    <div className="view-switch" role="group" aria-label="视图">
      {VIEW_IDS.map((id) => (
        <button
          key={id}
          type="button"
          className="view-btn"
          aria-pressed={view === id}
          onClick={() => onChange(id)}
        >
          {VIEW_LABELS_ZH[id]}
        </button>
      ))}
    </div>
  );
}

export default ViewSwitch;
