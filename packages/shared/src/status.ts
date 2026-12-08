/**
 * Статусная модель заявки (см. ТЗ §4).
 * Значения хранятся в Mongo как строки.
 */
export const Status = {
  NEW: 'новая',
  PREPARING: 'подготовка',
  TRANSFORMING: 'трансформация',
  TRANSFORM_ERROR: 'ошибка трансформации',
  PREPARE_ERROR: 'ошибка подготовки',
  SENDING: 'отправка',
  CREATED: 'заявка создана',
  ENRICHED: 'заявка обогащена',
  SPUTNIK_VALIDATION_ERROR: 'ошибка валидации спутник',
  SPUTNIK_TRANSFER_ERROR: 'ошибка передачи в спутник',
  SPUTNIK_DUPLICATE: 'дубль в спутнике',
  REPREPARING: 'повторная подготовка',
} as const;

export type Status = (typeof Status)[keyof typeof Status];

/** Статусы, из которых воркер берёт заявку в работу (claim). */
export const CLAIMABLE_STATUSES: Status[] = [Status.NEW, Status.REPREPARING];

/**
 * Статусы «в работе», из которых заявку можно перехватить (reclaim)
 * только по истечении lease — если воркер упал после claim.
 */
export const RECLAIMABLE_STATUSES: Status[] = [
  Status.PREPARING,
  Status.TRANSFORMING,
  Status.SENDING,
];

/** Статусы, из которых доступна кнопка «Отправить в спутник». */
export const RESENDABLE_STATUSES: Status[] = [
  Status.PREPARE_ERROR,
  Status.TRANSFORM_ERROR,
  Status.SPUTNIK_VALIDATION_ERROR,
  Status.SPUTNIK_TRANSFER_ERROR,
];

/** Терминальные статусы ошибок (не требуют дальнейшей обработки). */
export const TERMINAL_ERROR_STATUSES: Status[] = [
  Status.TRANSFORM_ERROR,
  Status.PREPARE_ERROR,
  Status.SPUTNIK_VALIDATION_ERROR,
  Status.SPUTNIK_TRANSFER_ERROR,
];

export function isResendable(status: string): boolean {
  return (RESENDABLE_STATUSES as string[]).includes(status);
}
