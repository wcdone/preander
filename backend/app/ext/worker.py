"""Ext-воркер — импорт регистраций current_step=7 из внешней MySQL в Mongo."""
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


async def process_registration(reg_id: int, worker_id: str) -> bool:
    """Обработка одной регистрации. True — обработана/уже есть; False — ошибка."""
    try:
        reg = await extdb.fetch_registration(reg_id)
        if reg is None:
            return True  # удалена из источника

        visitor = await extdb.fetch_visitor(reg_id)
        params = await extdb.fetch_params(reg_id)
        agreements_text = await extdb.fetch_agreements_text(reg_id)
        files = await extdb.fetch_files(reg_id)
        http_logs = await extdb.fetch_http_logs(reg_id)

        container = build_container(reg, visitor, params, agreements_text, files)
        status_info = determine_status(http_logs)

        doc = {
            "container": container,
            "status": status_info["status"],
            "creditrequest_id": status_info["creditrequest_id"],
            "peopleMainId": status_info["peopleMainId"],
            "last_error": status_info["last_error"],
        }

        new_id = await extrepo.claim_ext(reg_id, doc, worker_id)
        if new_id is None:
            return True  # уже обработан (другой воркер/ранее)

        # финализация: снять lock, записать логи обмена
        await extrepo.update_ext(new_id, {"locked_by": None, "locked_at": None})
        new_log_ids = await extrepo.write_ext_logs(new_id, http_logs, [])
        if new_log_ids:
            await extrepo.update_ext(new_id, {"synced_log_ids": new_log_ids})

        logger.info("ext imported", reg_id=reg_id, status=status_info["status"])
        return True
    except Exception as err:
        logger.error("ext process_registration failed", reg_id=reg_id, err=str(err))
        return False


async def tick() -> None:
    worker_id = config.ext.worker_id
    cursor = await extrepo.get_cursor()
    ids = await extdb.fetch_candidate_ids(cursor, config.ext.step_filter, config.ext.batch_size)
    if not ids:
        return

    sem = asyncio.Semaphore(config.ext.concurrency)

    async def bounded(reg_id: int) -> bool:
        async with sem:
            return await process_registration(reg_id, worker_id)

    results = await asyncio.gather(*(bounded(reg_id) for reg_id in ids), return_exceptions=True)

    # сдвиг курсора: до первого неуспешного id (иначе max(id) батча)
    first_failed = None
    for reg_id, res in zip(ids, results):
        if isinstance(res, Exception) or res is False:
            first_failed = reg_id
            break
    new_cursor = (first_failed - 1) if first_failed is not None else max(ids)
    await extrepo.advance_cursor(new_cursor)

    logger.info("ext tick processed", batch=len(ids), cursor=new_cursor)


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
            http_logs = await extdb.fetch_http_logs(doc["reg_id"])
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
