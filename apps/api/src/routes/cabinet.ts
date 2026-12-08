import type { FastifyInstance, FastifyReply, FastifyRequest } from 'fastify';
import { ObjectId } from 'mongodb';
import bcrypt from 'bcryptjs';
import jwt from 'jsonwebtoken';
import {
  config,
  collections,
  isResendable,
  Status,
  updateRequestWithVersion,
} from '@preander/shared';

/**
 * Кабинет менеджера REST API (см. ТЗ §7).
 * Auth: JWT (логин/пароль из коллекции users) + опциональный whitelist IP.
 */

const JWT_TTL = '8h';

function signToken(login: string): string {
  return jwt.sign({ sub: login }, config.cabinet.jwtSecret, { expiresIn: JWT_TTL });
}

function verifyToken(token: string): { login: string } | null {
  try {
    const payload = jwt.verify(token, config.cabinet.jwtSecret) as { sub: string };
    return { login: payload.sub };
  } catch {
    return null;
  }
}

async function requireAuth(req: FastifyRequest, reply: FastifyReply) {
  const authHeader = req.headers.authorization;
  if (typeof authHeader !== 'string' || !authHeader.startsWith('Bearer ')) {
    reply.code(401).send({ error: 'Unauthorized' });
    return null;
  }
  const token = authHeader.slice(7);
  const user = verifyToken(token);
  if (!user) {
    reply.code(401).send({ error: 'Unauthorized' });
    return null;
  }

  const whitelist = config.cabinet.ipWhitelist;
  if (whitelist.length > 0) {
    const xff = req.headers['x-forwarded-for'];
    const ip = typeof xff === 'string' && xff ? xff.split(',')[0].trim() : req.ip;
    if (!whitelist.includes(ip)) {
      reply.code(403).send({ error: 'Forbidden' });
      return null;
    }
  }
  return user;
}

export async function registerCabinetRoutes(app: FastifyInstance): Promise<void> {
  /** Логин — выдаёт JWT. */
  app.post('/login', async (req, reply) => {
    const { login, password } = (req.body ?? {}) as { login?: string; password?: string };
    if (!login || !password) {
      return reply.code(400).send({ error: 'login and password required' });
    }
    const user = await collections.users().findOne({ login });
    if (!user) return reply.code(401).send({ error: 'Invalid credentials' });
    const ok = await bcrypt.compare(password, user.password_hash);
    if (!ok) return reply.code(401).send({ error: 'Invalid credentials' });
    return { token: signToken(login), roles: user.roles };
  });

  /** Список заявок с фильтрами (см. ТЗ §7). */
  app.get('/requests', async (req, reply) => {
    const user = await requireAuth(req, reply);
    if (!user) return;

    const q = req.query as {
      status?: string;
      dateFrom?: string;
      dateTo?: string;
      limit?: string;
      offset?: string;
      sort?: 'asc' | 'desc';
    };

    const filter: Record<string, unknown> = {};
    if (q.status) filter.status = q.status;
    if (q.dateFrom || q.dateTo) {
      const created: Record<string, Date> = {};
      if (q.dateFrom) created.$gte = new Date(q.dateFrom);
      if (q.dateTo) created.$lte = new Date(q.dateTo);
      filter.created_at = created;
    }

    const limit = Math.min(Number(q.limit ?? 50), 500);
    const offset = Number(q.offset ?? 0);
    const sortDir = q.sort === 'asc' ? 1 : -1;

    const [items, total] = await Promise.all([
      collections
        .requests()
        .find(filter, { projection: { container: 0 } })
        .sort({ created_at: sortDir })
        .skip(offset)
        .limit(limit)
        .toArray(),
      collections.requests().countDocuments(filter),
    ]);

    return { items, total, limit, offset };
  });

  /** Карточка заявки (полный документ). */
  app.get('/requests/:id', async (req, reply) => {
    const user = await requireAuth(req, reply);
    if (!user) return;
    const { id } = req.params as { id: string };
    if (!ObjectId.isValid(id)) return reply.code(400).send({ error: 'Invalid id' });
    const doc = await collections.requests().findOne({ _id: new ObjectId(id) });
    if (!doc) return reply.code(404).send({ error: 'Not found' });
    return doc;
  });

  /** Логи заявки из универсального журнала. */
  app.get('/requests/:id/logs', async (req, reply) => {
    const user = await requireAuth(req, reply);
    if (!user) return;
    const { id } = req.params as { id: string };
    if (!ObjectId.isValid(id)) return reply.code(400).send({ error: 'Invalid id' });
    const logs = await collections
      .logs()
      .find({ request_id: new ObjectId(id) })
      .sort({ created_at: 1 })
      .toArray();
    return { items: logs };
  });

  /**
   * Редактирование контейнера с оптимистичной блокировкой (см. ТЗ §7).
   * Конфликт версий -> 409.
   */
  app.put('/requests/:id', async (req, reply) => {
    const user = await requireAuth(req, reply);
    if (!user) return;
    const { id } = req.params as { id: string };
    if (!ObjectId.isValid(id)) return reply.code(400).send({ error: 'Invalid id' });

    const body = req.body as { version?: number; container?: Record<string, unknown> };
    if (typeof body.version !== 'number' || body.container == null) {
      return reply.code(400).send({ error: 'version and container required' });
    }

    const existing = await collections.requests().findOne({ _id: new ObjectId(id) });
    if (!existing) return reply.code(404).send({ error: 'Not found' });

    // registration_id — ключ идемпотентности, менять нельзя (§5).
    const newRegId = (body.container as { registration_id?: unknown }).registration_id;
    if (
      newRegId !== undefined &&
      newRegId !== existing.registration_id
    ) {
      return reply
        .code(422)
        .send({ error: 'registration_id is immutable' });
    }

    const res = await updateRequestWithVersion(id, body.version, {
      container: body.container,
    });
    if (res.conflict) {
      return reply.code(409).send({ error: 'Conflict', current: null });
    }
    return { ok: true, version: res.version };
  });

  /** Кнопка «Отправить в спутник» -> статус повторная подготовка (см. ТЗ §4). */
  app.post('/requests/:id/resend', async (req, reply) => {
    const user = await requireAuth(req, reply);
    if (!user) return;
    const { id } = req.params as { id: string };
    if (!ObjectId.isValid(id)) return reply.code(400).send({ error: 'Invalid id' });

    const doc = await collections.requests().findOne({ _id: new ObjectId(id) });
    if (!doc) return reply.code(404).send({ error: 'Not found' });
    if (!isResendable(doc.status)) {
      return reply
        .code(409)
        .send({ error: `Resend not allowed from status "${doc.status}"` });
    }

    await collections.requests().updateOne(
      { _id: new ObjectId(id) },
      {
        $set: {
          status: Status.REPREPARING,
          locked_by: null,
          locked_at: null,
          updated_at: new Date(),
        },
      },
    );
    return { ok: true, status: Status.REPREPARING };
  });
}
