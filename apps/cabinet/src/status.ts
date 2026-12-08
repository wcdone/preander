import type { RequestStatus } from './types';

/** CSS-класс бейджа для статуса (нейтральная палитра). */
export function statusClass(status: string): string {
  switch (status) {
    case 'заявка создана':
    case 'заявка обогащена':
      return 'status-ok';
    case 'ошибка трансформации':
    case 'ошибка подготовки':
    case 'ошибка валидации спутник':
    case 'ошибка передачи в спутник':
    case 'дубль в спутнике':
      return 'status-error';
    case 'подготовка':
    case 'трансформация':
    case 'отправка':
    case 'повторная подготовка':
      return 'status-pending';
    default:
      return 'status-neutral';
  }
}

/** Статусы с приоритетом для сортировки/вывода (не используются в API). */
export const STATUS_ORDER: RequestStatus[] = [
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
