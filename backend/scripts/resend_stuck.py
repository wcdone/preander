#!/usr/bin/env python3
"""Массовая повторная отправка зависших/ошибочных заявок.

Находит и переводит в «повторная подготовка» (со сбросом lease) заявки:
  a) ошибочные терминальные: ошибка передачи/валидации спутник, ошибка подготовки,
     ошибка трансформации;
  b) зависшие «в работе» (подготовка/трансформация/отправка) с истёкшим lease.

Использование:
  python scripts/resend_stuck.py [--status S]... [--all] [--limit N] [--dry-run]
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import config
from app.db import close_db, connect_db, get_db
from app.logger import logger
from app.statuses import (
    RESEND_STUCK_STATUSES,
    RESETTABLE_STATUSES,
    TERMINAL_ERROR_STATUSES,
    Status,
)


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Перевести зависшие/ошибочные заявки в повторную подготовку"
    )
    parser.add_argument(
        "--status",
        action="append",
        default=None,
        metavar="S",
        help="фильтр по конкретному статусу (можно повторять)",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="все целевые статусы (по умолчанию)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="максимум заявок к сбросу (0 — без ограничения)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="только подсчёт, без записи",
    )
    args = parser.parse_args()

    if args.status:
        known = set(RESEND_STUCK_STATUSES)
        selected = [s for s in args.status if s in known]
        ignored = [s for s in args.status if s not in known]
        if ignored:
            logger.warn("Unknown statuses ignored", ignored=ignored)
    else:
        selected = RESEND_STUCK_STATUSES

    if not selected:
        logger.info("Nothing to resend (empty status filter)")
        return

    terminal = [s for s in selected if s in TERMINAL_ERROR_STATUSES]
    in_progress = [s for s in selected if s in RESETTABLE_STATUSES]

    await connect_db()
    try:
        col = get_db()["requests"]
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        cutoff = now - timedelta(milliseconds=config.worker.lease_timeout_ms)

        clauses: list[dict] = []
        if terminal:
            clauses.append({"status": {"$in": terminal}})
        if in_progress:
            clauses.append({"status": {"$in": in_progress}, "locked_at": {"$lt": cutoff}})
        query = {"$or": clauses} if clauses else {"_id": {"$exists": False}}

        cursor = col.find(query, {"_id": 1})
        if args.limit and args.limit > 0:
            cursor = cursor.limit(args.limit)
        docs = await cursor.to_list(None)
        ids = [d["_id"] for d in docs]
        count = len(ids)

        if args.dry_run:
            logger.info("Dry run: would reset", count=count)
            return

        if ids:
            res = await col.update_many(
                {"_id": {"$in": ids}},
                {
                    "$set": {
                        "status": Status.REPREPARING,
                        "locked_by": None,
                        "locked_at": None,
                        "updated_at": now,
                    }
                },
            )
            logger.info("Resend stuck done", reset=res.modified_count)
        else:
            logger.info("Nothing to resend")
    finally:
        await close_db()


if __name__ == "__main__":
    asyncio.run(main())
