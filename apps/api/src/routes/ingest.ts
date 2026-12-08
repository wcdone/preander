import type { FastifyInstance } from 'fastify';
import { ObjectId } from 'mongodb';
import { config, logger, writeLog } from '@preander/shared';

/**
 * Auth для приёма (см. ТЗ §5): whitelist IP + токен.
 * IP клиента берём из заголовка x-forwarded-for (за nginx) или socket.
 */
function clientIp(req: { headers: Record<string, unknown>; ip: string }): string {
  const xff = req.headers['x-forwarded-for'];
  if (typeof xff === 'string' && xff) return xff.split(',')[0].trim();
  return req.ip;
}

export async function checkIngestAuth(req: {
  headers: Record<string, unknown>;
  ip: string;
}): Promise<{ ok: boolean; code?: number; message?: string }> {
  const token = req.headers['authorization'];
  const expected = config.api.ingestToken;

  if (!expected || expected === '') {
    // dev-режим: токен не задан — пропускаем
  } else if (typeof token !== 'string' || token !== `Bearer ${expected}`) {
    return { ok: false, code: 401, message: 'Unauthorized' };
  }

  const ip = clientIp(req);
  const whitelist = config.api.ingestIpWhitelist;
  if (whitelist.length > 0 && !whitelist.includes(ip)) {
    return { ok: false, code: 403, message: 'Forbidden' };
  }

  return { ok: true };
}

/**
 * Валидация входного JSON (реальная схема контейнера).
 * Обязательные: reg_id (number), main (object). dbrain опционален.
 */
export function validateContainer(body: unknown): {
  ok: boolean;
  code?: number;
  message?: string;
} {
  if (body == null || typeof body !== 'object' || Array.isArray(body)) {
    return { ok: false, code: 400, message: 'Invalid JSON body' };
  }
  const obj = body as Record<string, unknown>;
  if (typeof obj.reg_id !== 'number' || !Number.isFinite(obj.reg_id)) {
    return { ok: false, code: 422, message: 'reg_id is required (number)' };
  }
  if (obj.main == null || typeof obj.main !== 'object' || Array.isArray(obj.main)) {
    return { ok: false, code: 422, message: 'main is required (object)' };
  }
  if (obj.schema_version !== undefined && typeof obj.schema_version !== 'string') {
    return { ok: false, code: 422, message: 'schema_version must be a string' };
  }
  return { ok: true };
}

export async function registerIngestRoutes(app: FastifyInstance): Promise<void> {
  app.post(
    '/requests',
    {
      config: {
        rateLimit: {
          max: config.api.ingestRateLimitMax,
          timeWindow: config.api.ingestRateLimitWindowMs,
        },
      },
    },
    async (req, reply) => {
    const auth = await checkIngestAuth(req);
    if (!auth.ok) {
      return reply.code(auth.code ?? 401).send({
        error: { code: auth.code === 403 ? 'FORBIDDEN' : 'UNAUTHORIZED', message: auth.message },
      });
    }

    const val = validateContainer(req.body);
    if (!val.ok) {
      return reply.code(val.code ?? 422).send({
        error: { code: 'VALIDATION_FAILED', message: val.message },
      });
    }

    try {
      const { ingestContainer } = await import('@preander/shared');
      const { created, request_id } = await ingestContainer(req.body as never);

      // Журнал приёма (ТЗ §3: все обмены, включая Регистрацию).
      await writeLog({
        request_id: new ObjectId(request_id),
        system: 'registration',
        step: 'ingest',
        direction: 'request',
        method: 'POST',
        url: '/api/v1/requests',
        headers: {}, // заголовки приёма не храним (Authorization — секрет)
        body: req.body,
        http_code: created ? 201 : 200,
      });

      return reply
        .code(created ? 201 : 200)
        .send({ status: 'accepted', request_id, duplicate: !created });
    } catch (err) {
      const e = err as { code?: number };
      // E11000 — гонка двух одновременных POST (см. ТЗ §5)
      if (e?.code === 11000) {
        logger.warn('duplicate key race on ingest');
        const { collections } = await import('@preander/shared');
        const regId = (req.body as Record<string, unknown>).reg_id as number;
        const doc = await collections
          .requests()
          .findOne({ reg_id: regId }, { projection: { _id: 1 } });
        if (doc) {
          return reply
            .code(200)
            .send({ status: 'accepted', request_id: doc._id.toString(), duplicate: true });
        }
      }
      logger.error(err, 'ingest internal error');
      return reply.code(500).send({ error: { code: 'INTERNAL', message: 'Internal error' } });
    }
  });
}
