from app.pipeline import build_create_body, build_dbrain_body, is_duplicate_error

CONTAINER = {
    "reg_id": 1283863,
    "main": {
        "product": "R001",
        "surname": "Тихонов",
        "name": "Валерий",
        "scans": [{"type": 1, "path": "https://api.moneyday.su/..."}],
    },
    "dbrain": {
        "service_answer": {
            "dbrain": {
                "photos": [{"type": 1, "data": {"task_id": "x"}}],
            },
        },
    },
}


def test_build_create_body_is_main():
    body = build_create_body(CONTAINER)
    assert body == CONTAINER["main"]
    assert body["product"] == "R001"
    assert body["surname"] == "Тихонов"
    assert "reg_id" not in body
    assert "dbrain" not in body


def test_build_dbrain_body_maps_fields():
    body = build_dbrain_body(CONTAINER, {"status": 1, "id": 1219075, "peopleMainId": 10352019})
    assert body == {
        "reg_id": 1283863,
        "creditrequest_id": 1219075,
        "peoplemain_id": 10352019,
        "service_answer": CONTAINER["dbrain"]["service_answer"],
    }


def test_build_dbrain_body_empty_service_answer():
    body = build_dbrain_body(
        {"reg_id": 1, "main": {}},
        {"status": 1, "id": 2, "peopleMainId": 3},
    )
    assert body["service_answer"] == {}


def test_is_duplicate_error_detects_existing_user():
    assert (
        is_duplicate_error({
            "status": 0,
            "id": None,
            "peopleMainId": None,
            "errors": [{"errortext": "Такой пользователь уже существует"}],
        })
        is True
    )


def test_is_duplicate_error_ignores_validation_error():
    assert (
        is_duplicate_error({
            "status": 0,
            "errors": [{"errortext": "Для поля midname допустимы только русские символы"}],
        })
        is False
    )


def test_is_duplicate_error_ignores_no_errors():
    assert is_duplicate_error({"status": 0, "errors": None}) is False
