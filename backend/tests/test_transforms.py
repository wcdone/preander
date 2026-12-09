import pytest

from app.transforms import run_transforms, transforms


@pytest.mark.asyncio
async def test_run_transforms_ok():
    container = {"reg_id": 1283863, "main": {"name": "Иван"}}
    res = await run_transforms(container, 1)

    assert res["ok"] is True
    assert len(res["steps"]) == len(transforms)
    for step in res["steps"]:
        assert step["status"] == "ok"
        assert step["attempt"] == 1
