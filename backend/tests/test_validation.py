from app.models import validate_container


def test_null_is_400():
    assert validate_container(None) == {"ok": False, "code": 400, "message": "Invalid JSON body"}


def test_empty_object_is_422():
    r = validate_container({})
    assert r["ok"] is False
    assert r["code"] == 422


def test_reg_id_string_is_422():
    r = validate_container({"reg_id": "a", "main": {}})
    assert r["ok"] is False
    assert r["code"] == 422


def test_missing_main_is_422():
    r = validate_container({"reg_id": 1})
    assert r["ok"] is False
    assert r["code"] == 422


def test_minimal_container_ok():
    assert validate_container({"reg_id": 1, "main": {}}) == {"ok": True}


def test_full_container_ok():
    assert validate_container({
        "reg_id": 1283863,
        "main": {"product": "R001"},
        "dbrain": {"service_answer": {"dbrain": {"photos": []}}},
    }) == {"ok": True}


def test_schema_version_not_string_is_422():
    r = validate_container({"reg_id": 1, "main": {}, "schema_version": 123})
    assert r["ok"] is False
    assert r["code"] == 422
