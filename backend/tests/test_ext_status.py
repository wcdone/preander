"""Юнит-тесты определения ext-статуса по http_logs (паритет pipeline.py)."""
from app.ext.container import determine_status
from app.ext.statuses import ExtStatus

CREATE = "https://lk2.moneyday.su/api/rest/request/create"
DBRAIN = "https://lk2.moneyday.su/api/rest/dbrain/request"


def log(id, url, body_response):
    return {
        "id": id,
        "url": url,
        "method": "POST",
        "status": "🟢 200",
        "body": "{}",
        "body_response": body_response,
    }


def test_draft_no_logs():
    assert determine_status([])["status"] == ExtStatus.DRAFT


def test_validation_error():
    r = determine_status([
        log(1, CREATE, '{"status":0,"errors":[{"errortext":"По текущим данным ИНН не найден"}]}'),
    ])
    assert r["status"] == ExtStatus.VALIDATION_ERROR
    assert r["last_error"] == "По текущим данным ИНН не найден"


def test_duplicate():
    r = determine_status([
        log(1, CREATE, '{"status":0,"errors":[{"errortext":"Заявка уже существует"}]}'),
    ])
    assert r["status"] == ExtStatus.DUPLICATE


def test_created():
    r = determine_status([log(1, CREATE, '{"status":1,"id":123,"peopleMainId":456}')])
    assert r["status"] == ExtStatus.CREATED
    assert r["creditrequest_id"] == 123
    assert r["peopleMainId"] == 456


def test_enriched():
    logs = [
        log(1, CREATE, '{"status":1,"id":123,"peopleMainId":456}'),
        log(2, DBRAIN, '{"status":1}'),
    ]
    r = determine_status(logs)
    assert r["status"] == ExtStatus.ENRICHED
    assert r["creditrequest_id"] == 123


def test_dbrain_validation_error():
    logs = [
        log(1, CREATE, '{"status":1,"id":123,"peopleMainId":456}'),
        log(2, DBRAIN, '{"status":0,"errors":[{"errortext":"bad"}]}'),
    ]
    r = determine_status(logs)
    assert r["status"] == ExtStatus.VALIDATION_ERROR


def test_transfer_error():
    r = determine_status([log(1, CREATE, "")])
    assert r["status"] == ExtStatus.TRANSFER_ERROR
