import { connectDb, closeDb, collections, config, logger } from '@preander/shared';

/**
 * Очистка старых заявок (см. ТЗ §9, TODO §12.8).
 * Удаляет заявки старше RETENTION_DAYS (и их логи).
 * Использование: npm run cleanup
 */
async function main() {
  if (config.retentionDays <= 0) {
    logger.info('RETENTION_DAYS=0 — очистка отключена');
    return;
  }
  await connectDb();
  const cutoff = new Date(Date.now() - config.retentionDays * 24 * 60 * 60 * 1000);

  const requests = collections.requests();
  const logs = collections.logs();

  const old = await requests.find({ created_at: { $lt: cutoff } }, { projection: { _id: 1 } }).toArray();
  const ids = old.map((d) => d._id);

  if (ids.length > 0) {
    await logs.deleteMany({ request_id: { $in: ids } });
    const del = await requests.deleteMany({ _id: { $in: ids } });
    logger.info({ deletedRequests: del.deletedCount, deletedLogs: 'by request_id' }, 'Cleanup done');
  } else {
    logger.info('Nothing to clean');
  }
  await closeDb();
}

main();
