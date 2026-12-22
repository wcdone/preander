"""Motor (async MongoDB) — подключение, индексы (паритет с db.ts/indexes.ts)."""
from __future__ import annotations

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from .config import config
from .logger import logger

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None


async def connect_db() -> None:
    global _client, _db
    _client = AsyncIOMotorClient(config.mongo.uri)
    _db = _client[config.mongo.db]


async def close_db() -> None:
    global _client, _db
    if _client is not None:
        _client.close()
    _client = None
    _db = None


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("DB not connected")
    return _db


async def ensure_indexes() -> None:
    db = get_db()
    requests = db["requests"]
    logs = db["logs"]
    users = db["users"]

    # Уникальный индекс идемпотентности приёма
    await requests.create_index("reg_id", unique=True)
    # Claim-запрос воркера: фильтр по статусу + lease
    await requests.create_index([("status", 1), ("locked_at", 1)])
    # Сортировка списка (новые сверху)
    await requests.create_index([("created_at", -1)])
    # Фильтр кабинета (статус + дата)
    await requests.create_index([("status", 1), ("created_at", -1)])

    await logs.create_index([("request_id", 1), ("created_at", 1)])

    await get_db()["audit_log"].create_index([("request_id", 1), ("created_at", 1)])

    await users.create_index("login", unique=True)

    # TTL-индексы для автоочистки (ТЗ §9). RETENTION_DAYS=0 — отключено.
    if config.retention_days > 0:
        ttl_seconds = config.retention_days * 86400
        await requests.create_index(
            [("created_at", 1)], expireAfterSeconds=ttl_seconds, name="ttl_created_at"
        )
        await logs.create_index(
            [("created_at", 1)], expireAfterSeconds=ttl_seconds, name="ttl_created_at"
        )
        await get_db()["audit_log"].create_index(
            [("created_at", 1)], expireAfterSeconds=ttl_seconds, name="ttl_created_at"
        )

    logger.info("Indexes ensured")
