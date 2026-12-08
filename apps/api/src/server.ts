import Fastify from 'fastify';
import rateLimit from '@fastify/rate-limit';
import { config, connectDb, ensureIndexes, logger, closeDb } from '@preander/shared';
import { registerIngestRoutes } from './routes/ingest.js';
import { registerCabinetRoutes } from './routes/cabinet.js';

export async function buildServer() {
  const app = Fastify({
    logger: false,
    bodyLimit: config.api.ingestMaxBodyBytes,
  });

  // Rate-limit — только на маршруты с явным config.rateLimit (приём).
  // Кабинет не лимитируется глобально (автообновление списка).
  await app.register(rateLimit, {
    global: false,
    max: config.api.ingestRateLimitMax,
    timeWindow: config.api.ingestRateLimitWindowMs,
  });

  app.register(registerIngestRoutes, { prefix: '/api/v1' });
  app.register(registerCabinetRoutes, { prefix: '/api/cabinet' });

  app.get('/health', async () => ({ ok: true, service: 'preander-api' }));

  return app;
}

async function main() {
  await connectDb();
  await ensureIndexes();
  const app = await buildServer();
  try {
    await app.listen({ port: config.api.port, host: '0.0.0.0' });
    logger.info({ port: config.api.port }, 'API listening');
  } catch (err) {
    logger.error(err, 'API failed to start');
    await closeDb();
    process.exit(1);
  }
}

main();
