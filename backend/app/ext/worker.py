"""Ext-воркер — импорт регистраций current_step=7 из внешней MySQL в Mongo.

Двухфазный курсор (at-least-once):
  tick():  claim_range (атомарно берём диапазон + помечаем pending)
           → process_range (bulk-fetch + идемпотентный claim)
           → complete_range (убираем из pending, только при успехе)
  reap():  периодически перечитывает зависшие pending-диапазоны (упал воркер/ошибка).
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


def _latest_by(rows: list[dict], key: str) -> dict:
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
        logger.debug("ext imported", reg_id=reg["id"], status=status_info["status"])
        return True
    except Exception as err:
        logger.error("ext process failed", reg_id=reg.get("id"), err=str(err))
        return False


async def process_range(lo: int, hi: int, worker_id: str) -> bool:
    """Обрабатывает id-диапазон (lo, hi]. True — все заявки ок, False — есть неудачи."""
    regs = await extdb.fetch_registrations(lo, hi, config.ext.step_filter)
    if not regs:
        return True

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
    logger.info("ext range processed", range=(lo, hi), total=len(regs), failed=failed)
    return failed == 0


async def tick() -> None:
    worker_id = config.ext.worker_id
    lo, hi = await extrepo.claim_range(config.ext.batch_size, worker_id)
    logger.info("ext tick: claimed range", lo=lo, hi=hi)
    ok = await process_range(lo, hi, worker_id)
    if ok:
        await extrepo.complete_range(lo)
        logger.info("ext tick: range completed", lo=lo, hi=hi)
    else:
        logger.warn("ext tick: range left pending (reap перечитает)", lo=lo, hi=hi)


async def reap(worker_id: str) -> None:
    """Перечитывает зависшие (не завершённые) диапазоны — at-least-once."""
    for r in await extrepo.stale_ranges(config.ext.lease_timeout_ms):
        lo, hi = int(r["lo"]), int(r["hi"])
        logger.warn("ext reap: stale range", lo=lo, hi=hi, prev_worker=r.get("worker_id"))
        try:
            ok = await process_range(lo, hi, worker_id)
            if ok:
                await extrepo.complete_range(lo)
                logger.info("ext reap: range recovered", lo=lo, hi=hi)
        except Exception as err:
            logger.error("ext reap range failed", range=(lo, hi), err=str(err))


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

    last_maint = 0.0
    try:
        while running:
            try:
                await tick()
            except Exception as err:
                logger.error("ext tick error", err=str(err))

            now = loop.time()
            if (now - last_maint) * 1000 >= config.ext.reconcile_interval_ms:
                try:
                    await reconcile(config.ext.worker_id)
                except Exception as err:
                    logger.error("ext reconcile error", err=str(err))
                try:
                    await reap(config.ext.worker_id)
                except Exception as err:
                    logger.error("ext reap error", err=str(err))
                last_maint = now

            await asyncio.sleep(config.ext.poll_interval_ms / 1000)
    finally:
        logger.info("Ext worker stopped")
        await extdb.close()
        await close_db()


def run() -> None:
    asyncio.run(main())


if __name__ == "__main__":
    run()
