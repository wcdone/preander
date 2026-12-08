import type { ObjectId } from 'mongodb';
import type { Status } from './status.js';

/**
 * Контейнер — исходный JSON от Регистрации.
 * Реальная схема (подтверждена примером):
 *   { reg_id: number, main: {…анкета…}, dbrain: { service_answer: {…} } }
 * `main` → тело create, `dbrain.service_answer` → тело dbrain.
 */
export interface Container {
  reg_id: number;
  main: Record<string, unknown>;
  dbrain?: { service_answer?: unknown } | null;
  schema_version?: string;
  [key: string]: unknown;
}

/** Шаг трансформации (см. ТЗ §3, поле transformation). */
export interface TransformStep {
  name: string;
  status: 'ok' | 'error';
  error?: string | null;
  executed_at?: string | null;
  attempt: number;
  duration_ms?: number | null;
}

/** Документ коллекции `requests`. */
export interface RequestDoc {
  _id: ObjectId;
  reg_id: number;
  container: Container;
  schema_version: string | null;
  status: Status;
  creditrequest_id: number | null;
  peopleMainId: number | null;
  last_error: string | null;
  locked_by: string | null;
  locked_at: Date | null;
  attempt: number;
  version: number;
  transformation: TransformStep[];
  created_at: Date;
  updated_at: Date;
}

/** Направление обмена для журнала. */
export type LogDirection = 'request' | 'response';
export type LogSystem = 'sputnik' | 'registration' | 'internal';

/** Документ коллекции `logs`. */
export interface LogDoc {
  _id: ObjectId;
  request_id: ObjectId | null;
  system: LogSystem;
  step: string;
  direction: LogDirection;
  method: string;
  url: string;
  headers: Record<string, unknown>;
  body: unknown;
  http_code: number | null;
  created_at: Date;
}

/** Документ коллекции `users`. */
export interface UserDoc {
  _id: ObjectId;
  login: string;
  password_hash: string;
  roles: string[];
  created_at: Date;
}

/** Ответ приёма (ТЗ §5). */
export interface IngestResponse {
  status: 'accepted';
  request_id: string;
  duplicate: boolean;
}
