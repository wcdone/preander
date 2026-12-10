"""Конвейер обработки заявки (паритет с pipeline.ts)."""
from __future__ import annotations

import asyncio
import re
from typing import Any

from bson import ObjectId

from .config import config
from .db import get_db
from .gnivc import GnivcClient
from .logger import logger
from .repository import release_request, update_request, write_log
from .sputnik import SputnikClient
from .statuses import Status
from .transforms import TransformContext, run_transforms


def build_create_body(container: dict[str, Any]) -> dict[str, Any]:
    """create = container.main (анкета как есть)."""
    return container.get("main") or {}


def build_dbrain_body(container: dict[str, Any], create: dict[str, Any]) -> dict[str, Any]:
    """dbrain: reg_id + creditrequest_id/peoplemain_id из create + service_answer."""
    dbrain = container.get("dbrain") or {}
    service_answer = dbrain.get("service_answer") or {}
    return {
        "reg_id": container.get("reg_id"),
        "creditrequest_id": create.get("id"),
        "peoplemain_id": create.get("peopleMainId"),
        "service_answer": service_answer,
    }


def _is_http_2xx(code: int | None) -> bool:
    return code is not None and 200 <= code < 300


def extract_errors(body: Any) -> str | None:
    if not isinstance(body, dict):
        return None
    errors = body.get("errors")
    if not isinstance(errors, list):
        return None
    texts = [
        e.get("errortext")
        for e in errors
        if isinstance(e, dict) and e.get("errortext")
    ]
    return "; ".join(texts) if texts else None


def is_duplicate_error(body: Any) -> bool:
    text = extract_errors(body)
    if not text:
        return False
    return bool(re.search(r"уже существует|существует", text, re.IGNORECASE))


def _status_zero(body: Any) -> bool:
    """Спутник вернул бизнес-ошибку (status == 0; число или строка)."""
    if not isinstance(body, dict):
        return False
    s = body.get("status")
    return s == 0 or s == "0"


async def process_request(request_id: ObjectId) -> None:
    """Обработка одной заявки после claim. Lease освобождается в finally."""
    col = get_db()["requests"]
    doc = await col.find_one({"_id": request_id})
    if doc is None:
        return  # удалена

    await col.update_one({"_id": request_id}, {"$inc": {"attempt": 1}})

    async def log_sink(entry: dict[str, Any]) -> None:
        await write_log({**entry, "request_id": request_id})

    sputnik = SputnikClient(log_sink)
    gnivc = GnivcClient(log_sink)
    ctx = TransformContext(gnivc=gnivc, log_sink=log_sink)

    try:
        # ---- Этап 1: трансформация ----
        await update_request(request_id, {"status": Status.TRANSFORMING})

        container: dict[str, Any] = doc.get("container") or {}
        transform_ok = False
        for attempt in range(1, config.worker.transform_max_attempts + 1):
            res = await run_transforms(container, attempt, ctx)
            container = res["container"]
            if res["ok"]:
                transform_ok = True
                await update_request(request_id, {
                    "status": Status.SENDING,
                    "container": container,
                    "transformation": res["steps"],
                })
                break
            await update_request(request_id, {"transformation": res["steps"]})

        if not transform_ok:
            await update_request(request_id, {"status": Status.TRANSFORM_ERROR})
            return

        # ---- Идемпотентность частичного успеха (ТЗ §4) ----
        fresh = await col.find_one({"_id": request_id})
        if (
            fresh is not None
            and fresh.get("creditrequest_id") is not None
            and fresh.get("peopleMainId") is not None
        ):
            await do_dbrain(request_id, container, {
                "id": fresh["creditrequest_id"],
                "peopleMainId": fresh["peopleMainId"],
            })
            return

        # ---- Этап 2: create ----
        create_body = build_create_body(container)
        await update_request(request_id, {"status": Status.SENDING})

        create_response: dict[str, Any] | None = None
        for attempt in range(1, config.worker.send_max_attempts + 1):
            http = await sputnik.post("/api/rest/request/create", create_body, "create")
            body = http["body"] if isinstance(http["body"], dict) else None

            if _is_http_2xx(http["http_code"]):
                create_response = body
                break

            # Бизнес-ответ status:0 может прийти и с HTTP 4xx (напр. 400 «уже существует») —
            # это терминально, ретраить бессмысленно.
            if _status_zero(body):
                create_response = body
                break

            if attempt < config.worker.send_max_attempts:
                await asyncio.sleep(config.worker.retry_delay_ms / 1000)

        if create_response is None:
            await update_request(request_id, {"status": Status.SPUTNIK_TRANSFER_ERROR})
            return

        if _status_zero(create_response):
            duplicate = is_duplicate_error(create_response)
            await update_request(request_id, {
                "status": Status.SPUTNIK_DUPLICATE if duplicate else Status.SPUTNIK_VALIDATION_ERROR,
                "creditrequest_id": None,
                "peopleMainId": None,
                "last_error": extract_errors(create_response),
            })
            return

        # status:1 — успех create.
        await update_request(request_id, {
            "status": Status.CREATED,
            "creditrequest_id": create_response.get("id"),
            "peopleMainId": create_response.get("peopleMainId"),
            "last_error": None,
        })

        # ---- Этап 3: dbrain ----
        await do_dbrain(request_id, container, {
            "id": create_response.get("id"),
            "peopleMainId": create_response.get("peopleMainId"),
        })
    except Exception as err:
        logger.error("process_request unexpected error", request_id=str(request_id), err=str(err))
        await update_request(request_id, {"status": Status.PREPARE_ERROR})
    finally:
        await release_request(request_id)


async def do_dbrain(
    request_id: ObjectId,
    container: dict[str, Any],
    create: dict[str, Any],
) -> None:
    async def log_sink(entry: dict[str, Any]) -> None:
        await write_log({**entry, "request_id": request_id})

    sputnik = SputnikClient(log_sink)
    body = build_dbrain_body(container, {
        "status": 1,
        "id": create.get("id"),
        "peopleMainId": create.get("peopleMainId"),
    })

    response: dict[str, Any] | None = None
    for attempt in range(1, config.worker.send_max_attempts + 1):
        http = await sputnik.post("/api/rest/dbrain/request", body, "dbrain")
        if _is_http_2xx(http["http_code"]):
            response = http["body"] if isinstance(http["body"], dict) else None
            break
        if attempt < config.worker.send_max_attempts:
            await asyncio.sleep(config.worker.retry_delay_ms / 1000)

    if response is None:
        await update_request(request_id, {"status": Status.SPUTNIK_TRANSFER_ERROR})
        return
    if response.get("status") == 0:
        await update_request(request_id, {
            "status": Status.SPUTNIK_VALIDATION_ERROR,
            "last_error": extract_errors(response),
        })
        return
    await update_request(request_id, {"status": Status.ENRICHED, "last_error": None})
