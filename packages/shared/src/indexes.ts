import { getDb } from './db.js';
import { logger } from './logger.js';

/**
 * Создание индексов (см. ТЗ §3).
 * Идемпотентно — безопасно вызывать при старте любого компонента.
 */
export async function ensureIndexes(): Promise<void> {
  const db = getDb();
  const requests = db.collection('requests');
  const logs = db.collection('logs');
  const users = db.collection('users');

  // Уникальный индекс идемпотентности приёма
  await requests.createIndex({ registration_id: 1 }, { unique: true });
  // Claim-запрос воркера: фильтр по статусу + lease
  await requests.createIndex({ status: 1, locked_at: 1 });
  // Сортировка списка (новые сверху)
  await requests.createIndex({ created_at: -1 });
  // Фильтр кабинета (статус + дата)
  await requests.createIndex({ status: 1, created_at: -1 });

  await logs.createIndex({ request_id: 1, created_at: 1 });
  await logs.createIndex({ created_at: 1 });

  await users.createIndex({ login: 1 }, { unique: true });

  logger.info('Indexes ensured');
}
