"""Валидация тела create (container.main) по формату внешней системы (Спутник).

Источник формата — документ владельца Спутника (api/rest/request/create).
Используется как шаг трансформации: при наличии ошибок конвейер падает в
статус «ошибка трансформации» (повтор → по исчерпании попыток терминально).

Имена полей — как в контейнере Регистрации (address_type, region_short).
"""
from __future__ import annotations

from typing import Any

# --- Обязательные поля main (поле -> ожидаемый тип) ---
REQUIRED_MAIN: dict[str, str] = {
    "product": "str",
    "creditsum": "number",
    "creditterm": "int",
    "withfunction": "int",
    "surname": "str",
    "name": "str",
    "birthdate": "str",
    "birthplace": "str",
    "gender": "int",
    "phone": "str",
    "series": "str",
    "number": "str",
    "docdate": "str",
    "docorgcode": "str",
    "docorg": "str",
    "typework": "int",
    "salary": "number",
    "consent_thirdparty": "bool",
    "consent_recurrent": "bool",
    "consent_smsinfo": "bool",
    "consent_pko_agree": "bool",
}

# --- typework, при котором клиент считается «работающим» ---
# 0 — постоянная полный день, 1 — постоянная неполный, 3 — работающий пенсионер,
# 5 — ИП, 8 — самозанятый.
WORKING_TYPEWORKS = {0, 1, 3, 5, 8}

# --- Обязательные поля каждого элемента addresses ---
# address_type — как в контейнере Регистрации (в доке Спутника — addrtype).
ADDRESS_REQUIRED = ("index", "address_type", "region_short", "region_name", "house")

# --- Поля «работает» → обязательны ---
WORK_FIELDS = ("placework", "occupation", "phonework")


def _missing(v: Any) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def _check_type(name: str, value: Any, expected: str) -> str | None:
    if expected == "str" and not isinstance(value, str):
        return f"Поле {name} должно быть строкой"
    if expected == "number" and (isinstance(value, bool) or not isinstance(value, (int, float))):
        return f"Поле {name} должно быть числом"
    if expected == "int" and (isinstance(value, bool) or not isinstance(value, int)):
        return f"Поле {name} должно быть целым числом"
    if expected == "bool" and not isinstance(value, bool):
        return f"Поле {name} должно быть булевым"
    return None


def _check_len(name: str, value: Any, length: int, digits_only: bool = False) -> str | None:
    if not isinstance(value, str) or value == "":
        return None
    if len(value) != length:
        return f"Некорректно заполнено поле {name} (ожидается {length} символов)"
    if digits_only and not value.isdigit():
        return f"Некорректно заполнено поле {name} (ожидаются только цифры)"
    return None


def validate_create_payload(main: Any) -> list[str]:
    """Проверяет main (тело create) по формату Спутника. Возвращает список ошибок."""
    if not isinstance(main, dict):
        return ["main должен быть объектом"]

    errors: list[str] = []

    # 1. Обязательные поля + тип
    for field, expected in REQUIRED_MAIN.items():
        if field not in main or _missing(main[field]):
            errors.append(f"Не заполнено обязательное поле {field}")
            continue
        err = _check_type(field, main[field], expected)
        if err:
            errors.append(err)

    # 2. smscode XOR withoutsms — хотя бы одно
    has_sms = not _missing(main.get("smscode"))
    has_without = not _missing(main.get("withoutsms"))
    if not has_sms and not has_without:
        errors.append("Не заполнено поле smscode или withoutsms")

    # 3. inn XOR snils — хотя бы одно
    if _missing(main.get("inn")) and _missing(main.get("snils")):
        errors.append("Не заполнено поле inn или snils")

    # 4. Форматы длин
    for field, length, digits in (
        ("phone", 11, True),
        ("inn", 12, True),
        ("snils", 11, True),
    ):
        if not _missing(main.get(field)):
            err = _check_len(field, main[field], length, digits)
            if err:
                errors.append(err)
    for field, length in (("series", 4), ("number", 6)):
        if not _missing(main.get(field)):
            err = _check_len(field, main[field], length)
            if err:
                errors.append(err)

    # 5. gender ∈ {1, 2}
    gender = main.get("gender")
    if isinstance(gender, int) and not isinstance(gender, bool) and gender not in (1, 2):
        errors.append("Некорректно заполнено поле gender (1 — М, 2 — Ж)")

    # 6. typework ∈ 0..9
    typework = main.get("typework")
    if isinstance(typework, int) and not isinstance(typework, bool) and not (0 <= typework <= 9):
        errors.append("Некорректно заполнено поле typework (допустимо 0–9)")

    # 7. Если работает — обязательны поля работы
    if typework in WORKING_TYPEWORKS:
        for wf in WORK_FIELDS:
            if _missing(main.get(wf)):
                errors.append(f"Не заполнено обязательное поле {wf}")

    # 8. addresses — непустая коллекция, у каждого обязательные поля
    addresses = main.get("addresses")
    if not isinstance(addresses, list) or len(addresses) == 0:
        errors.append("Не заполнена коллекция addresses")
    else:
        for i, addr in enumerate(addresses):
            if not isinstance(addr, dict):
                errors.append(f"addresses[{i}] должен быть объектом")
                continue
            for af in ADDRESS_REQUIRED:
                if af not in addr or _missing(addr[af]):
                    errors.append(f"Не заполнено обязательное поле addresses[{i}].{af}")

    return errors
