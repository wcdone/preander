"""Статусная модель заявки (паритет со status.ts). Значения — строки в Mongo."""
from __future__ import annotations

from .ext.statuses import EXT_ALL_STATUSES, EXT_TERMINAL_ERROR_STATUSES


class Status:
    NEW = "новая"
    PREPARING = "подготовка"
    TRANSFORMING = "трансформация"
    TRANSFORM_ERROR = "ошибка трансформации"
    PREPARE_ERROR = "ошибка подготовки"
    SENDING = "отправка"
    CREATED = "заявка создана"
    ENRICHED = "заявка обогащена"
    SPUTNIK_VALIDATION_ERROR = "ошибка валидации спутник"
    SPUTNIK_TRANSFER_ERROR = "ошибка передачи в спутник"
    SPUTNIK_DUPLICATE = "дубль в спутнике"
    REPREPARING = "повторная подготовка"


# Статусы, из которых воркер берёт заявку в работу (claim).
CLAIMABLE_STATUSES = [Status.NEW, Status.REPREPARING]

# Статусы «в работе», перехват только по истечении lease.
RECLAIMABLE_STATUSES = [Status.PREPARING, Status.TRANSFORMING, Status.SENDING]

# Статусы, из которых доступна кнопка «Отправить в спутник».
RESENDABLE_STATUSES = [
    Status.PREPARE_ERROR,
    Status.TRANSFORM_ERROR,
    Status.SPUTNIK_VALIDATION_ERROR,
    Status.SPUTNIK_TRANSFER_ERROR,
    *EXT_TERMINAL_ERROR_STATUSES,
]

# Терминальные статусы ошибок (не требуют дальнейшей обработки).
TERMINAL_ERROR_STATUSES = [
    Status.TRANSFORM_ERROR,
    Status.PREPARE_ERROR,
    Status.SPUTNIK_VALIDATION_ERROR,
    Status.SPUTNIK_TRANSFER_ERROR,
]

# Статусы, из которых разрешён ручной сброс зависшей заявки (кабинет, reset).
RESETTABLE_STATUSES = [Status.PREPARING, Status.TRANSFORMING, Status.SENDING]

# Все статусы-кандидаты для массового сброса (scripts/resend_stuck.py):
# терминальные ошибки + зависшие «в работе» (по истечении lease).
RESEND_STUCK_STATUSES = TERMINAL_ERROR_STATUSES + RESETTABLE_STATUSES


def is_resendable(status: str) -> bool:
    return status in RESENDABLE_STATUSES


def is_resettable(status: str) -> bool:
    return status in RESETTABLE_STATUSES


# Все статусы (для перебора/метрик).
ALL_STATUSES = [
    Status.NEW,
    Status.PREPARING,
    Status.TRANSFORMING,
    Status.TRANSFORM_ERROR,
    Status.PREPARE_ERROR,
    Status.SENDING,
    Status.CREATED,
    Status.ENRICHED,
    Status.SPUTNIK_VALIDATION_ERROR,
    Status.SPUTNIK_TRANSFER_ERROR,
    Status.SPUTNIK_DUPLICATE,
    Status.REPREPARING,
    *EXT_ALL_STATUSES,
]
