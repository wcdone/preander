"""Async-клиент внешней MySQL (aiomysql, DictCursor) для ext-воркера.

Read-only. Для throughput связанные данные выбираются БУЛКОМ (IN (...)) на весь
батч, а не по одной регистрации (см. TZ §11 «bulk-fetch»): на батч — ~6 запросов
вместо 6 × размер батча.
"""
from __future__ import annotations

import json
from typing import Any

import aiomysql

from ..config import config
from ..logger import logger

_pool: aiomysql.Pool | None = None

# Хвосты URL Спутника, по которым читаем http_logs (create + dbrain).
_URL_CREATE = "%/api/rest/request/create"
_URL_DBRAIN = "%/api/rest/dbrain/request"


def _require() -> aiomysql.Pool:
    if _pool is None:
        raise RuntimeError("Ext DB not connected")
    return _pool


async def connect() -> None:
    global _pool
    _pool = await aiomysql.create_pool(
        host=config.ext.db_host,
        port=config.ext.db_port,
        db=config.ext.db_name,
        user=config.ext.db_user,
        password=config.ext.db_pass,
        minsize=1,
        maxsize=config.ext.db_pool_size,
        charset="utf8mb4",
        autocommit=True,
        cursorclass=aiomysql.DictCursor,
    )
    logger.info("Ext DB connected", host=config.ext.db_host, db=config.ext.db_name)


async def close() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        await _pool.wait_closed()
    _pool = None


async def _fetch_all(sql: str, args: tuple[Any, ...] = ()) -> list[dict]:
    pool = _require()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, args)
            rows = await cur.fetchall()
            if config.ext.verbose:
                logger.info("ext db query", rows=len(rows), sql=sql[:160], args=str(args)[:200])
            return rows


def _in(ids: list[int]) -> str:
    """Строка плейсхолдеров `%s,%s,...` для IN (...)."""
    return ",".join(["%s"] * len(ids))


async def fetch_registrations(lo: int, limit: int, step: int) -> list[dict]:
    """Регистрации current_step=step с id>lo, по возрастанию id, не более limit.

    Keyset-пагинация: курсор двигается только на max(id) из результата,
    поэтому никогда не «убегает» за реальные данные (в отличие от lo+hi).
    """
    return await _fetch_all(
        "SELECT * FROM registrations WHERE current_step=%s AND id>%s ORDER BY id LIMIT %s",
        (step, lo, limit),
    )


async def call_registration_batch(ids: list[int]) -> dict[int, str]:
    """CALL md_registration_batch('[id1,id2,...]') → {registration_id: worker_status}.

    Процедура возвращает те же колонки, что и md_registration_status, но
    несколькими строками (одна на регистрацию).
    """
    if not ids:
        return {}
    arg = json.dumps(ids)
    rows = await _fetch_all("CALL md_registration_batch(%s)", (arg,))
    out: dict[int, str] = {}
    for r in rows:
        rid = r.get("registration_id")
        if rid is None:
            continue
        out[int(rid)] = str(r.get("worker_status") or "")
    return out


async def fetch_visitors(ids: list[int]) -> list[dict]:
    if not ids:
        return []
    return await _fetch_all(
        f"SELECT * FROM visitors WHERE registration_id IN ({_in(ids)}) ORDER BY id",
        tuple(ids),
    )


async def fetch_params(ids: list[int]) -> list[dict]:
    if not ids:
        return []
    return await _fetch_all(
        f"SELECT * FROM registration_params WHERE registration_id IN ({_in(ids)}) ORDER BY id",
        tuple(ids),
    )


async def fetch_agreements(ids: list[int]) -> list[dict]:
    if not ids:
        return []
    return await _fetch_all(
        f"SELECT id, registration_id, agreements FROM registration_agreements "
        f"WHERE registration_id IN ({_in(ids)}) ORDER BY id",
        tuple(ids),
    )


async def fetch_files(ids: list[int]) -> list[dict]:
    if not ids:
        return []
    return await _fetch_all(
        f"SELECT registration_id, type, path FROM registration_files "
        f"WHERE registration_id IN ({_in(ids)}) ORDER BY id",
        tuple(ids),
    )


async def fetch_http_logs(ids: list[int]) -> list[dict]:
    if not ids:
        return []
    return await _fetch_all(
        f"SELECT id, model_id, url, method, status, body, body_response FROM http_logs "
        f"WHERE model_id IN ({_in(ids)}) AND (url LIKE %s OR url LIKE %s) ORDER BY id",
        (*ids, _URL_CREATE, _URL_DBRAIN),
    )
