import { config } from './config.js';
import type { LogSystem } from './types.js';

/** Секретные заголовки, которые не пишем в лог. */
const SECRET_HEADERS = ['authorization', 'proxy-authorization', 'cookie', 'set-cookie'];

function sanitizeHeaders(headers: Record<string, string>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(headers)) {
    out[k] = SECRET_HEADERS.includes(k.toLowerCase()) ? '***' : v;
  }
  return out;
}

export interface HttpResult {
  ok: boolean;
  http_code: number | null;
  body: unknown;
  url: string;
  method: string;
  headers: Record<string, unknown>;
  duration_ms: number;
  error?: string;
}

export type LogSink = (entry: {
  system: LogSystem;
  step: string;
  direction: 'request' | 'response';
  method: string;
  url: string;
  headers: Record<string, unknown>;
  body: unknown;
  http_code: number | null;
}) => Promise<void> | void;

/**
 * HTTP-клиент к Спутнику с Basic auth (см. ТЗ §8).
 * Каждый обмен логируется через LogSink (пишет в коллекцию `logs`).
 */
export class SputnikClient {
  constructor(private readonly log: LogSink = () => {}) {}

  private basicAuth(): string {
    return 'Basic ' + Buffer.from(`${config.sputnik.user}:${config.sputnik.pass}`).toString('base64');
  }

  private fullUrl(path: string): string {
    return `${config.sputnik.baseUrl.replace(/\/$/, '')}${path}`;
  }

  async post<T = unknown>(path: string, body: unknown, step: string): Promise<HttpResult> {
    const url = this.fullUrl(path);
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      Authorization: this.basicAuth(),
    };
    const started = Date.now();

    await this.log({
      system: 'sputnik',
      step,
      direction: 'request',
      method: 'POST',
      url,
      headers: sanitizeHeaders(headers),
      body,
      http_code: null,
    });

    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), config.worker.httpTimeoutMs);
      let res: Response;
      try {
        res = await fetch(url, {
          method: 'POST',
          headers,
          body: JSON.stringify(body),
          signal: controller.signal,
        });
      } finally {
        clearTimeout(timer);
      }

      const text = await res.text();
      let parsed: unknown = text;
      try {
        parsed = text ? JSON.parse(text) : null;
      } catch {
        parsed = text;
      }

      const result: HttpResult = {
        ok: res.ok,
        http_code: res.status,
        body: parsed,
        url,
        method: 'POST',
        headers: sanitizeHeaders(headers),
        duration_ms: Date.now() - started,
      };

      await this.log({
        system: 'sputnik',
        step,
        direction: 'response',
        method: 'POST',
        url,
        headers: sanitizeHeaders(headers),
        body: parsed,
        http_code: res.status,
      });

      return result;
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      const result: HttpResult = {
        ok: false,
        http_code: null,
        body: null,
        url,
        method: 'POST',
        headers: sanitizeHeaders(headers),
        duration_ms: Date.now() - started,
        error: msg,
      };
      await this.log({
        system: 'sputnik',
        step,
        direction: 'response',
        method: 'POST',
        url,
        headers: sanitizeHeaders(headers),
        body: { error: msg },
        http_code: null,
      });
      return result;
    }
  }
}
