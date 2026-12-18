"""Тест keyset-курсора (get_cursor/advance_cursor, $max не откатывается)."""
from app.ext import repository as repo


class FakeExtState:
    def __init__(self, last_id=0):
        self.last_id = last_id

    async def find_one(self, filter):
        return {"_id": "cursor", "last_id": self.last_id}

    async def update_one(self, filter, update, upsert=False):
        if "$max" in update:
            self.last_id = max(self.last_id, update["$max"]["last_id"])


class FakeDb:
    def __init__(self, last_id=0):
        self.state = FakeExtState(last_id)

    def __getitem__(self, name):
        return self.state


async def test_cursor_advances_forward_only(monkeypatch):
    db = FakeDb(last_id=100)
    monkeypatch.setattr(repo, "get_db", lambda: db)

    assert await repo.get_cursor() == 100

    await repo.advance_cursor(80)  # назад не откатываем
    assert await repo.get_cursor() == 100

    await repo.advance_cursor(150)
    assert await repo.get_cursor() == 150
