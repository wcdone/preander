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
        {"$setOnInsert": {"last_id": config.ext.sync_from, "pending": []}},
        upsert=True,
    )


async def claim_range(batch: int, worker_id: str) -> tuple[int, int]:
    """Атомарно забирает id-диапазон (lo, hi] и помечает его pending.

    Двухфазный курсор (at-least-once): диапазон остаётся в ext_state.pending до
    complete_range(). Упал воркер/ошибка — репер перечитает зависший диапазон.
    Атомарно: $inc курсора и $push в pending — одна pipeline-update.
    """
    doc = await get_db()["ext_state"].find_one_and_update(
        {"_id": "cursor"},
        [
            {
                "$set": {
                    "pending": {
                        "$concatArrays": [
                            {"$ifNull": ["$pending", []]},
                            [{
                                "lo": "$last_id",
                                "hi": {"$add": ["$last_id", batch]},
                                "worker_id": worker_id,
                                "claimed_at": _now(),
                            }],
                        ],
                    },
                    "last_id": {"$add": ["$last_id", batch]},
                }
            }
        ],
        return_document=ReturnDocument.BEFORE,
    )
    lo = int(doc["last_id"])
    return lo, lo + batch


async def complete_range(lo: int) -> None:
    """Помечает диапазон обработанным (убирает из pending)."""
    await get_db()["ext_state"].update_one(
        {"_id": "cursor"},
        {"$pull": {"pending": {"lo": lo}}},
    )


async def stale_ranges(lease_ms: int) -> list[dict]:
    """Зависшие (не завершённые дольше lease) диапазоны — для перечитывания репером."""
    doc = await get_db()["ext_state"].find_one({"_id": "cursor"})
    if doc is None:
        return []
    cutoff = _now() - timedelta(milliseconds=lease_ms)
    return [r for r in doc.get("pending", []) if r.get("claimed_at") < cutoff]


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
