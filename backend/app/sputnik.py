"""HTTP-клиент к Спутнику (паритет со sputnik.ts): Basic auth + логирование."""
from __future__ import annotations

import base64
import json
import time
from typing import Any, Awaitable, Callable

import httpx

from .config import config

SECRET_HEADERS = {"authorization", "proxy-authorization", "cookie", "set-cookie"}

LogSink = Callable[[dict[str, Any]], Awaitable[None] | None]


def sanitize_headers(headers: dict[str, str]) -> dict[str, Any]:
    # В режиме debug (LOG_LEVEL=debug) заголовки логируются целиком.
    if config.log_level.strip().lower() == "debug":
        return dict(headers)
    return {
        k: ("***" if k.lower() in SECRET_HEADERS else v) for k, v in headers.items()
    }


class SputnikClient:
    def __init__(self, log: LogSink | None = None) -> None:
        self._log: LogSink = log or (lambda entry: None)

    def _basic_auth(self) -> str:
        token = base64.b64encode(
            f"{config.sputnik.user}:{config.sputnik.password}".encode()
        ).decode()
        return f"Basic {token}"

    def _url(self, path: str) -> str:
        return config.sputnik.base_url.rstrip("/") + path

    async def post(self, path: str, body: Any, step: str) -> dict[str, Any]:
        url = self._url(path)
        headers = {
            "Content-Type": "application/json",
            "Authorization": self._basic_auth(),
        }
        started = time.monotonic()

        await self._log({
            "system": "sputnik",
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
                timeout=config.worker.http_timeout_ms / 1000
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
                "url": url,
                "method": "POST",
                "headers": sanitize_headers(headers),
                "duration_ms": int((time.monotonic() - started) * 1000),
            }
            await self._log({
                "system": "sputnik",
                "step": step,
                "direction": "response",
                "method": "POST",
                "url": url,
                "headers": sanitize_headers(headers),
                "body": parsed,
                "http_code": resp.status_code,
            })
            return result
        except Exception as err:
            msg = str(err)
            result = {
                "ok": False,
                "http_code": None,
                "body": None,
                "url": url,
                "method": "POST",
                "headers": sanitize_headers(headers),
                "duration_ms": int((time.monotonic() - started) * 1000),
                "error": msg,
            }
            await self._log({
                "system": "sputnik",
                "step": step,
                "direction": "response",
                "method": "POST",
                "url": url,
                "headers": sanitize_headers(headers),
                "body": {"error": msg},
                "http_code": None,
            })
            return result
