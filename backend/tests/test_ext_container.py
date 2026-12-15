"""Юнит-тесты сборки контейнера ext (build_main/build_dbrain/helpers)."""
from app.ext.container import (
    build_container,
    build_main,
    explode_passport,
    gender_from_dbrain,
    map_salary,
    map_typework,
    sputnik_scan_type,
)


def _reg(**over):
    base = {
        "id": 1287759,
        "last_name": "Кулешова",
        "name": "Екатерина",
        "second_name": "Сергеевна",
        "phone": "79032806190",
        "email": None,
        "passport": "46 17 859228",
        "passport_issue_date": "2018-02-09 00:00:00",
        "passport_code_department": "500-167",
        "passport_department": "ГУ МВД РОССИИ ПО МОСКОВСКОЙ ОБЛ.",
        "place_of_birth": "Московская область",
        "birthdate": "1995-02-04 00:00:00",
        "company": 'ООО "МЕТАЛЛУРГИЧЕСКИЙ ЗАВОД"',
        "employment": "ПолнаяЗанятость",
        "earnings": "50000",
        "dont_work": 0,
        "sum": "20000",
        "phone_verification_code": "75700",
        "address_reg": "Московская обл, г Балашиха, деревня Дятловка, д 17, кв 151",
        "address_residence": "Московская обл, г Балашиха, деревня Дятловка, д 17, кв 151",
        "payment_data": None,
        "dbrain_response": '{"items":[{"fields":{"sex":{"text":"ЖЕН"}}}]}',
    }
    base.update(over)
    return base


def test_sputnik_scan_type():
    assert sputnik_scan_type(9) == 1
    assert sputnik_scan_type(34) == 34
    assert sputnik_scan_type(36) == 36
    assert sputnik_scan_type(5) == 5


def test_explode_passport():
    assert explode_passport("46 17 859228") == ("4617", "859228")


def test_gender():
    assert gender_from_dbrain('{"items":[{"fields":{"sex":{"text":"ЖЕН"}}}]}') == 2
    assert gender_from_dbrain('{"items":[{"fields":{"sex":{"text":"МУЖ"}}}]}') == 1
    assert gender_from_dbrain(None) == 1


def test_map_typework_salary():
    assert map_typework("ПолнаяЗанятость", False) == 0
    assert map_typework("Самозанятый", False) == 8
    assert map_typework("НаПенсии", False) == 2
    assert map_typework("X", False) == 9
    assert map_typework("ПолнаяЗанятость", True) == 7
    assert map_salary("50000", False) == 50000
    assert map_salary("1980000", False) == 1980000
    assert map_salary("0", False) == 1000
    assert map_salary("50000", True) == 0


def test_build_main_kuleshova():
    agreements = '["4", "3"]'
    files = [
        {"type": 9, "path": "p/9"},
        {"type": 36, "path": "p/36"},
        {"type": 34, "path": "p/34"},
    ]
    main = build_main(_reg(), None, None, agreements, files)

    assert main["product"] == "R001"
    assert main["creditsum"] == 20000
    assert main["creditterm"] == 30
    assert main["surname"] == "Кулешова"
    assert main["midname"] == "Сергеевна"
    assert main["phone"] == "79032806190"
    assert main["email"] is None
    assert main["series"] == "4617"
    assert main["number"] == "859228"
    assert main["docorgcode"] == "500167"
    assert main["gender"] == 2
    assert main["smscode"] == "75700"
    assert main["typework"] == 0
    assert main["salary"] == 50000
    assert main["consent_pko_agree"] is True
    assert main["services"] == [{"code": "INSURANCE"}]
    assert main["account"] == {"type": "sbp"}
    assert main["scans"] == [
        {"type": 1, "path": "p/9"},
        {"type": 36, "path": "p/36"},
        {"type": 34, "path": "p/34"},
    ]
    assert main["addresses"][0]["address_type"] == 0
    assert main["addresses"][0]["raw"].startswith("Московская обл")


def test_build_main_belyaev_samozanyatyi():
    reg = _reg(
        last_name="Беляев",
        name="Лев",
        second_name="Константинович",
        phone="79969452081",
        passport="46 21 481729",
        passport_code_department="500-138",
        birthdate="2001-12-19 00:00:00",
        employment="Самозанятый",
        earnings="1980000",
        company=None,
        dbrain_response='{"items":[{"fields":{"sex":{"text":"МУЖ"}}}]}',
    )
    main = build_main(reg, None, None, "[]", [])

    assert main["series"] == "4621"
    assert main["number"] == "481729"
    assert main["docorgcode"] == "500138"
    assert main["gender"] == 1
    assert main["typework"] == 8
    assert main["salary"] == 1980000
    assert main["services"] == []
    assert main["consent_pko_agree"] is False


def test_build_container_and_dbrain():
    c = build_container(_reg(), None, None, "[]", [])
    assert c["reg_id"] == 1287759
    assert c["schema_version"] == "ext"
    assert c["main"]["product"] == "R001"
    photos = c["dbrain"]["service_answer"]["dbrain"]["photos"]
    assert photos[0]["type"] == 1
    assert photos[0]["data"]["items"][0]["fields"]["sex"]["text"] == "ЖЕН"
