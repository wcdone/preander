import type { Container, TransformStep } from './types.js';

/**
 * Функция трансформации: принимает контейнер, возвращает изменённый (или тот же).
 * Выход предыдущей — вход следующей (см. ТЗ §6 «Трансформация данных»).
 */
export interface TransformFn {
  name: string;
  run(container: Container): Container | Promise<Container>;
}

/**
 * Реестр функций трансформации.
 * ПОКА ОДНА ЗАГЛУШКА (noop). Список реальных функций — TODO §12.7.
 * Регистрируются здесь; параметры — через config/env.
 */
export const transforms: TransformFn[] = [
  {
    name: 'noop_identity',
    run: (c) => c,
  },
];

export interface TransformResult {
  container: Container;
  steps: TransformStep[];
  ok: boolean;
}

/**
 * Последовательный запуск цепочки трансформации.
 * Ошибка на любом шаге → повтор всей цепочки с начала (попытки задаёт вызывающий).
 * Каждый шаг фиксирует имя, статус, ошибку, время, номер попытки, длительность.
 */
export async function runTransforms(
  container: Container,
  attempt: number,
): Promise<TransformResult> {
  const steps: TransformStep[] = [];
  let current = container;

  for (const fn of transforms) {
    const started = Date.now();
    try {
      current = await fn.run(current);
      steps.push({
        name: fn.name,
        status: 'ok',
        error: null,
        executed_at: new Date().toISOString(),
        attempt,
        duration_ms: Date.now() - started,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      steps.push({
        name: fn.name,
        status: 'error',
        error: msg,
        executed_at: new Date().toISOString(),
        attempt,
        duration_ms: Date.now() - started,
      });
      return { container: current, steps, ok: false };
    }
  }

  return { container: current, steps, ok: true };
}
