import type { ObjectId } from 'mongodb';
import type { Status } from './status.js';

/**
 * Контейнер — исходный JSON от Регистрации.
 * Полная схема не определена (TODO §12.1), поэтому тип открытый.
 * Известны обязательные поля: registration_id, schema_version.
 */
export interface Container {
  registration_id: string;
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
  registration_id: string;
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
