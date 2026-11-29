/**
 * 错误提示。取不到 JSON 或贴图时列在这里，每条可以单独重试。不白屏。
 */

import type { AsyncError } from '../../types/app';

interface ErrorBannerProps {
  errors: { error: AsyncError; onRetry: () => void }[];
}

export function ErrorBanner({ errors }: ErrorBannerProps) {
  if (errors.length === 0) return null;
  return (
    <div className="errors" role="alert" aria-label="错误提示">
      <p className="errors__title">有东西取不到。下面是具体情况。</p>
      <ul className="errors__list">
        {errors.map(({ error, onRetry }) => (
          <li key={error.key} className="errors__item">
            <span className="errors__message">{error.message}</span>
            <button type="button" className="errors__retry" onClick={onRetry}>
              重试
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default ErrorBanner;
