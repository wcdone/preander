"""Mongo-репозиторий ext-воркера: idempotent claim, курсор, reconcile, логи."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument

from ..config import config
from ..db import get_db
from ..repository import write_log
from .statuses import INTERMEDIATE_STATUSES


def _now() -> datetime:
    """Naive UTC (pymongo хранит BSON date как UTC)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _parse(v: Any) -> Any:
    if v is None or v == "":
        return None
    try:
        return json.loads(v)
    except (json.JSONDecodeError, TypeError):
        return v


def _http_code(status: Any) -> int | None:
    if status is None:
        return None
    m = re.findall(r"\d+", str(status))
    return int(m[-1]) if m else None


async def ensure_indexes() -> None:
    db = get_db()
    # фильтр reconcile: source + статус + lease
    await db["requests"].create_index([("source", 1), ("status", 1), ("locked_at", 1)])
    # курсор — один документ {_id:"cursor"}; отдельный индекс не нужен


async def ensure_cursor() -> None:
    """Инициализирует курсор от EXT_SYNC_FROM (если ещё нет)."""
    await get_db()["ext_state"].update_one(
        {"_id": "cursor"},
        {"$setOnInsert": {"last_id": config.ext.sync_from}},
        upsert=True,
    )


async def claim_range(batch: int) -> tuple[int, int]:
    """Атомарно забирает id-диапазон (lo, hi]. Диапазоны воркеров не пересекаются.

    Курсор двигается EAGERLY (до обработки): если воркер упадёт посреди диапазона,
    остаток сам не перечитается — восстановление через сброс EXT_SYNC_FROM и рестарт
    (идемпотентный claim не даст дублей). Вызывать после ensure_cursor().
    """
    doc = await get_db()["ext_state"].find_one_and_update(
        {"_id": "cursor"},
        {"$inc": {"last_id": batch}},
        return_document=ReturnDocument.BEFORE,
    )
    prev = int(doc["last_id"])
    return prev, prev + batch


async def claim_ext(reg_id: int, doc: dict, worker_id: str) -> ObjectId | None:
    """Идемпотентный claim: upsert по reg_id. Победитель получает _id, остальные — None."""
    col = get_db()["requests"]
    now = _now()
    result = await col.update_one(
        {"reg_id": reg_id},
        {
            "$setOnInsert": {
                **doc,
                "reg_id": reg_id,
                "source": "ext",
                "locked_by": worker_id,
                "locked_at": now,
                "attempt": 0,
                "version": 0,
                "synced_log_ids": [],
                "created_at": now,
                "updated_at": now,
            }
        },
        upsert=True,
    )
    return result.upserted_id


async def update_ext(request_id: ObjectId, patch: dict) -> None:
    await get_db()["requests"].update_one(
        {"_id": request_id}, {"$set": {**patch, "updated_at": _now()}}
    )


async def release_ext(request_id: ObjectId) -> None:
    await get_db()["requests"].update_one(
        {"_id": request_id},
        {"$set": {"locked_by": None, "locked_at": None, "updated_at": _now()}},
    )


async def claim_reconcile(worker_id: str, lease_timeout_ms: int) -> dict | None:
    """Атомарно берёт промежуточный ext-док для повторной сверки (lease)."""
    col = get_db()["requests"]
    now = _now()
    cutoff = now - timedelta(milliseconds=lease_timeout_ms)
    return await col.find_one_and_update(
        {
            "source": "ext",
            "status": {"$in": INTERMEDIATE_STATUSES},
            "$or": [{"locked_at": None}, {"locked_at": {"$lt": cutoff}}],
        },
        {
            "$set": {
                "locked_by": worker_id,
                "locked_at": now,
                "updated_at": now,
            }
        },
        sort=[("created_at", 1)],
        return_document=ReturnDocument.AFTER,
    )


async def write_ext_logs(
    request_id: ObjectId, http_logs: list[dict], synced: list[int]
) -> list[int]:
    """Пишет обмен create/dbrain в logs, идемпотентно по synced_log_ids.

    Возвращает список новых http_log id (для записи в synced_log_ids).
    """
    existing = set(synced or [])
    new_ids: list[int] = []
    for l in http_logs:
        lid = l.get("id")
        if lid is None or lid in existing:
            continue
        url = str(l.get("url") or "")
        step = "create" if url.endswith("/api/rest/request/create") else "dbrain"
        base = {
            "system": "ext",
            "step": step,
            "method": l.get("method") or "POST",
            "url": url,
        }
        code = _http_code(l.get("status"))
        await write_log({
            **base,
            "direction": "request",
            "body": _parse(l.get("body")),
            "http_code": code,
        })
        await write_log({
            **base,
            "direction": "response",
            "body": _parse(l.get("body_response")),
            "http_code": code,
        })
        new_ids.append(lid)
    return new_ids
