"""Async-клиент внешней MySQL (aiomysql, DictCursor) для ext-воркера.

Подключение к внешней БД сервиса регистрации (`aperkon3_mday`, read-only).
Используется только для чтения: выборка регистраций и связанных данных
(visitors / params / agreements / files / http_logs).
"""
from __future__ import annotations

from typing import Any

import aiomysql

from ..config import config
from ..logger import logger

_pool: aiomysql.Pool | None = None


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


async def _fetch_one(sql: str, args: tuple[Any, ...]) -> dict | None:
    pool = _require()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, args)
            return await cur.fetchone()


async def _fetch_all(sql: str, args: tuple[Any, ...]) -> list[dict]:
    pool = _require()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, args)
            return await cur.fetchall()


async def fetch_candidate_ids(cursor_id: int, step: int, batch: int) -> list[int]:
    rows = await _fetch_all(
        "SELECT id FROM registrations WHERE current_step=%s AND id>%s ORDER BY id LIMIT %s",
        (step, cursor_id, batch),
    )
    return [int(row["id"]) for row in rows]


async def fetch_registration(reg_id: int) -> dict | None:
    return await _fetch_one("SELECT * FROM registrations WHERE id=%s", (reg_id,))


async def fetch_visitor(reg_id: int) -> dict | None:
    return await _fetch_one(
        "SELECT * FROM visitors WHERE registration_id=%s ORDER BY id DESC LIMIT 1",
        (reg_id,),
    )


async def fetch_params(reg_id: int) -> dict | None:
    return await _fetch_one(
        "SELECT * FROM registration_params WHERE registration_id=%s ORDER BY id DESC LIMIT 1",
        (reg_id,),
    )


async def fetch_agreements_text(reg_id: int) -> str | None:
    row = await _fetch_one(
        "SELECT agreements FROM registration_agreements WHERE registration_id=%s ORDER BY id DESC LIMIT 1",
        (reg_id,),
    )
    return row["agreements"] or None if row else None


async def fetch_files(reg_id: int) -> list[dict]:
    return await _fetch_all(
        "SELECT type, path FROM registration_files WHERE registration_id=%s ORDER BY id",
        (reg_id,),
    )


async def fetch_http_logs(reg_id: int) -> list[dict]:
    return await _fetch_all(
        "SELECT id,url,method,status,body,body_response FROM http_logs "
        "WHERE model_id=%s AND (url LIKE '%/api/rest/request/create' "
        "OR url LIKE '%/api/rest/dbrain/request') ORDER BY id",
        (reg_id,),
    )
