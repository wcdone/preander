"""Prometheus-метрики сервиса.

Алерт-сигналы («рост очереди», «ошибки Спутника») — гейджи, пересчитываемые
из Mongo при каждом scrape /metrics. Счётчик приёма — in-process (API).
"""
from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest

from .db import get_db
from .statuses import ALL_STATUSES, CLAIMABLE_STATUSES, EXT_ALL_STATUSES, Status

INGEST_TOTAL = Counter(
    "preander_ingest_total",
    "Принято контейнеров от Регистрации",
    ["result"],  # created | duplicate
)

REQUESTS_BY_STATUS = Gauge(
    "preander_requests_by_status",
    "Заявок в каждом статусе",
    ["status"],
)

QUEUE_SIZE = Gauge(
    "preander_queue_size",
    "Заявок, ожидающих обработки воркером (claimable)",
)

# Статусы, означающие «Спутник отклонил/не принял» (для алерта).
SPUTNIK_ERROR_STATUSES = [
    Status.SPUTNIK_VALIDATION_ERROR,
    Status.SPUTNIK_TRANSFER_ERROR,
    Status.SPUTNIK_DUPLICATE,
]

SPUTNIK_ERRORS = Gauge(
    "preander_sputnik_error_total",
    "Заявок в статусах ошибок Спутника",
)

# ext-воркер: состояние импорта (из Mongo, пересчитывается на scrape).
EXT_TOTAL = Gauge(
    "preander_ext_total",
    "Импортированных ext-заявок в каждом статусе",
    ["status"],
)

EXT_PENDING_RANGES = Gauge(
    "preander_ext_pending_ranges",
    "Зависших (pending) id-диапазонов ext-воркера",
)


async def refresh_status_gauges() -> None:
    """Пересчитывает гейджи из Mongo (вызывается на каждый scrape /metrics)."""
    db = get_db()
    counts: dict[str, int] = {}
    async for doc in db["requests"].aggregate([
        {"$group": {"_id": "$status", "count": {"$sum": 1}}},
    ]):
        key = doc.get("_id")
        if isinstance(key, str):
            counts[key] = int(doc.get("count", 0))

    for status in ALL_STATUSES:
        REQUESTS_BY_STATUS.labels(status=status).set(counts.get(status, 0))

    QUEUE_SIZE.set(sum(counts.get(s, 0) for s in CLAIMABLE_STATUSES))
    SPUTNIK_ERRORS.set(sum(counts.get(s, 0) for s in SPUTNIK_ERROR_STATUSES))

    # ext-заявки по статусу (source="ext")
    ext_counts: dict[str, int] = {}
    async for doc in db["requests"].aggregate([
        {"$match": {"source": "ext"}},
        {"$group": {"_id": "$status", "count": {"$sum": 1}}},
    ]):
        key = doc.get("_id")
        if isinstance(key, str):
            ext_counts[key] = int(doc.get("count", 0))
    for status in EXT_ALL_STATUSES:
        EXT_TOTAL.labels(status=status).set(ext_counts.get(status, 0))

    # зависшие id-диапазоны (ext_state.pending)
    cursor_doc = await db["ext_state"].find_one({"_id": "cursor"})
    pending = cursor_doc.get("pending", []) if cursor_doc else []
    EXT_PENDING_RANGES.set(len(pending))


def render_metrics() -> bytes:
    return generate_latest()
