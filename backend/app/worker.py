"""Воркер — фоновый процесс обработки очереди (паритет с worker.ts)."""
from __future__ import annotations

import asyncio
import signal

from .config import config
from .db import close_db, connect_db, ensure_indexes
from .logger import logger
from .pipeline import process_request
from .repository import claim_request

running = True


def shutdown() -> None:
    global running
    running = False


async def tick() -> None:
    """Забираем заявки до опустошения очереди (burst), затем спим."""
    claimed = 0
    while True:
        req = await claim_request(config.worker.worker_id, config.worker.lease_timeout_ms)
        if req is None:
            break
        claimed += 1
        try:
            await process_request(req["_id"])
        except Exception as err:
            logger.error(
                "process_request failed", request_id=str(req["_id"]), err=str(err)
            )
    if claimed:
        logger.info("tick processed", claimed=claimed)


async def main() -> None:
    await connect_db()
    await ensure_indexes()
    logger.info("Worker started", worker_id=config.worker.worker_id)

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, shutdown)

    try:
        while running:
            try:
                await tick()
            except Exception as err:
                logger.error("tick error", err=str(err))
            await asyncio.sleep(config.worker.poll_interval_ms / 1000)
    finally:
        await close_db()


def run() -> None:
    asyncio.run(main())


if __name__ == "__main__":
    run()
