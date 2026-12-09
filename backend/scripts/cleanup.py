#!/usr/bin/env python3
"""Очистка старых заявок (паритет с scripts/cleanup.ts).

Использование: python scripts/cleanup.py
Удаляет заявки старше RETENTION_DAYS (и их логи).
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import config
from app.db import close_db, connect_db
from app.logger import logger
from app.repository import cleanup_old_requests


async def main() -> None:
    if config.retention_days <= 0:
        logger.info("RETENTION_DAYS=0 — очистка отключена")
        return

    await connect_db()
    res = await cleanup_old_requests(config.retention_days)
    logger.info("Cleanup done", deleted_requests=res["deleted_requests"])
    await close_db()


if __name__ == "__main__":
    asyncio.run(main())
