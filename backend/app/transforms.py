"""Реестр функций трансформации (паритет с transform.ts)."""
from __future__ import annotations

import inspect
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Union

from .config import config
from .validation import validate_create_payload

Container = dict[str, Any]


@dataclass
class TransformContext:
    """Контекст трансформации: внешние клиенты + лог обмена (request_id)."""

    gnivc: Any = None
    log_sink: Callable[[dict[str, Any]], Awaitable[None] | None] | None = None


class TransformFn:
    def __init__(
        self,
        name: str,
        run: Callable[[Container, TransformContext], Union[Container, Awaitable[Container]]],
    ) -> None:
        self.name = name
        self.run = run


def _noop_identity(container: Container, ctx: TransformContext) -> Container:
    return container


def _validate_create_request(container: Container, ctx: TransformContext) -> Container:
    """Предварительная валидация тела create (container.main) по формату Спутника.

    При наличии ошибок поднимает ValueError — конвейер уходит в
    «ошибка трансформации», менеджер видит текст ошибки в кабинете.
    """
    errors = validate_create_payload(container.get("main"))
    if errors:
        raise ValueError("; ".join(errors))
    return container


def _format_passport_series(series: Any) -> str:
    """Серия паспорта РФ: '0000' -> '00 00' (формат ION 'XX XX')."""
    s = str(series or "").strip()
    if len(s) == 4 and " " not in s:
        return f"{s[:2]} {s[2:]}"
    return s


async def _get_inn(container: Container, ctx: TransformContext) -> Container:
    """Обогащает контейнер ИНН из gnivc.ru, если main.inn пуст/отсутствует.

    При недоступности сервиса или ошибке поднимает GnivcError — конвейер
    завершается ошибкой трансформации с понятным текстом.
    """
    main = container.get("main")
    if not isinstance(main, dict):
        return container

    inn = main.get("inn")
    if inn is not None and str(inn).strip():
        return container  # уже заполнен — без внешних запросов

    if ctx.gnivc is None:
        raise ValueError("gnivc.ru: клиент не инициализирован")

    reg_id = container.get("reg_id")
    person: dict[str, Any] = {
        "id": str(reg_id),
        "lastName": main.get("surname"),
        "firstName": main.get("name"),
        "passportSeries": _format_passport_series(main.get("series")),
        "passportNumber": str(main.get("number") or ""),
        "birthday": str(main.get("birthdate") or "")[:10],
        "documentCode": config.gnivc.document_code,
    }
    if main.get("midname"):
        person["secondName"] = main["midname"]

    inn_value = await ctx.gnivc.get_inn(reg_id, person)
    main["inn"] = inn_value
    container["main"] = main
    return container


# Цепочка трансформаций (выполняются последовательно).
transforms: list[TransformFn] = [
    TransformFn("validate_create_request", _validate_create_request),
    # TransformFn("getINN", _get_inn),  # отключено — включим позднее
    TransformFn("noop_identity", _noop_identity),
]


async def run_transforms(
    container: Container, attempt: int, ctx: TransformContext | None = None
) -> dict:
    """Последовательный запуск цепочки. Ошибка → повтор с начала (у вызывающего)."""
    if ctx is None:
        ctx = TransformContext()
    steps: list[dict[str, Any]] = []
    current = container

    for fn in transforms:
        started = time.monotonic()
        executed_at = datetime.now(timezone.utc).isoformat()
        try:
            result = fn.run(current, ctx)
            if inspect.isawaitable(result):
                current = await result
            else:
                current = result
            steps.append({
                "name": fn.name,
                "status": "ok",
                "error": None,
                "executed_at": executed_at,
                "attempt": attempt,
                "duration_ms": int((time.monotonic() - started) * 1000),
            })
        except Exception as err:
            msg = str(err)
            steps.append({
                "name": fn.name,
                "status": "error",
                "error": msg,
                "executed_at": executed_at,
                "attempt": attempt,
                "duration_ms": int((time.monotonic() - started) * 1000),
            })
            return {"container": current, "steps": steps, "ok": False}

    return {"container": current, "steps": steps, "ok": True}
