"""Тест time-keyset курсора (get_cursor/advance_cursor по (updated_at, id))."""
from datetime import datetime

from app.ext import repository as repo


class FakeExtState:
    def __init__(self, last_ts=None, last_id=0):
        self.last_ts = last_ts
        self.last_id = last_id

    async def find_one(self, filter):
        return {"_id": "cursor", "last_ts": self.last_ts, "last_id": self.last_id}

    async def update_one(self, filter, update, upsert=False):
        if "$set" in update:
            self.last_ts = update["$set"].get("last_ts", self.last_ts)
            self.last_id = update["$set"].get("last_id", self.last_id)


class FakeDb:
    def __init__(self, last_ts=None, last_id=0):
        self.state = FakeExtState(last_ts, last_id)

    def __getitem__(self, name):
        return self.state


async def test_cursor_time_keyset(monkeypatch):
    ts1 = datetime(2026, 12, 18, 10, 0, 0)
    ts2 = datetime(2026, 12, 18, 10, 0, 5)
    db = FakeDb(last_ts=ts1, last_id=100)
    monkeypatch.setattr(repo, "get_db", lambda: db)

    got_ts, got_id = await repo.get_cursor()
    assert got_ts == ts1
    assert got_id == 100

    await repo.advance_cursor(ts2, 200)
    got_ts, got_id = await repo.get_cursor()
    assert got_ts == ts2
    assert got_id == 200
