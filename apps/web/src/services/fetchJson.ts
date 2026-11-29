/**
 * 取 JSON。出错时抛出带中文说明的 Error，界面直接显示。
 */

export class FetchError extends Error {
  readonly url: string;
  readonly httpStatus?: number;

  constructor(url: string, message: string, httpStatus?: number) {
    super(message);
    this.name = 'FetchError';
    this.url = url;
    this.httpStatus = httpStatus;
  }
}

export async function fetchJson<T>(url: string, validate: (raw: unknown) => T): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, { headers: { Accept: 'application/json' } });
  } catch (err) {
    const detail = err instanceof Error ? err.message : String(err);
    throw new FetchError(url, `连不上 ${url}。${detail}`);
  }
  if (!response.ok) {
    throw new FetchError(url, `取不到 ${url}（HTTP ${response.status}）`, response.status);
  }
  // 开发服务器对不存在的地址会返回 index.html（200）。这时要说清楚是文件不存在。
  const contentType = response.headers.get('content-type') ?? '';
  if (contentType.includes('text/html')) {
    throw new FetchError(url, `取不到 ${url}：这个地址返回的是网页，不是 JSON，文件可能还没有生成。`, response.status);
  }
  let raw: unknown;
  try {
    raw = await response.json();
  } catch {
    throw new FetchError(url, `${url} 不是合法的 JSON。`);
  }
  try {
    return validate(raw);
  } catch (err) {
    const detail = err instanceof Error ? err.message : String(err);
    throw new FetchError(url, `${url} 的内容和约定不一致：${detail}`);
  }
}
