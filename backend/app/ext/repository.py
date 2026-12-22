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
from ..repository import audit_created, write_log
from .statuses import ExtStatus, INTERMEDIATE_STATUSES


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
    # фильтр reconcile: source + статус + next_rescan_at + lease
    await db["requests"].create_index(
        [("source", 1), ("status", 1), ("next_rescan_at", 1), ("locked_at", 1)]
    )
    # курсор — один документ {_id:"cursor"}; отдельный индекс не нужен


def _parse_ts(v: Any) -> datetime:
    """Приводит значение курсора к naive UTC datetime (pymongo хранит naive UTC)."""
    if isinstance(v, datetime):
        if v.tzinfo is not None:
            return v.astimezone(timezone.utc).replace(tzinfo=None)
        return v
    if isinstance(v, str):
        v = v.strip()
        if v:
            try:
                dt = datetime.fromisoformat(v)
            except ValueError:
                return datetime(1970, 1, 1)
            if dt.tzinfo is not None:
                return dt.astimezone(timezone.utc).replace(tzinfo=None)
            return dt
    return datetime(1970, 1, 1)


async def ensure_cursor() -> None:
    """Инициализирует time-курсор от EXT_SYNC_FROM_TS (если ещё нет)."""
    await get_db()["ext_state"].update_one(
        {"_id": "cursor"},
        {"$setOnInsert": {"last_ts": _parse_ts(config.ext.sync_from_ts), "last_id": 0}},
        upsert=True,
    )


async def get_cursor() -> tuple[datetime, int]:
    """Текущий водяной знак (updated_at, id) — последняя обработанная точка."""
    doc = await get_db()["ext_state"].find_one({"_id": "cursor"})
    if doc is None:
        return _parse_ts(config.ext.sync_from_ts), 0
    return _parse_ts(doc.get("last_ts")), int(doc.get("last_id", 0) or 0)


async def advance_cursor(last_ts: datetime, last_id: int) -> None:
    """Двигает курсор до (updated_at, id) из пачки. Один писатель (ext-worker)."""
    await get_db()["ext_state"].update_one(
        {"_id": "cursor"},
        {"$set": {"last_ts": last_ts, "last_id": last_id}},
        upsert=True,
    )


async def claim_ext(reg_id: int, doc: dict, worker_id: str) -> ObjectId:
    """Идемпотентный upsert по reg_id. Возвращает _id (новый или существующий)."""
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
    if result.upserted_id is not None:
        await audit_created(result.upserted_id, ExtStatus.DRAFT)
        return result.upserted_id
    found = await col.find_one({"reg_id": reg_id}, {"_id": 1})
    if found is None:
        raise RuntimeError(f"claim_ext: документ для reg_id={reg_id} не найден")
    return found["_id"]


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
            "$and": [
                {"$or": [{"next_rescan_at": None}, {"next_rescan_at": {"$lte": now}}]},
                {"$or": [{"locked_at": None}, {"locked_at": {"$lt": cutoff}}]},
            ],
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
            "request_id": request_id,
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
