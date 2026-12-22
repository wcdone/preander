/**
 * Типы REST API кабинета менеджера (см. ТЗ §12).
 * Значения дат приходят из JSON как ISO-строки.
 */

/** Статусная модель заявки (русские строки). */
export type RequestStatus =
  | 'новая'
  | 'подготовка'
  | 'трансформация'
  | 'ошибка трансформации'
  | 'ошибка подготовки'
  | 'отправка'
  | 'заявка создана'
  | 'заявка обогащена'
  | 'ошибка валидации спутник'
  | 'ошибка передачи в спутник'
  | 'дубль в спутнике'
  | 'повторная подготовка'
  | 'Черновик'
  | 'заявка создана ext'
  | 'заявка обогащена ext'
  | 'ошибка валидации спутник ext'
  | 'дубль в спутнике ext'
  | 'ошибка передачи в спутник ext'
  | 'внешняя система не завершила обработку ext';

/** Статусы основного пути (воркер). */
export const MAIN_STATUSES: RequestStatus[] = [
  'новая',
  'подготовка',
  'трансформация',
  'ошибка трансформации',
  'ошибка подготовки',
  'отправка',
  'заявка создана',
  'заявка обогащена',
  'ошибка валидации спутник',
  'ошибка передачи в спутник',
  'дубль в спутнике',
  'повторная подготовка',
];

/** Статусы ext-воркера (импорт из внешней БД). */
export const EXT_STATUSES: RequestStatus[] = [
  'Черновик',
  'заявка создана ext',
  'заявка обогащена ext',
  'ошибка валидации спутник ext',
  'дубль в спутнике ext',
  'ошибка передачи в спутник ext',
  'внешняя система не завершила обработку ext',
];

/** Все статусы (для фильтра). */
export const ALL_STATUSES: RequestStatus[] = [...MAIN_STATUSES, ...EXT_STATUSES];

/** Статусы, из которых доступна кнопка «Отправить в спутник». */
export const RESENDABLE_STATUSES: RequestStatus[] = [
  'ошибка подготовки',
  'ошибка трансформации',
  'ошибка валидации спутник',
  'ошибка передачи в спутник',
  'ошибка валидации спутник ext',
  'дубль в спутнике ext',
  'ошибка передачи в спутник ext',
];

export function isResendable(status: string): boolean {
  return (RESENDABLE_STATUSES as string[]).includes(status);
}

/** Статусы, в которых заявку можно редактировать (отправка не прошла). */
export const EDITABLE_STATUSES: RequestStatus[] = [
  'ошибка подготовки',
  'ошибка трансформации',
  'ошибка валидации спутник',
  'ошибка передачи в спутник',
  'ошибка валидации спутник ext',
  'ошибка передачи в спутник ext',
];

export function isEditable(status: string): boolean {
  return (EDITABLE_STATUSES as string[]).includes(status);
}

/** Статусы, из которых доступна кнопка «Сбросить». */
export const RESETTABLE_STATUSES: RequestStatus[] = [
  'подготовка',
  'трансформация',
  'отправка',
];

export function isResettable(status: string): boolean {
  return (RESETTABLE_STATUSES as string[]).includes(status);
}

/** Статусы, при которых заявка считается ошибочной (показываем блок «Ошибка»). */
export const ERROR_STATUSES: RequestStatus[] = [
  'ошибка трансформации',
  'ошибка подготовки',
  'ошибка валидации спутник',
  'ошибка передачи в спутник',
  'дубль в спутнике',
  'ошибка валидации спутник ext',
  'дубль в спутнике ext',
  'ошибка передачи в спутник ext',
  'внешняя система не завершила обработку ext',
];

export function isErrorStatus(status: string): boolean {
  return (ERROR_STATUSES as string[]).includes(status);
}

/** Шаг трансформации. */
export interface TransformStep {
  name: string;
  status: 'ok' | 'error';
  error?: string | null;
  executed_at?: string | null;
  attempt: number;
  duration_ms?: number | null;
}

/** Контейнер — исходный JSON от Регистрации (реальная схема). */
export interface Container {
  reg_id: number;
  main: Record<string, unknown>;
  dbrain?: { service_answer?: unknown } | null;
  schema_version?: string | null;
  [key: string]: unknown;
}

/** Полный документ заявки. */
export interface RequestDoc {
  _id: string;
  reg_id: number;
  container: Container;
  schema_version: string | null;
  status: RequestStatus;
  creditrequest_id: number | null;
  peopleMainId: number | null;
  locked_by: string | null;
  locked_at: string | null;
  attempt: number;
  version: number;
  transformation: TransformStep[];
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

/** Строка в списке заявок. */
export interface RequestListItem {
  _id: string;
  reg_id: number;
  status: RequestStatus;
  created_at: string;
  creditrequest_id: number | null;
}

/** Ответ GET /requests. */
export interface RequestsListResponse {
  items: RequestListItem[];
  total: number;
  limit: number;
  offset: number;
}

/** Запись лога обмена. */
export interface LogItem {
  _id: string;
  request_id: string | null;
  system: string;
  step: string;
  direction: string;
  method: string;
  url: string;
  headers: Record<string, unknown>;
  body: unknown;
  http_code: number | null;
  created_at: string;
}

/** Запись журнала действий. */
export interface AuditItem {
  _id: string;
  request_id: string | null;
  actor: string;
  action: 'created' | 'status_changed' | 'container_updated';
  from_status: string | null;
  to_status: string | null;
  version: number | null;
  created_at: string;
}

/** Ответ GET /requests/:id/audit. */
export interface AuditResponse {
  items: AuditItem[];
}

/** Ответ GET /requests/:id/logs. */
export interface LogsResponse {
  items: LogItem[];
}

/** Ответ POST /login. */
export interface LoginResponse {
  token: string;
  roles: string[];
}

/** Ответ PUT /requests/:id. */
export interface UpdateContainerResponse {
  ok: boolean;
  version: number;
}

/** Ответ POST /requests/:id/resend. */
export interface ResendResponse {
  ok: boolean;
  status: string;
}

/** Параметры списка заявок. */
export interface ListParams {
  statuses?: string[];
  dateFrom?: string;
  dateTo?: string;
  limit?: number;
  offset?: number;
  sort?: 'asc' | 'desc';
  sortBy?: string;
}

/** Ответ POST /requests/:id/reset. */
export interface ResetResponse {
  ok: boolean;
  status: string;
}

/** Пользователь кабинета. */
export interface User {
  login: string;
  roles: string[];
  disabled: boolean;
  disabled_at: string | null;
  created_at: string;
}

/** Ответ GET /users. */
export interface UsersResponse {
  items: User[];
}

/** Ответ POST /users, PUT /users/:login, POST /users/:login/(disable|enable). */
export interface UpdateUserResponse {
  ok: boolean;
}

/** Подсказка адреса (suggest/address). */
export interface DadataSuggestion {
  value: string;
  unrestricted_value?: string;
  data: Record<string, unknown>;
}

/** Ответ GET /dadata/suggest. */
export interface DadataSuggestResponse {
  suggestions: DadataSuggestion[];
}

/** Ответ POST /dadata/clean. */
export interface DadataCleanResponse {
  address: Record<string, unknown>;
  errors: string[];
}
