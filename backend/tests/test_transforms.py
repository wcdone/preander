import pytest

from app.gnivc import GnivcError
from app.transforms import (
    TransformContext,
    _format_passport_series,
    _get_inn,
    run_transforms,
    transforms,
)
from test_validation import valid_main


class _FakeGnivc:
    def __init__(self, inn="770123456789", error=None):
        self.inn = inn
        self.error = error
        self.calls = []

    async def get_inn(self, reg_id, person):
        self.calls.append((reg_id, person))
        if self.error:
            raise self.error
        return self.inn


def _ctx(gnivc=None):
    return TransformContext(gnivc=gnivc or _FakeGnivc())


@pytest.mark.asyncio
async def test_run_transforms_ok():
    # getINN отключён в цепочке — inn не обогащается.
    gnivc = _FakeGnivc()
    container = {"reg_id": 1283863, "main": valid_main()}
    res = await run_transforms(container, 1, _ctx(gnivc))

    assert res["ok"] is True
    assert len(res["steps"]) == len(transforms)
    for step in res["steps"]:
        assert step["status"] == "ok"
        assert step["attempt"] == 1
    assert gnivc.calls == []
    assert "inn" not in res["container"]["main"]


@pytest.mark.asyncio
async def test_run_transforms_fails_on_invalid():
    container = {"reg_id": 1283863, "main": {"name": "Иван"}}
    res = await run_transforms(container, 1, _ctx())

    assert res["ok"] is False
    assert res["steps"][0]["status"] == "error"
    assert "product" in res["steps"][0]["error"]


@pytest.mark.asyncio
async def test_get_inn_enriches_when_missing():
    # Прямой вызов _get_inn (шаг отключён в цепочке, но функция остаётся).
    gnivc = _FakeGnivc()
    container = {"reg_id": 1283863, "main": valid_main()}
    res = await _get_inn(container, _ctx(gnivc))

    assert res["main"]["inn"] == "770123456789"
    assert len(gnivc.calls) == 1
    _, person = gnivc.calls[0]
    assert person["passportSeries"] == "12 34"  # из "1234"
    assert person["documentCode"] == "21"


@pytest.mark.asyncio
async def test_get_inn_skips_when_present():
    gnivc = _FakeGnivc()
    main = valid_main()
    main["inn"] = "123456789012"
    res = await _get_inn({"reg_id": 1283863, "main": main}, _ctx(gnivc))

    assert res["main"]["inn"] == "123456789012"
    assert gnivc.calls == []


@pytest.mark.asyncio
async def test_get_inn_error():
    gnivc = _FakeGnivc(error=GnivcError("gnivc.ru недоступен: timeout"))
    with pytest.raises(GnivcError, match="gnivc.ru"):
        await _get_inn({"reg_id": 1283863, "main": valid_main()}, _ctx(gnivc))


def test_format_passport_series():
    assert _format_passport_series("0000") == "00 00"
    assert _format_passport_series("1234") == "12 34"
    assert _format_passport_series("12 34") == "12 34"
    assert _format_passport_series("") == ""
    assert _format_passport_series(None) == ""
