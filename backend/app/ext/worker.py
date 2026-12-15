"""Ext-воркер — импорт регистраций current_step=7 из внешней MySQL в Mongo.

Bulk-оркестрация: за один тик воркер атомарно забирает id-диапазон (claim_range),
выбирает все данные батча ~6 запросами (bulk-fetch), собирает контейнеры в памяти
и пишет их в Mongo (идемпотентный claim). Связанные данные группируются по
registration_id в памяти.
"""
from __future__ import annotations

import asyncio
import signal

from ..config import config
from ..db import close_db, connect_db, ensure_indexes
from ..logger import logger
from . import db as extdb
from . import repository as extrepo
from .container import build_container, determine_status

running = True


def shutdown() -> None:
    global running
    running = False


# ---- группировка bulk-строк по registration_id ----

def _latest_by(rows: list[dict], key: str) -> dict:
    """Последняя строка (макс. id) на ключ — для «latest per registration_id»."""
    out: dict = {}
    for r in rows:
        out[r[key]] = r
    return out


def _latest_field(rows: list[dict], key: str, field: str) -> dict:
    out: dict = {}
    for r in rows:
        out[r[key]] = r.get(field)
    return out


def _group_by(rows: list[dict], key: str) -> dict:
    out: dict = {}
    for r in rows:
        out.setdefault(r[key], []).append(r)
    return out


async def process_one(reg, visitor, params, agreements_text, files, http_logs, worker_id) -> bool:
    """Сборка контейнера из уже выбранных данных + claim + логи. True — ок."""
    try:
        container = build_container(reg, visitor, params, agreements_text, files)
        status_info = determine_status(http_logs)
        doc = {
            "container": container,
            "status": status_info["status"],
            "creditrequest_id": status_info["creditrequest_id"],
            "peopleMainId": status_info["peopleMainId"],
            "last_error": status_info["last_error"],
        }
        new_id = await extrepo.claim_ext(reg["id"], doc, worker_id)
        if new_id is None:
            return True  # уже обработан (другой воркер/ранее)
        await extrepo.update_ext(new_id, {"locked_by": None, "locked_at": None})
        new_log_ids = await extrepo.write_ext_logs(new_id, http_logs, [])
        if new_log_ids:
            await extrepo.update_ext(new_id, {"synced_log_ids": new_log_ids})
        logger.info("ext imported", reg_id=reg["id"], status=status_info["status"])
        return True
    except Exception as err:
        logger.error("ext process failed", reg_id=reg.get("id"), err=str(err))
        return False


async def tick() -> None:
    worker_id = config.ext.worker_id
    lo, hi = await extrepo.claim_range(config.ext.batch_size)

    regs = await extdb.fetch_registrations(lo, hi, config.ext.step_filter)
    if not regs:
        return

    ids = [r["id"] for r in regs]
    visitors = await extdb.fetch_visitors(ids)
    params = await extdb.fetch_params(ids)
    agreements = await extdb.fetch_agreements(ids)
    files = await extdb.fetch_files(ids)
    http_logs = await extdb.fetch_http_logs(ids)

    visitors_by = _latest_by(visitors, "registration_id")
    params_by = _latest_by(params, "registration_id")
    agreements_by = _latest_field(agreements, "registration_id", "agreements")
    files_by = _group_by(files, "registration_id")
    logs_by = _group_by(http_logs, "model_id")

    sem = asyncio.Semaphore(config.ext.concurrency)

    async def bounded(r) -> bool:
        async with sem:
            rid = r["id"]
            return await process_one(
                r,
                visitors_by.get(rid),
                params_by.get(rid),
                agreements_by.get(rid),
                files_by.get(rid, []),
                logs_by.get(rid, []),
                worker_id,
            )

    results = await asyncio.gather(*(bounded(r) for r in regs), return_exceptions=True)
    failed = sum(1 for x in results if isinstance(x, Exception) or x is False)
    logger.info("ext tick processed", range=(lo, hi), total=len(regs), failed=failed)


async def reconcile(worker_id: str) -> None:
    """Пересмотр промежуточных заявок: дочитываем http_logs, обновляем статус."""
    lease = config.ext.lease_timeout_ms
    processed = 0
    while True:
        doc = await extrepo.claim_reconcile(worker_id, lease)
        if doc is None:
            break
        req_id = doc["_id"]
        try:
            http_logs = await extdb.fetch_http_logs([doc["reg_id"]])
            status_info = determine_status(http_logs)

            synced = list(doc.get("synced_log_ids") or [])
            new_log_ids = await extrepo.write_ext_logs(req_id, http_logs, synced)

            patch = {
                "status": status_info["status"],
                "creditrequest_id": status_info["creditrequest_id"],
                "peopleMainId": status_info["peopleMainId"],
                "last_error": status_info["last_error"],
                "locked_by": None,
                "locked_at": None,
            }
            if new_log_ids:
                patch["synced_log_ids"] = synced + new_log_ids
            await extrepo.update_ext(req_id, patch)

            processed += 1
        except Exception as err:
            logger.error("ext reconcile failed", reg_id=doc.get("reg_id"), err=str(err))
            await extrepo.release_ext(req_id)

    if processed:
        logger.info("ext reconcile processed", processed=processed)


async def main() -> None:
    await connect_db()
    await ensure_indexes()
    await extrepo.ensure_indexes()
    await extrepo.ensure_cursor()
    await extdb.connect()

    logger.info(
        "Ext worker started",
        worker_id=config.ext.worker_id,
        concurrency=config.ext.concurrency,
    )

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, shutdown)

    last_reconcile = 0.0
    try:
        while running:
            try:
                await tick()
            except Exception as err:
                logger.error("ext tick error", err=str(err))

            now = loop.time()
            if (now - last_reconcile) * 1000 >= config.ext.reconcile_interval_ms:
                try:
                    await reconcile(config.ext.worker_id)
                except Exception as err:
                    logger.error("ext reconcile error", err=str(err))
                last_reconcile = now

            await asyncio.sleep(config.ext.poll_interval_ms / 1000)
    finally:
        await extdb.close()
        await close_db()


def run() -> None:
    asyncio.run(main())


if __name__ == "__main__":
    run()
