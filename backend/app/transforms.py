"""Реестр функций трансформации (паритет с transform.ts)."""
from __future__ import annotations

import inspect
import time
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Union

from .validation import validate_create_payload

Container = dict[str, Any]


class TransformFn:
    def __init__(self, name: str, run: Callable[[Container], Union[Container, Awaitable[Container]]]) -> None:
        self.name = name
        self.run = run


def _noop_identity(container: Container) -> Container:
    return container


def _validate_create_request(container: Container) -> Container:
    """Предварительная валидация тела create (container.main) по формату Спутника.

    При наличии ошибок поднимает ValueError — конвейер уходит в
    «ошибка трансформации», менеджер видит текст ошибки в кабинете.
    """
    errors = validate_create_payload(container.get("main"))
    if errors:
        raise ValueError("; ".join(errors))
    return container


# Цепочка трансформаций (выполняются последовательно).
transforms: list[TransformFn] = [
    TransformFn("validate_create_request", _validate_create_request),
    TransformFn("noop_identity", _noop_identity),
]


async def run_transforms(container: Container, attempt: int) -> dict:
    """Последовательный запуск цепочки. Ошибка → повтор с начала (у вызывающего)."""
    steps: list[dict[str, Any]] = []
    current = container

    for fn in transforms:
        started = time.monotonic()
        executed_at = datetime.now(timezone.utc).isoformat()
        try:
            result = fn.run(current)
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
