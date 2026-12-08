import {
  config,
  connectDb,
  ensureIndexes,
  logger,
  closeDb,
  claimRequest,
  processRequest,
} from '@preander/shared';
import { setTimeout as sleep } from 'node:timers/promises';

/**
 * Воркер — фоновый процесс обработки очереди (см. ТЗ §6).
 * Непрерывно опрашивает БД, атомарно забирает заявки, обрабатывает конвейер.
 * Горизонтально масштабируется: несколько экземпляров безопасно делят очередь
 * за счёт атомарного claim + lease.
 */

let running = true;

async function shutdown() {
  running = false;
  await closeDb();
  process.exit(0);
}
process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

async function tick(): Promise<void> {
  // Забираем заявки до тех пор, пока очередь не опустеет (burst), затем спим.
  let claimed = 0;
  for (;;) {
    const request = await claimRequest(config.worker.workerId, config.worker.leaseTimeoutMs);
    if (!request) break;
    claimed++;
    // Обрабатываем асинхронно, но последовательно в рамках tick для простоты.
    // Для параллелизма внутри одного воркера можно поднять N тредов/промисов (TODO §10).
    await processRequest(request._id).catch((err) => {
      logger.error({ request_id: request._id.toString(), err }, 'processRequest failed');
    });
  }
  if (claimed > 0) {
    logger.info({ claimed }, 'tick processed');
  }
}

async function main() {
  await connectDb();
  await ensureIndexes();
  logger.info({ workerId: config.worker.workerId }, 'Worker started');

  while (running) {
    try {
      await tick();
    } catch (err) {
      logger.error(err, 'tick error');
    }
    await sleep(config.worker.pollIntervalMs);
  }
}

main();
