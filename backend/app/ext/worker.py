"""Ext-воркер — импорт регистраций current_step=7 из внешней MySQL в Mongo.

Флоу:
  tick():      time-keyset ((updated_at, id) > курсор) → импорт всех как «Черновик» →
               CALL md_registration_batch → финал: статус из http_logs,
               нефинал: next_rescan_at.
  reconcile(): дочитка промежуточных (Черновик/заявка создана) по next_rescan_at;
               финал → статус из http_logs; нефинал старше TTL → терминальный STUCK.

Источники правды:
  - внешняя MySQL: worker_status / current_step / http_logs (не копируем в Mongo);
  - Mongo requests: наш производный статус + synced_log_ids + next_rescan_at/locked_at;
  - Mongo ext_state: time-курсор (last_ts, last_id).
"""
from __future__ import annotations

import asyncio
import signal
from datetime import datetime, timedelta, timezone

from bson import ObjectId

from ..config import config
from ..dadata import clean_address
from ..db import close_db, connect_db, ensure_indexes, get_db
from ..logger import logger
from ..repository import audit_container, set_status
from . import db as extdb
from . import repository as extrepo
from .container import build_container, determine_status
from .statuses import ExtStatus, INTERMEDIATE_STATUSES, STANDARDIZE_STATUSES

running = True

# worker_status, при которых внешняя обработка завершена.
FINAL_STATUSES = {"created", "stopped"}

# worker_status, при которых внешняя система заявку НЕ обработает (мёртвое состояние).
DEAD_STATUSES = {"not_queued"}


def _now() -> datetime:
    """Naive UTC (pymongo хранит BSON date как UTC)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _vlog(msg: str, **fields) -> None:
    """Подробный лог обработки — уровень DEBUG (LOG_LEVEL=debug)."""
    logger.debug(msg, **fields)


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


def _import_doc(container: dict) -> dict:
    """Черновик при первом импорте — статус уточняется после worker_status."""
    return {
        "container": container,
        "status": ExtStatus.DRAFT,
        "creditrequest_id": None,
        "peopleMainId": None,
        "last_error": None,
    }


async def _standardize_addresses(container: dict) -> bool:
    """Стандартизует адреса контейнера через Дадату. True — были изменения."""
    main = container.get("main") or {}
    addresses = main.get("addresses")
    if not isinstance(addresses, list):
        return False
    changed = False
    out: list = []
    for addr in addresses:
        if not isinstance(addr, dict):
            out.append(addr)
            continue
        raw = str(addr.get("raw") or "").strip()
        atype = addr.get("address_type")
        if not raw or atype not in (0, 1, 2):
            out.append(addr)
            continue
        cleaned = await clean_address(raw, atype)
        if cleaned is None:
            out.append(addr)
            continue
        out.append(cleaned)
        changed = True
    if changed:
        main["addresses"] = out
        container["main"] = main
        return True
    return False


async def _standardize_if_needed(doc: dict | None, status: str, patch: dict) -> bool:
    """Для ошибочных статусов кладёт стандартизованный контейнер в patch.

    Возвращает True, если контейнер изменился.
    """
    if status not in STANDARDIZE_STATUSES:
        return False
    container = (doc or {}).get("container") or {}
    if await _standardize_addresses(container):
        patch["container"] = container
        return True
    return False


async def _mark_stuck(request_id: ObjectId, reason: str) -> None:
    """Терминальный STUCK: внешняя система заявку не завершит/не обработает."""
    doc = await get_db()["requests"].find_one({"_id": request_id})
    extra = {
        "last_error": reason,
        "locked_by": None,
        "locked_at": None,
    }
    container_changed = await _standardize_if_needed(doc, ExtStatus.STUCK, extra)
    await set_status(request_id, ExtStatus.STUCK, actor="system", extra=extra)
    if container_changed:
        await audit_container(request_id, "system", (doc or {}).get("version", 0))


async def _finalize(request_id: ObjectId, reg_id: int, http_logs: list[dict]) -> None:
    """Обновляет заклеймленный док: статус из http_logs + синхронизация логов.

    Если финал по worker_status, но обмена с Спутником нет — терминальный STUCK
    (иначе determine_status вернул бы «Черновик» и док зациклился в reconcile).
    """
    status_info = determine_status(http_logs)
    if status_info["status"] == ExtStatus.DRAFT:
        status_info = {
            "status": ExtStatus.STUCK,
            "creditrequest_id": None,
            "peopleMainId": None,
            "last_error": "внешняя обработка завершена, но обмена с Спутником нет",
        }

    doc = await get_db()["requests"].find_one({"_id": request_id})
    synced = list((doc or {}).get("synced_log_ids") or [])
    new_log_ids = await extrepo.write_ext_logs(request_id, http_logs, synced)

    extra = {
        "creditrequest_id": status_info["creditrequest_id"],
        "peopleMainId": status_info["peopleMainId"],
        "last_error": status_info["last_error"],
        "locked_by": None,
        "locked_at": None,
    }
    if new_log_ids:
        extra["synced_log_ids"] = synced + new_log_ids
    if status_info["status"] in INTERMEDIATE_STATUSES:
        extra["next_rescan_at"] = _now() + timedelta(
            milliseconds=config.ext.rescan_interval_ms
        )
    container_changed = await _standardize_if_needed(doc, status_info["status"], extra)
    await set_status(request_id, status_info["status"], actor="system", extra=extra)
    if container_changed:
        await audit_container(request_id, "system", (doc or {}).get("version", 0))


async def tick() -> bool:
    """Один тик time-keyset. True — пачка пустая (для удлинённой паузы)."""
    worker_id = config.ext.worker_id
    last_ts, last_id = await extrepo.get_cursor()
    _vlog("ext tick: cursor", ts=last_ts, id=last_id, batch=config.ext.batch_size, step=config.ext.step_filter)
    regs = await extdb.fetch_registrations(
        last_ts, last_id, config.ext.batch_size, config.ext.step_filter, config.ext.sync_from
    )
    if not regs:
        _vlog("ext tick: empty", ts=last_ts, id=last_id)
        return True

    ids = [r["id"] for r in regs]
    _vlog("ext tick: fetched", ids=ids, count=len(ids))
    visitors = await extdb.fetch_visitors(ids)
    params = await extdb.fetch_params(ids)
    agreements = await extdb.fetch_agreements(ids)
    files = await extdb.fetch_files(ids)

    visitors_by = _latest_by(visitors, "registration_id")
    params_by = _latest_by(params, "registration_id")
    agreements_by = _latest_field(agreements, "registration_id", "agreements")
    files_by = _group_by(files, "registration_id")

    # 1) импорт всех как «Черновик» (идемпотентно)
    req_ids: dict[int, ObjectId] = {}
    for r in regs:
        rid = r["id"]
        container = build_container(
            r,
            visitors_by.get(rid),
            params_by.get(rid),
            agreements_by.get(rid),
            files_by.get(rid, []),
        )
        try:
            req_ids[rid] = await extrepo.claim_ext(rid, _import_doc(container), worker_id)
        except Exception as err:
            logger.error("ext import draft failed", reg_id=rid, err=str(err))

    # 2) worker_status по пачке
    statuses = await extdb.call_registration_batch(ids)
    _vlog("ext tick: worker_status", statuses=statuses)

    # 3) финал → статус из http_logs; нефинал → отложить rescan
    final_ids = [rid for rid in ids if statuses.get(rid, "") in FINAL_STATUSES]
    _vlog("ext tick: split", final=final_ids, nonfinal=sorted(set(ids) - set(final_ids)))
    logs_by: dict[int, list] = {}
    if final_ids:
        http_logs = await extdb.fetch_http_logs(final_ids)
        _vlog("ext tick: http_logs", count=len(http_logs), final_ids=final_ids)
        logs_by = _group_by(http_logs, "model_id")

    sem = asyncio.Semaphore(config.ext.concurrency)

    async def handle(r) -> None:
        rid = r["id"]
        req_id = req_ids.get(rid)
        if req_id is None:
            return
        try:
            async with sem:
                ws = statuses.get(rid, "")
                if ws in FINAL_STATUSES:
                    await _finalize(req_id, rid, logs_by.get(rid, []))
                elif ws in DEAD_STATUSES:
                    await _mark_stuck(
                        req_id,
                        f"worker_status={ws or '?'} — внешняя система не поставила заявку в очередь",
                    )
                else:
                    await extrepo.update_ext(req_id, {
                        "next_rescan_at": _now() + timedelta(
                            milliseconds=config.ext.rescan_interval_ms
                        ),
                        "locked_by": None,
                        "locked_at": None,
                    })
        except Exception as err:
            logger.error("ext handle failed", reg_id=rid, err=str(err))

    await asyncio.gather(*(handle(r) for r in regs))

    # 4) курсор → (max(updated_at), max(id)) из пачки
    max_ts = max(r["updated_at"] for r in regs)
    await extrepo.advance_cursor(max_ts, max(ids))
    logger.info("ext tick processed", total=len(regs), final=len(final_ids))
    return False


async def reconcile(worker_id: str) -> None:
    """Дочитка промежуточных ext-доков: worker_status → финал / отложить / STUCK."""
    lease = config.ext.lease_timeout_ms
    ttl = timedelta(milliseconds=config.ext.nonfinal_ttl_ms)
    rescan = timedelta(milliseconds=config.ext.rescan_interval_ms)
    processed = 0
    while True:
        doc = await extrepo.claim_reconcile(worker_id, lease)
        if doc is None:
            break
        req_id = doc["_id"]
        reg_id = doc["reg_id"]
        try:
            statuses = await extdb.call_registration_batch([reg_id])
            ws = statuses.get(reg_id, "")
            _vlog("ext reconcile: claim", reg_id=reg_id, worker_status=ws, status=doc.get("status"))
            if ws in FINAL_STATUSES:
                http_logs = await extdb.fetch_http_logs([reg_id])
                await _finalize(req_id, reg_id, http_logs)
            elif ws in DEAD_STATUSES:
                _vlog("ext reconcile: dead", reg_id=reg_id, ws=ws)
                await _mark_stuck(
                    req_id,
                    f"worker_status={ws or '?'} — внешняя система не поставила заявку в очередь",
                )
            else:
                created = doc.get("created_at")
                if created is not None and _now() - created > ttl:
                    _vlog("ext reconcile: stuck", reg_id=reg_id, ws=ws)
                    await _mark_stuck(
                        req_id,
                        f"worker_status={ws or '?'} не финализировался "
                        f"за {config.ext.nonfinal_ttl_ms} мс",
                    )
                else:
                    _vlog("ext reconcile: reschedule", reg_id=reg_id, ws=ws)
                    await extrepo.update_ext(req_id, {
                        "next_rescan_at": _now() + rescan,
                        "locked_by": None,
                        "locked_at": None,
                    })
            processed += 1
        except Exception as err:
            logger.error("ext reconcile failed", reg_id=reg_id, err=str(err))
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
            empty = False
            try:
                empty = await tick()
            except Exception as err:
                logger.error("ext tick error", err=str(err))

            now = loop.time()
            if (now - last_maint) * 1000 >= config.ext.reconcile_interval_ms:
                try:
                    await reconcile(config.ext.worker_id)
                except Exception as err:
                    logger.error("ext reconcile error", err=str(err))
                last_maint = now

            delay_ms = (
                config.ext.empty_poll_interval_ms if empty else config.ext.poll_interval_ms
            )
            await asyncio.sleep(delay_ms / 1000)
    finally:
        logger.info("Ext worker stopped")
        await extdb.close()
        await close_db()


def run() -> None:
    asyncio.run(main())


if __name__ == "__main__":
    run()
