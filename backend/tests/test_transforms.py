import pytest

from app.gnivc import GnivcError
from app.transforms import TransformContext, _format_passport_series, run_transforms, transforms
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
    gnivc = _FakeGnivc()
    container = {"reg_id": 1283863, "main": valid_main()}
    res = await run_transforms(container, 1, _ctx(gnivc))

    assert res["ok"] is True
    assert len(res["steps"]) == len(transforms)
    for step in res["steps"]:
        assert step["status"] == "ok"
        assert step["attempt"] == 1
    # inn обогащён внешним сервисом
    assert res["container"]["main"]["inn"] == "770123456789"
    assert len(gnivc.calls) == 1
    # паспортные данные переданы в сервис корректно
    _, person = gnivc.calls[0]
    assert person["passportSeries"] == "12 34"  # из "1234"
    assert person["documentCode"] == "21"


@pytest.mark.asyncio
async def test_run_transforms_fails_on_invalid():
    container = {"reg_id": 1283863, "main": {"name": "Иван"}}
    res = await run_transforms(container, 1, _ctx())

    assert res["ok"] is False
    assert res["steps"][0]["status"] == "error"
    assert "product" in res["steps"][0]["error"]


@pytest.mark.asyncio
async def test_get_inn_skips_when_present():
    gnivc = _FakeGnivc()
    main = valid_main()
    main["inn"] = "123456789012"
    res = await run_transforms({"reg_id": 1283863, "main": main}, 1, _ctx(gnivc))

    assert res["ok"] is True
    assert res["container"]["main"]["inn"] == "123456789012"
    assert gnivc.calls == []  # внешний сервис не вызывался


@pytest.mark.asyncio
async def test_get_inn_error_becomes_transform_error():
    gnivc = _FakeGnivc(error=GnivcError("gnivc.ru недоступен: timeout"))
    res = await run_transforms({"reg_id": 1283863, "main": valid_main()}, 1, _ctx(gnivc))

    assert res["ok"] is False
    names = [s["name"] for s in res["steps"]]
    idx = names.index("getINN")
    assert res["steps"][idx]["status"] == "error"
    assert "gnivc.ru" in res["steps"][idx]["error"]


def test_format_passport_series():
    assert _format_passport_series("0000") == "00 00"
    assert _format_passport_series("1234") == "12 34"
    assert _format_passport_series("12 34") == "12 34"
    assert _format_passport_series("") == ""
    assert _format_passport_series(None) == ""
