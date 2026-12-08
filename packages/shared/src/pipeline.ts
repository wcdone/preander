import { ObjectId } from 'mongodb';
import { config } from './config.js';
import { logger } from './logger.js';
import { collections } from './db.js';
import { Status } from './status.js';
import type { Container, RequestDoc } from './types.js';
import { SputnikClient, type LogSink } from './sputnik.js';
import { runTransforms } from './transform.js';
import { updateRequest, writeLog, releaseRequest } from './repository.js';
import { setTimeout as sleep } from 'node:timers/promises';

/**
 * Конвейер обработки заявки (см. ТЗ §6):
 *   claim -> подготовка -> трансформация -> разложение -> create -> dbrain.
 * Логика разложения (маппинг полей) — ЗАГЛУШКА (см. TODO §12.1/§12.2):
 * контейнер передаётся в create «как есть», dbrain строится по маппингу из §8.
 */

interface SputnikCreateResponse {
  status: 0 | 1;
  responseDate?: string;
  id?: number | null;
  peopleMainId?: number | null;
  errors?: { errortext?: string }[] | null;
}

interface SputnikDbrainResponse {
  status: 0 | 1;
  errors?: unknown;
  responsedate?: string;
}

/** Разложение контейнера на тело create (реальная схема: create = main). */
export function buildCreateBody(container: Container): Record<string, unknown> {
  return container.main;
}

/** Разложение на тело dbrain (реальная схема §8). */
export function buildDbrainBody(
  container: Container,
  create: SputnikCreateResponse,
): Record<string, unknown> {
  return {
    reg_id: container.reg_id,
    creditrequest_id: create.id,
    peoplemain_id: create.peopleMainId,
    service_answer: container.dbrain?.service_answer ?? {},
  };
}

/** HTTP успех = 2xx (не только 200). */
function isHttp2xx(code: number | null): boolean {
  return code != null && code >= 200 && code < 300;
}

/** Извлечь текст ошибок Спутника (status:0) в одну строку. */
function extractErrors(body: unknown): string | null {
  const obj = body as { errors?: { errortext?: string }[] } | null;
  const list = obj?.errors?.map((e) => e.errortext).filter(Boolean) ?? [];
  return list.length > 0 ? list.join('; ') : null;
}

/** Дедуп: Спутник вернул «уже существует» (повторный create по клиенту). */
export function isDuplicateError(body: unknown): boolean {
  const text = extractErrors(body);
  if (!text) return false;
  return /уже существует|существует/i.test(text);
}

/**
 * Обработка одной заявки. Вызывается воркером после claim.
 * Lease гарантированно освобождается в finally (см. ТЗ §6).
 */
export async function processRequest(requestId: ObjectId): Promise<void> {
  const requests = collections.requests();
  const doc = (await requests.findOne({ _id: requestId })) as RequestDoc | null;
  if (!doc) return; // удалена

  // Счётчик попыток обработки — инкрементируем один раз при входе.
  await requests.updateOne({ _id: requestId }, { $inc: { attempt: 1 } });

  const logSink: LogSink = async (entry) => {
    await writeLog({ ...entry, request_id: requestId });
  };
  const sputnik = new SputnikClient(logSink);

  try {
    // ---- Этап 1: трансформация ----
    await updateRequest(requestId, { status: Status.TRANSFORMING });

    let container = doc.container;
    let transformOk = false;
    for (let attempt = 1; attempt <= config.worker.transformMaxAttempts; attempt++) {
      const res = await runTransforms(container, attempt);
      container = res.container;
      if (res.ok) {
        transformOk = true;
        await updateRequest(requestId, {
          status: Status.SENDING,
          container,
          transformation: res.steps,
        });
        break;
      }
      await updateRequest(requestId, { transformation: res.steps });
    }
    if (!transformOk) {
      await updateRequest(requestId, { status: Status.TRANSFORM_ERROR });
      return;
    }

    // ---- Идемпотентность частичного успеха (см. ТЗ §4) ----
    // Если уже есть creditrequest_id + peopleMainId — делаем только dbrain.
    const fresh = (await requests.findOne({ _id: requestId })) as RequestDoc | null;
    if (fresh?.creditrequest_id != null && fresh?.peopleMainId != null) {
      await doDbrain(requestId, container, {
        id: fresh.creditrequest_id,
        peopleMainId: fresh.peopleMainId,
      });
      return;
    }

    // ---- Этап 2: create ----
    const createBody = buildCreateBody(container);
    await updateRequest(requestId, { status: Status.SENDING });

    let createResponse: SputnikCreateResponse | undefined;
    for (let attempt = 1; attempt <= config.worker.sendMaxAttempts; attempt++) {
      const http = await sputnik.post<unknown>(
        '/api/rest/request/create',
        createBody,
        'create',
      );

      if (isHttp2xx(http.http_code)) {
        createResponse = http.body as SputnikCreateResponse;
        break;
      }
      // не-2xx/таймаут -> задержка -> повтор (§6)
      if (attempt < config.worker.sendMaxAttempts) await sleep(config.worker.retryDelayMs);
    }

    if (!createResponse) {
      await updateRequest(requestId, { status: Status.SPUTNIK_TRANSFER_ERROR });
      return;
    }

    // status:0 — ошибка валидации на стороне Спутника, dbrain не шлём.
    // Отдельно выделяем дедуп («уже существует») — терминальный статус.
    if (createResponse.status === 0) {
      const duplicate = isDuplicateError(createResponse);
      await updateRequest(requestId, {
        status: duplicate ? Status.SPUTNIK_DUPLICATE : Status.SPUTNIK_VALIDATION_ERROR,
        creditrequest_id: null,
        peopleMainId: null,
        last_error: extractErrors(createResponse),
      });
      return;
    }

    // status:1 — успех create.
    await updateRequest(requestId, {
      status: Status.CREATED,
      creditrequest_id: createResponse.id ?? null,
      peopleMainId: createResponse.peopleMainId ?? null,
      last_error: null,
    });

    // ---- Этап 3: dbrain (обогащение) ----
    await doDbrain(requestId, container, {
      id: createResponse.id ?? null,
      peopleMainId: createResponse.peopleMainId ?? null,
    });
  } catch (err) {
    logger.error({ request_id: requestId.toString(), err }, 'processRequest unexpected error');
    await updateRequest(requestId, { status: Status.PREPARE_ERROR });
  } finally {
    // Освобождаем lease при любом исходе (успех/ошибка/исключение).
    await releaseRequest(requestId);
  }
}

async function doDbrain(
  requestId: ObjectId,
  container: Container,
  create: { id: number | null; peopleMainId: number | null },
): Promise<void> {
  const sputnik = new SputnikClient((e) => writeLog({ ...e, request_id: requestId }));
  const body = buildDbrainBody(container, {
    status: 1,
    id: create.id,
    peopleMainId: create.peopleMainId,
  });

  let response: SputnikDbrainResponse | undefined;
  for (let attempt = 1; attempt <= config.worker.sendMaxAttempts; attempt++) {
    const http = await sputnik.post<unknown>('/api/rest/dbrain/request', body, 'dbrain');
    if (isHttp2xx(http.http_code)) {
      response = http.body as SputnikDbrainResponse;
      break;
    }
    if (attempt < config.worker.sendMaxAttempts) await sleep(config.worker.retryDelayMs);
  }

  if (!response) {
    await updateRequest(requestId, { status: Status.SPUTNIK_TRANSFER_ERROR });
    return;
  }
  if (response.status === 0) {
    await updateRequest(requestId, {
      status: Status.SPUTNIK_VALIDATION_ERROR,
      last_error: extractErrors(response),
    });
    return;
  }
  await updateRequest(requestId, { status: Status.ENRICHED, last_error: null });
}
