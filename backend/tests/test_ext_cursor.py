"""Тест атомарного claim диапазона курсора (без реального Mongo)."""
from app.ext import repository as repo


class FakeExtState:
    def __init__(self, last_id=0):
        self.last_id = last_id

    async def find_one_and_update(self, filter, update, return_document=None):
        before = {"last_id": self.last_id}
        self.last_id += update["$inc"]["last_id"]
        return before


class FakeDb:
    def __init__(self, last_id=0):
        self.state = FakeExtState(last_id)

    def __getitem__(self, name):
        return self.state


async def test_claim_range_disjoint(monkeypatch):
    db = FakeDb(last_id=100)
    monkeypatch.setattr(repo, "get_db", lambda: db)

    a = await repo.claim_range(50)
    b = await repo.claim_range(50)

    assert a == (100, 150)
    assert b == (150, 200)
    assert a[1] == b[0]  # без пересечения
