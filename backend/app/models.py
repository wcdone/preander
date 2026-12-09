"""Pydantic-схемы + валидация входного контейнера (паритет с types.ts/ingest.ts)."""
from __future__ import annotations

import math
from typing import Any, Optional

from pydantic import BaseModel, Field


class Container(BaseModel):
    """Контейнер от Регистрации: { reg_id, main, dbrain?, schema_version? }."""

    reg_id: int
    main: dict[str, Any]
    dbrain: Optional[dict[str, Any]] = None
    schema_version: Optional[str] = None

    model_config = {"extra": "allow"}


class TransformStep(BaseModel):
    name: str
    status: str  # 'ok' | 'error'
    error: Optional[str] = None
    executed_at: Optional[str] = None
    attempt: int = 0
    duration_ms: Optional[int] = None


class SputnikCreateResponse(BaseModel):
    status: int
    responseDate: Optional[str] = None
    id: Optional[int] = None
    peopleMainId: Optional[int] = None
    errors: Optional[list[dict[str, Any]]] = None

    model_config = {"extra": "allow"}


class SputnikDbrainResponse(BaseModel):
    status: int
    errors: Optional[Any] = None
    responsedate: Optional[str] = None

    model_config = {"extra": "allow"}


def validate_container(body: Any) -> dict:
    """Валидация входного JSON (паритет с validateContainer в ingest.ts).

    Возвращает {ok, code?, message?}.
    """
    if body is None or not isinstance(body, dict):
        return {"ok": False, "code": 400, "message": "Invalid JSON body"}

    reg_id = body.get("reg_id")
    if isinstance(reg_id, bool) or not isinstance(reg_id, (int, float)) or not math.isfinite(reg_id):
        return {"ok": False, "code": 422, "message": "reg_id is required (number)"}

    main = body.get("main")
    if main is None or not isinstance(main, dict):
        return {"ok": False, "code": 422, "message": "main is required (object)"}

    schema_version = body.get("schema_version")
    if schema_version is not None and not isinstance(schema_version, str):
        return {"ok": False, "code": 422, "message": "schema_version must be a string"}

    return {"ok": True}
