"""Тесты предварительной валидации тела create (формат Спутника)."""
from app.validation import validate_create_payload


def valid_main() -> dict:
    """Минимально валидная анкета (работающий клиент, typework=0)."""
    return {
        "product": "R001",
        "creditsum": 20000,
        "creditterm": 30,
        "withfunction": 1,
        "surname": "Иванов",
        "name": "Иван",
        "birthdate": "1990-01-01",
        "birthplace": "Москва",
        "gender": 1,
        "phone": "79000000000",
        "series": "1234",
        "number": "123456",
        "docdate": "2020-01-01",
        "docorgcode": "770-001",
        "docorg": "ОВД",
        "typework": 0,
        "placework": "ООО Ромашка",
        "occupation": "Инженер",
        "phonework": "74950000000",
        "salary": 100000,
        "consent_thirdparty": True,
        "consent_recurrent": False,
        "consent_smsinfo": True,
        "consent_pko_agree": True,
        "smscode": "1234",
        "inn": "123456789012",
        "addresses": [
            {
                "index": "123456",
                "address_type": 0,
                "region_short": 50,
                "region_name": "Москва",
                "house": "1",
            },
        ],
    }


def test_valid_passes():
    assert validate_create_payload(valid_main()) == []


def test_non_dict_main():
    assert validate_create_payload(None) == ["main должен быть объектом"]
    assert validate_create_payload("str") == ["main должен быть объектом"]


def test_missing_required_field():
    m = valid_main()
    del m["product"]
    errors = validate_create_payload(m)
    assert "Не заполнено обязательное поле product" in errors


def test_missing_fio_and_passport():
    m = valid_main()
    for f in ("surname", "name", "series", "number"):
        del m[f]
    errors = validate_create_payload(m)
    for f in ("surname", "name", "series", "number"):
        assert any(f in e for e in errors)


def test_smscode_or_withoutsms_required():
    m = valid_main()
    del m["smscode"]  # и без withoutsms
    assert any("smscode или withoutsms" in e for e in validate_create_payload(m))

    m2 = valid_main()
    del m2["smscode"]
    m2["withoutsms"] = 1
    assert not any("smscode или withoutsms" in e for e in validate_create_payload(m2))


def test_inn_or_snils_required():
    m = valid_main()
    del m["inn"]
    assert any("inn или snils" in e for e in validate_create_payload(m))

    m2 = valid_main()
    del m2["inn"]
    m2["snils"] = "12345678901"
    assert not any("inn или snils" in e for e in validate_create_payload(m2))


def test_phone_format():
    m = valid_main()
    m["phone"] = "8900000000"  # 10 цифр
    assert any("phone" in e for e in validate_create_payload(m))

    m2 = valid_main()
    m2["phone"] = "7 900 000 00 00"  # не только цифры
    assert any("phone" in e for e in validate_create_payload(m2))


def test_series_number_length():
    m = valid_main()
    m["series"] = "12"  # не 4
    m["number"] = "12345"  # не 6
    errors = validate_create_payload(m)
    assert any("series" in e for e in errors)
    assert any("number" in e for e in errors)


def test_gender_range():
    m = valid_main()
    m["gender"] = 3
    assert any("gender" in e for e in validate_create_payload(m))


def test_typework_range():
    m = valid_main()
    m["typework"] = 15
    assert any("typework" in e for e in validate_create_payload(m))


def test_working_requires_work_fields():
    m = valid_main()
    m["typework"] = 0  # работает
    del m["placework"]
    assert any("placework" in e for e in validate_create_payload(m))


def test_non_working_skips_work_fields():
    m = valid_main()
    m["typework"] = 7  # неработающий
    del m["placework"]
    del m["occupation"]
    del m["phonework"]
    assert not any("placework" in e or "occupation" in e or "phonework" in e for e in validate_create_payload(m))


def test_addresses_required():
    m = valid_main()
    del m["addresses"]
    assert any("addresses" in e for e in validate_create_payload(m))

    m2 = valid_main()
    m2["addresses"] = []
    assert any("addresses" in e for e in validate_create_payload(m2))


def test_address_missing_fields():
    m = valid_main()
    del m["addresses"][0]["house"]
    assert any("addresses[0].house" in e for e in validate_create_payload(m))


def test_wrong_types():
    m = valid_main()
    m["creditsum"] = "abc"
    m["gender"] = "М"
    m["consent_thirdparty"] = "да"
    errors = validate_create_payload(m)
    assert any("creditsum" in e for e in errors)
    assert any("gender" in e for e in errors)
    assert any("consent_thirdparty" in e for e in errors)
