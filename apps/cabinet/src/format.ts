/** Часовой пояс отображения дат (передаётся на этапе сборки через VITE_TZ). */
const TIMEZONE = import.meta.env.VITE_TZ || 'Asia/Krasnoyarsk';

/** Форматирование ISO-даты для отображения (ru-RU), в зоне TIMEZONE. */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const s = iso.trim();
  // Сервер шлёт naive UTC (без таймзоны) — добавляем 'Z', иначе Date примет за локальное
  const normalized = /([zZ]|[+-]\d{2}:?\d{2})$/.test(s) ? s : s + 'Z';
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('ru-RU', {
    timeZone: TIMEZONE,
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

/** Аккуратный JSON для произвольного значения. */
export function prettyJson(value: unknown): string {
  try {
    if (typeof value === 'string') {
      const parsed = JSON.parse(value);
      return JSON.stringify(parsed, null, 2);
    }
    return JSON.stringify(value, null, 2);
  } catch {
    return typeof value === 'string' ? value : String(value);
  }
}
