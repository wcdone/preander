import pytest

from app.transforms import run_transforms, transforms
from test_validation import valid_main


@pytest.mark.asyncio
async def test_run_transforms_ok():
    container = {"reg_id": 1283863, "main": valid_main()}
    res = await run_transforms(container, 1)

    assert res["ok"] is True
    assert len(res["steps"]) == len(transforms)
    for step in res["steps"]:
        assert step["status"] == "ok"
        assert step["attempt"] == 1


@pytest.mark.asyncio
async def test_run_transforms_fails_on_invalid():
    # Минимальная невалидная анкета — валидация create должна поднять ошибку.
    container = {"reg_id": 1283863, "main": {"name": "Иван"}}
    res = await run_transforms(container, 1)

    assert res["ok"] is False
    # Первый шаг (validate_create_request) должен быть помечен error.
    assert res["steps"][0]["status"] == "error"
    assert "product" in res["steps"][0]["error"]
