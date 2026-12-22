"""HTTP-клиент к gnivc.ru (ФНС Открытые API): токен доступа + ИНН по паспортным данным.

Поток:
  1. POST /auth/v1/token  {masterToken}            -> accessToken
  2. POST /ion/v1/inn     Bearer accessToken,
                          X-Request-Id: reg_id      -> responseDocumentItems[0].inn

Токен доступа кешируется на уровне процесса (общий для всех заявок воркера),
TTL берётся из accessTokenEndDate (запас 60с) либо из GNIVC_TOKEN_TTL_SECONDS.
"""
from __future__ import annotations

import asyncio
import base64
import json
import time
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

import httpx

from .config import config

_SECRET_HEADERS = {"authorization", "proxy-authorization", "cookie", "set-cookie"}

LogSink = Callable[[dict[str, Any]], Awaitable[None] | None]


async def _noop_log(entry: dict[str, Any]) -> None:
    return None


def sanitize_headers(headers: dict[str, str]) -> dict[str, Any]:
    # В режиме debug (LOG_LEVEL=debug) заголовки логируются целиком.
    if config.log_level.strip().lower() == "debug":
        return dict(headers)
    return {k: ("***" if k.lower() in _SECRET_HEADERS else v) for k, v in headers.items()}


# Общий кеш токена доступа для всех заявок в рамках одного воркер-процесса.
_token_cache: dict[str, Any] = {"token": None, "expires_at": 0.0}
_token_lock = asyncio.Lock()


def reset_token_cache() -> None:
    """Сброс кеша токена (для тестов)."""
    global _token_lock
    _token_cache["token"] = None
    _token_cache["expires_at"] = 0.0
    _token_lock = asyncio.Lock()


class GnivcError(Exception):
    """Ошибка обращения к gnivc.ru — превращается в ошибку трансформации."""


def _ttl_from_end_date(end: str, fallback: int) -> int:
    """TTL в секундах из accessTokenEndDate (ISO) с запасом 60с."""
    try:
        end_dt = datetime.fromisoformat(end)
        if end_dt.tzinfo is None:
            end_dt = end_dt.replace(tzinfo=timezone.utc)
        ttl = int((end_dt - datetime.now(timezone.utc)).total_seconds())
        if ttl <= 0:
            return fallback
        return max(ttl - 60, 60)
    except (ValueError, TypeError):
        return fallback


class GnivcClient:
    def __init__(self, log: LogSink | None = None, transport: Any = None) -> None:
        self._log: LogSink = log or _noop_log
        self._transport = transport

    def _url(self, path: str) -> str:
        return config.gnivc.base_url.rstrip("/") + path

    async def _post(
        self, path: str, body: Any, headers: dict[str, str], step: str
    ) -> dict[str, Any]:
        url = self._url(path)
        started = time.monotonic()

        await self._log({
            "system": "gnivc.ru",
            "step": step,
            "direction": "request",
            "method": "POST",
            "url": url,
            "headers": sanitize_headers(headers),
            "body": body,
            "http_code": None,
        })

        try:
            async with httpx.AsyncClient(
                timeout=config.gnivc.http_timeout_ms / 1000,
                transport=self._transport,
            ) as client:
                resp = await client.post(url, json=body, headers=headers)
            text = resp.text
            try:
                parsed: Any = json.loads(text) if text else None
            except json.JSONDecodeError:
                parsed = text

            result: dict[str, Any] = {
                "ok": resp.is_success,
                "http_code": resp.status_code,
                "body": parsed,
            }
            await self._log({
                "system": "gnivc.ru",
                "step": step,
                "direction": "response",
                "method": "POST",
                "url": url,
                "headers": sanitize_headers(headers),
                "body": parsed,
                "http_code": resp.status_code,
            })
            return result
        except httpx.HTTPError as err:
            await self._log({
                "system": "gnivc.ru",
                "step": step,
                "direction": "response",
                "method": "POST",
                "url": url,
                "headers": sanitize_headers(headers),
                "body": {"error": str(err)},
                "http_code": None,
            })
            raise GnivcError(f"gnivc.ru недоступен: {err}") from err

    async def get_access_token(self) -> str:
        now = time.monotonic()
        if _token_cache["token"] and now < _token_cache["expires_at"]:
            return _token_cache["token"]

        async with _token_lock:
            now = time.monotonic()
            if _token_cache["token"] and now < _token_cache["expires_at"]:
                return _token_cache["token"]

            if not config.gnivc.master_token:
                raise GnivcError("gnivc.ru: не задан GNIVC_MASTER_TOKEN")

            resp = await self._post(
                "/auth/v1/token",
                {"masterToken": config.gnivc.master_token},
                {"Content-Type": "application/json"},
                "token",
            )
            body = resp.get("body")
            if not resp["ok"] or not isinstance(body, dict) or not body.get("accessToken"):
                msg = body.get("message") if isinstance(body, dict) else None
                if msg:
                    raise GnivcError(f"gnivc.ru: не удалось получить токен доступа — {msg}")
                raise GnivcError(
                    f"gnivc.ru: не удалось получить токен доступа (HTTP {resp['http_code']})"
                )

            # Сессионный токен gnivc.ru используется в Base64-кодированном виде.
            _token_cache["token"] = base64.b64encode(
                body["accessToken"].encode()
            ).decode()
            end = body.get("accessTokenEndDate")
            if end:
                ttl = _ttl_from_end_date(str(end), config.gnivc.token_ttl_seconds)
            else:
                ttl = config.gnivc.token_ttl_seconds
            _token_cache["expires_at"] = now + ttl
            return _token_cache["token"]

    async def get_inn(self, reg_id: Any, person: dict[str, Any]) -> str:
        token = await self.get_access_token()
        resp = await self._post(
            "/ion/v1/inn",
            person,
            {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
                "X-Request-Id": str(reg_id),
            },
            "inn",
        )
        body = resp.get("body")

        inn: Any = None
        business_error: dict[str, Any] | None = None
        if isinstance(body, dict):
            items = body.get("responseDocumentItems")
            if isinstance(items, list) and items and isinstance(items[0], dict):
                item = items[0]
                inn = item.get("inn")
                if isinstance(item.get("businessError"), dict):
                    business_error = item["businessError"]

        if resp["ok"] and inn:
            return str(inn)

        if business_error:
            code = business_error.get("code") or ""
            msg = business_error.get("message") or ""
            text = f"{code}: {msg}".strip(": ")
            raise GnivcError(f"gnivc.ru: ИНН не найден — {text}")
        raise GnivcError(f"gnivc.ru: ИНН не найден (HTTP {resp['http_code']})")
