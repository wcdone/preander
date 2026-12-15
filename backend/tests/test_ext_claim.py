"""Юнит-тест идемпотентного claim (фейк коллекции, без реального Mongo)."""
from bson import ObjectId

from app.ext import repository as repo
from app.ext.statuses import ExtStatus


class FakeResult:
    def __init__(self, upserted_id):
        self.upserted_id = upserted_id


class FakeCollection:
    def __init__(self):
        self.docs = {}

    async def update_one(self, filter, update, upsert=False):
        reg_id = filter["reg_id"]
        if reg_id in self.docs:
            return FakeResult(None)
        if upsert and "$setOnInsert" in update:
            self.docs[reg_id] = dict(update["$setOnInsert"])
            return FakeResult(ObjectId())
        return FakeResult(None)


class FakeDb:
    def __init__(self):
        self.coll = FakeCollection()

    def __getitem__(self, name):
        return self.coll


async def test_claim_ext_first_wins(monkeypatch):
    db = FakeDb()
    monkeypatch.setattr(repo, "get_db", lambda: db)

    doc = {"container": {"reg_id": 1}, "status": ExtStatus.DRAFT}

    first = await repo.claim_ext(1, doc, "w1")
    assert first is not None  # первый воркер — владелец

    second = await repo.claim_ext(1, doc, "w2")
    assert second is None  # второй — проиграл

    stored = db.coll.docs[1]
    assert stored["source"] == "ext"
    assert stored["locked_by"] == "w1"
    assert stored["reg_id"] == 1
