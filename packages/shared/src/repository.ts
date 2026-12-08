import { ObjectId } from 'mongodb';
import { collections } from './db.js';
import { CLAIMABLE_STATUSES, RECLAIMABLE_STATUSES, Status } from './status.js';
import type { Container, LogSystem, RequestDoc } from './types.js';

/**
 * Приём контейнера (идемпотентный, см. ТЗ §5).
 * Атомарный findOneAndUpdate с upsert + $setOnInsert.
 * Возвращает: created=true — создали новую; created=false — дубль (вернули существующую).
 */
export async function ingestContainer(container: Container): Promise<{
  created: boolean;
  request_id: string;
}> {
  const col = collections.requests();
  const registration_id = container.registration_id;
  const now = new Date();

  const res = await col.findOneAndUpdate(
    { registration_id },
    {
      $setOnInsert: {
        registration_id,
        container,
        schema_version: container.schema_version ?? null,
        status: Status.NEW,
        creditrequest_id: null,
        peopleMainId: null,
        last_error: null,
        locked_by: null,
        locked_at: null,
        attempt: 0,
        version: 0,
        transformation: [],
        created_at: now,
        updated_at: now,
      },
    },
    { upsert: true, returnDocument: 'after', includeResultMetadata: true },
  );

  // При upsert findOneAndUpdate возвращает документ; признак "создана" —
  // отсутствие prior записи. Определяем по lastErrorObject.updatedExisting.
  const created = !res.lastErrorObject?.updatedExisting;
  const doc = res.value as RequestDoc | null;
  if (!doc) throw new Error('ingest failed: no document');
  return { created, request_id: doc._id.toString() };
}

/**
 * Атомарный claim заявки воркером (см. ТЗ §6).
 * Забирает только заявки в claimable-статусах с истёкшим/пустым lease.
 */
export async function claimRequest(
  workerId: string,
  leaseTimeoutMs: number,
): Promise<RequestDoc | null> {
  const col = collections.requests();
  const now = new Date();
  const cutoff = new Date(now.getTime() - leaseTimeoutMs);

  const res = await col.findOneAndUpdate(
    {
      $or: [
        // Новая/повторная заявка: берём, если lease пуст или истёк.
        {
          status: { $in: CLAIMABLE_STATUSES },
          $or: [{ locked_at: null }, { locked_at: { $lt: cutoff } }],
        },
        // Заявка «в работе» у упавшего воркера: перехват только по истечении lease.
        {
          status: { $in: RECLAIMABLE_STATUSES },
          locked_at: { $lt: cutoff },
        },
      ],
    },
    {
      $set: {
        locked_by: workerId,
        locked_at: now,
        status: Status.PREPARING,
        updated_at: now,
      },
    },
    { sort: { created_at: 1 }, returnDocument: 'after', includeResultMetadata: true },
  );

  return (res.value as RequestDoc | null) ?? null;
}

/** Сброс lease (освобождение заявки) — по завершении или при ошибке. */
export async function releaseRequest(requestId: ObjectId): Promise<void> {
  await collections.requests().updateOne(
    { _id: requestId },
    { $set: { locked_by: null, locked_at: null, updated_at: new Date() } },
  );
}

/** Обновление полей заявки по id. */
export async function updateRequest(
  requestId: ObjectId,
  patch: Record<string, unknown>,
): Promise<void> {
  await collections.requests().updateOne(
    { _id: requestId },
    { $set: { ...patch, updated_at: new Date() } },
  );
}

/**
 * Оптимистичная блокировка при редактировании из кабинета (см. ТЗ §7).
 * Возвращает true при успехе, false при конфликте версий (409).
 */
export async function updateRequestWithVersion(
  requestId: string,
  expectedVersion: number,
  patch: Record<string, unknown>,
): Promise<{ ok: boolean; conflict: boolean; version: number }> {
  const col = collections.requests();
  const res = await col.findOneAndUpdate(
    { _id: new ObjectId(requestId), version: expectedVersion },
    {
      $set: { ...patch, version: expectedVersion + 1, updated_at: new Date() },
    },
    { returnDocument: 'after', includeResultMetadata: true },
  );
  if (!res.value) {
    return { ok: false, conflict: true, version: expectedVersion };
  }
  return { ok: true, conflict: false, version: expectedVersion + 1 };
}

/** Запись в универсальный журнал обмена (см. ТЗ §3, коллекция `logs`). */
export async function writeLog(entry: {
  request_id: ObjectId | null;
  system: LogSystem;
  step: string;
  direction: 'request' | 'response';
  method: string;
  url: string;
  headers: Record<string, unknown>;
  body: unknown;
  http_code: number | null;
}): Promise<void> {
  await collections.logs().insertOne({ ...entry, created_at: new Date() });
}
