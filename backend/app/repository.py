"""Репозиторий MongoDB (паритет с repository.ts)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument

from .db import get_db
from .statuses import CLAIMABLE_STATUSES, RECLAIMABLE_STATUSES, Status


def _now() -> datetime:
    """Naive UTC (pymongo хранит BSON date как UTC)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def ingest_container(container: dict[str, Any]) -> dict:
    """Идемпотентный приём (ТЗ §5): upsert + $setOnInsert по reg_id."""
    col = get_db()["requests"]
    reg_id = container["reg_id"]
    now = _now()

    result = await col.update_one(
        {"reg_id": reg_id},
        {
            "$setOnInsert": {
                "reg_id": reg_id,
                "container": container,
                "schema_version": container.get("schema_version"),
                "status": Status.NEW,
                "creditrequest_id": None,
                "peopleMainId": None,
                "last_error": None,
                "locked_by": None,
                "locked_at": None,
                "attempt": 0,
                "version": 0,
                "transformation": [],
                "created_at": now,
                "updated_at": now,
            }
        },
        upsert=True,
    )

    created = result.upserted_id is not None
    doc = await col.find_one({"reg_id": reg_id})
    if doc is None:
        raise RuntimeError("ingest failed: no document")
    return {"created": created, "request_id": str(doc["_id"])}


async def claim_request(worker_id: str, lease_timeout_ms: int) -> dict | None:
    """Атомарный claim заявки воркером (ТЗ §6)."""
    col = get_db()["requests"]
    now = _now()
    cutoff = now - timedelta(milliseconds=lease_timeout_ms)

    return await col.find_one_and_update(
        {
            "$or": [
                {
                    "status": {"$in": CLAIMABLE_STATUSES},
                    "$or": [{"locked_at": None}, {"locked_at": {"$lt": cutoff}}],
                },
                {
                    "status": {"$in": RECLAIMABLE_STATUSES},
                    "locked_at": {"$lt": cutoff},
                },
            ]
        },
        {
            "$set": {
                "locked_by": worker_id,
                "locked_at": now,
                "status": Status.PREPARING,
                "updated_at": now,
            }
        },
        sort=[("created_at", 1)],
        return_document=ReturnDocument.AFTER,
    )


async def release_request(request_id: ObjectId) -> None:
    await get_db()["requests"].update_one(
        {"_id": request_id},
        {"$set": {"locked_by": None, "locked_at": None, "updated_at": _now()}},
    )


async def update_request(request_id: ObjectId, patch: dict[str, Any]) -> None:
    await get_db()["requests"].update_one(
        {"_id": request_id},
        {"$set": {**patch, "updated_at": _now()}},
    )


async def update_request_with_version(
    request_id: str, expected_version: int, patch: dict[str, Any]
) -> dict:
    """Оптимистичная блокировка (ТЗ §7). Конфликт версий → conflict=True."""
    col = get_db()["requests"]
    res = await col.find_one_and_update(
        {"_id": ObjectId(request_id), "version": expected_version},
        {"$set": {**patch, "version": expected_version + 1, "updated_at": _now()}},
        return_document=ReturnDocument.AFTER,
    )
    if res is None:
        return {"ok": False, "conflict": True, "version": expected_version}
    return {"ok": True, "conflict": False, "version": expected_version + 1}


async def write_log(entry: dict[str, Any]) -> None:
    await get_db()["logs"].insert_one({**entry, "created_at": _now()})


async def cleanup_old_requests(retention_days: int) -> dict:
    """Удаляет заявки старше retention_days (и их логи). Возвращает счётчик."""
    if retention_days <= 0:
        return {"deleted_requests": 0}
    requests = get_db()["requests"]
    logs = get_db()["logs"]
    cutoff = _now() - timedelta(days=retention_days)

    old = await requests.find({"created_at": {"$lt": cutoff}}, {"_id": 1}).to_list(None)
    ids = [d["_id"] for d in old]

    if ids:
        await logs.delete_many({"request_id": {"$in": ids}})
        res = await requests.delete_many({"_id": {"$in": ids}})
        return {"deleted_requests": res.deleted_count}
    return {"deleted_requests": 0}
