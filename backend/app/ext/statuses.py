"""Статусная модель импортированных (ext) заявок — паритет app/statuses.py."""
from __future__ import annotations


class ExtStatus:
    DRAFT = "Черновик"
    CREATED = "заявка создана ext"
    ENRICHED = "заявка обогащена ext"
    VALIDATION_ERROR = "ошибка валидации спутник ext"
    DUPLICATE = "дубль в спутнике ext"
    TRANSFER_ERROR = "ошибка передачи в спутник ext"
    STUCK = "внешняя система не завершила обработку ext"


# Промежуточные — reconcile периодически перечитывает http_logs.
INTERMEDIATE_STATUSES = [ExtStatus.DRAFT, ExtStatus.CREATED]

# Терминальные ошибки — добавляются в RESENDABLE_STATUSES основного пути.
TERMINAL_ERROR_STATUSES = [
    ExtStatus.VALIDATION_ERROR,
    ExtStatus.DUPLICATE,
    ExtStatus.TRANSFER_ERROR,
]

# Статусы, при которых стандартизуем адрес контейнера через Дадату.
STANDARDIZE_STATUSES = [*TERMINAL_ERROR_STATUSES, ExtStatus.STUCK]

# Все ext-статусы (для метрик/перебора).
ALL_STATUSES = [
    ExtStatus.DRAFT,
    ExtStatus.CREATED,
    ExtStatus.ENRICHED,
    ExtStatus.STUCK,
    *TERMINAL_ERROR_STATUSES,
]

# Алиасы для импорта в app/statuses.py.
EXT_ALL_STATUSES = ALL_STATUSES
EXT_TERMINAL_ERROR_STATUSES = TERMINAL_ERROR_STATUSES
