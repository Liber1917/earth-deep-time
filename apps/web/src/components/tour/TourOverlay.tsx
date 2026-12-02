/**
 * 导览卡。底居中悬浮，显示当前幕的标题和文案，配上一步/暂停/下一步/退出。
 */

interface TourOverlayProps {
  index: number;
  total: number;
  title: string;
  lines: string[];
  paused: boolean;
  onPrev: () => void;
  onPauseToggle: () => void;
  onNext: () => void;
  onExit: () => void;
}

export function TourOverlay({ index, total, title, lines, paused, onPrev, onPauseToggle, onNext, onExit }: TourOverlayProps) {
  return (
    <div className="tour-card" role="dialog" aria-label={`导览：${title}`}>
      <div className="tour-card__head">
        <span className="tour-card__step">
          导览 {index + 1}/{total}
        </span>
        <strong className="tour-card__title">{title}</strong>
        <button type="button" className="tour-card__exit" onClick={onExit} aria-label="退出导览">
          退出
        </button>
      </div>
      {lines.map((line) => (
        <p key={line} className="tour-card__line">
          {line}
        </p>
      ))}
      <div className="tour-card__controls">
        <button type="button" className="tour-card__btn" onClick={onPrev} disabled={index === 0}>
          上一步
        </button>
        <button type="button" className="tour-card__btn tour-card__btn--play" aria-pressed={paused} onClick={onPauseToggle}>
          {paused ? '继续' : '暂停'}
        </button>
        <button type="button" className="tour-card__btn" onClick={onNext} disabled={index === total - 1}>
          下一步
        </button>
        <div className="tour-card__dots" aria-hidden="true">
          {Array.from({ length: total }, (_, i) => (
            <span key={i} className={`tour-dot ${i === index ? 'tour-dot--on' : ''}`} />
          ))}
        </div>
      </div>
    </div>
  );
}

export default TourOverlay;
