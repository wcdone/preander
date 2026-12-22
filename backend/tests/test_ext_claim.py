"""Юнит-тест идемпотентного claim (фейк коллекции, без реального Mongo)."""
from bson import ObjectId

import app.repository as core_repo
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
            doc = dict(update["$setOnInsert"])
            doc["_id"] = ObjectId()
            self.docs[reg_id] = doc
            return FakeResult(doc["_id"])
        return FakeResult(None)

    async def insert_one(self, doc):
        # audit_log / logs — не влияют на идемпотентность claim
        return None

    async def find_one(self, filter, projection=None):
        reg_id = filter.get("reg_id")
        doc = self.docs.get(reg_id)
        if doc is None:
            return None
        if projection:
            return {"_id": doc["_id"]}
        return doc


class FakeDb:
    def __init__(self):
        self.coll = FakeCollection()

    def __getitem__(self, name):
        return self.coll


async def test_claim_ext_idempotent(monkeypatch):
    db = FakeDb()
    monkeypatch.setattr(repo, "get_db", lambda: db)
    # audit_created живёт в app.repository и использует свой get_db
    monkeypatch.setattr(core_repo, "get_db", lambda: db)

    doc = {"container": {"reg_id": 1}, "status": ExtStatus.DRAFT}

    first = await repo.claim_ext(1, doc, "w1")
    assert first is not None

    second = await repo.claim_ext(1, doc, "w2")
    assert second == first  # тот же док, повторный импорт не создаёт новый

    stored = db.coll.docs[1]
    assert stored["source"] == "ext"
    assert stored["locked_by"] == "w1"  # $setOnInsert не перезаписал владельца
    assert stored["reg_id"] == 1
