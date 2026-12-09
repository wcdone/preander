#!/usr/bin/env python3
"""Очистка старых заявок (паритет с scripts/cleanup.ts).

Использование: python scripts/cleanup.py
Удаляет заявки старше RETENTION_DAYS (и их логи).
"""
from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import config
from app.db import close_db, connect_db, get_db
from app.logger import logger


async def main() -> None:
    if config.retention_days <= 0:
        logger.info("RETENTION_DAYS=0 — очистка отключена")
        return

    await connect_db()
    db = get_db()
    requests = db["requests"]
    logs = db["logs"]
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(
        days=config.retention_days
    )

    old = await requests.find({"created_at": {"$lt": cutoff}}, {"_id": 1}).to_list(None)
    ids = [d["_id"] for d in old]

    if ids:
        await logs.delete_many({"request_id": {"$in": ids}})
        res = await requests.delete_many({"_id": {"$in": ids}})
        logger.info(
            "Cleanup done",
            deleted_requests=res.deleted_count,
            deleted_logs="by request_id",
        )
    else:
        logger.info("Nothing to clean")

    await close_db()


if __name__ == "__main__":
    asyncio.run(main())
