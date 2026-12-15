"""Сборка контейнера ext-заявки из данных внешней БД (порт RegService::prepareDataSptnk).

Все функции чистые (только stdlib + ext.statuses) — без внешних вызовов и без БД.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from .statuses import ExtStatus

_TZ = timezone(timedelta(hours=7))


# ---- низкоуровневые хелперы ----

def _parse_json(v: Any) -> Any:
    if v is None or v == "":
        return None
    if isinstance(v, (dict, list)):
        return v
    try:
        return json.loads(v)
    except (json.JSONDecodeError, TypeError):
        return v  # сырая строка


def _digits(s: Any) -> str:
    return re.sub(r"\D", "", str(s or ""))


def sputnik_scan_type(t: Any) -> int:
    """9→1 (главный разворот), 34→34, 36→36, прочие — identity."""
    mapping = {9: 1, 34: 34, 36: 36}
    try:
        t = int(t)
    except (TypeError, ValueError):
        return t
    return mapping.get(t, t)


def explode_passport(passport: str) -> tuple[str, str]:
    """'46 17 859228' → ('4617', '859228')."""
    d = _digits(passport)
    return d[:4], d[4:]


def clear_phone(phone: Any) -> str:
    return _digits(phone)


def normalize_name(s: Any) -> str:
    return " ".join(str(s or "").split())


def acceptable_email(s: Any) -> str | None:
    s = str(s or "").strip()
    return s or None


def normalize_docorg(s: Any) -> str:
    return str(s or "").strip().lstrip(". ")


def normalize_birthplace(s: Any) -> str:
    return str(s or "").strip()


def iso_datetime(v: Any) -> str | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%dT%H:%M:%S+07:00")
    s = str(v).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%dT%H:%M:%S+07:00")
        except ValueError:
            pass
    return s


def _normalize_sum(v: Any) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def map_typework(employment: Any, dont_work: Any) -> int:
    if dont_work:
        return 7
    return {
        "НаПенсии": 2,
        "ПолнаяЗанятость": 0,
        "ЧастичнаяЗанятость": 1,
        "Самозанятый": 8,
    }.get(employment, 9)


def map_salary(earnings: Any, dont_work: Any) -> int:
    if dont_work:
        return 0
    try:
        s = int(str(earnings).replace(" ", ""))
    except (TypeError, ValueError):
        s = 0
    return s if s > 0 else 1000


def gender_from_dbrain(dbrain_response: Any) -> int:
    data = _parse_json(dbrain_response)
    try:
        sex = data["items"][0]["fields"]["sex"]["text"]
    except (TypeError, KeyError, IndexError):
        sex = None
    return 2 if sex == "ЖЕН" else 1


def parse_agreements(text: Any) -> list[str]:
    data = _parse_json(text)
    if isinstance(data, list):
        return [str(x) for x in data]
    if isinstance(data, str):
        return [x.strip() for x in data.split(",") if x.strip()]
    return []


def agreement_has(items: list[str], digit: str) -> bool:
    for it in items or []:
        s = str(it)
        if s == digit:
            return True
        if re.search(rf"(?:^|[^0-9]){digit}(?:$|[^0-9])", s):
            return True
    return False


# ---- сборка main ----

def build_addresses(reg: dict) -> list[dict]:
    reg_raw = str(reg.get("address_reg") or "").strip()
    res_raw = str(reg.get("address_residence") or "").strip() or reg_raw
    return [
        {"address_type": 0, "raw": reg_raw, "region_name": reg_raw},
        {"address_type": 1, "raw": res_raw, "region_name": res_raw},
    ]


def _ms_to_local(ms: Any) -> str | None:
    try:
        sec = int(ms) // 1000
        return datetime.fromtimestamp(sec, tz=_TZ).strftime("%d.%m.%Y %H:%M:%S")
    except (TypeError, ValueError, OSError):
        return None


def build_lids(visitor: dict | None, params: dict | None) -> dict:
    visitor = visitor or {}
    vparams = _parse_json(visitor.get("params")) or {}
    utm_source = visitor.get("utm_source")
    lids: dict[str, Any] = {}

    if utm_source == "sravniru":
        lids = {"lid_status": "taken_given", "utm_source": "sravniru", "click_id": visitor.get("utm_term")}
    elif utm_source == "c2m":
        lids = {
            "lid_status": "taken_given",
            "utm_source": "c2m",
            "click_id": visitor.get("utm_term"),
            "webmaster_id": visitor.get("utm_campaign"),
        }
    elif utm_source == "guruleads":
        lids = {
            "lid_status": "taken_given",
            "utm_source": "guruleads",
            "click_id": visitor.get("utm_term"),
            "webmaster_id": visitor.get("utm_campaign"),
        }
    elif utm_source == "leads.su":
        lids = {"utm_source": "leads.su", "click_id": vparams.get("transaction_id") or ""}
    elif utm_source:
        lids = {"utm_source": utm_source}
        if visitor.get("utm_medium"):
            lids["utm_medium"] = visitor["utm_medium"]
        if visitor.get("utm_term"):
            lids["utm_term"] = visitor["utm_term"]
        if visitor.get("utm_campaign"):
            lids["utm_campaign"] = visitor["utm_campaign"]
        if vparams.get("click_id"):
            lids["click_id"] = vparams["click_id"]
        if vparams.get("wmid") or vparams.get("webmaster_id"):
            lids["webmaster_id"] = vparams.get("wmid") or vparams.get("webmaster_id")
        lids["lid_status"] = "taken_given"

    if params:
        pixel: dict[str, Any] = {}
        if params.get("pixel_sess_id"):
            pixel["pixel_sess_id"] = params["pixel_sess_id"]
        if params.get("pixel_user_dt") not in (None, ""):
            dt = _ms_to_local(params["pixel_user_dt"])
            if dt:
                pixel["pixel_user_dt"] = dt
        if params.get("pixel_user_fp"):
            pixel["pixel_user_fp"] = params["pixel_user_fp"]
        lids.update(pixel)

    return lids


def build_account(reg: dict) -> dict:
    pd = _parse_json(reg.get("payment_data"))
    if isinstance(pd, dict) and pd.get("order_id"):
        return {
            "type": "card",
            "card": {
                "card_number_masked": pd.get("card_number_masked") or "",
                "card_ref_id": pd.get("card_ref_id") or "",
                "card_holder": pd.get("card_holder_name") or "",
                "card_year_end": pd.get("card_exp_year") or "",
                "card_month_end": pd.get("card_exp_month") or "",
            },
        }
    return {"type": "sbp"}


def build_device_info(visitor: dict | None) -> dict:
    visitor = visitor or {}
    return {
        "user_agent": visitor.get("user_agent"),
        "ip_address": visitor.get("ip_address"),
        "resolution_w": visitor.get("resolution_w"),
        "resolution_h": visitor.get("resolution_h"),
    }


def build_scans(files: list[dict] | None) -> list[dict]:
    return [
        {"type": sputnik_scan_type(f.get("type")), "path": f.get("path")}
        for f in (files or [])
    ]


def build_services(agreements: list[str]) -> list[dict]:
    return [{"code": "INSURANCE"}] if agreement_has(agreements, "3") else []


def consent_pko(agreements: list[str]) -> bool:
    return agreement_has(agreements, "4")


def build_main(
    reg: dict,
    visitor: dict | None,
    params: dict | None,
    agreements_text: Any,
    files: list[dict] | None,
) -> dict:
    series, number = explode_passport(reg.get("passport") or "")
    agreements = parse_agreements(agreements_text)
    dont_work = bool(reg.get("dont_work"))
    second_name = str(reg.get("second_name") or "").strip()

    return {
        "product": "R001",
        "creditsum": _normalize_sum(reg.get("sum")),
        "creditterm": 30,
        "surname": normalize_name(reg.get("last_name")),
        "name": normalize_name(reg.get("name")),
        "midname": normalize_name(reg["second_name"]) if second_name else None,
        "phone": clear_phone(reg.get("phone")),
        "email": acceptable_email(reg.get("email")),
        "series": series,
        "number": number,
        "docdate": iso_datetime(reg.get("passport_issue_date")),
        "docorg": normalize_docorg(reg.get("passport_department")),
        "docorgcode": _digits(reg.get("passport_code_department")),
        "birthplace": normalize_birthplace(reg.get("place_of_birth")),
        "birthdate": iso_datetime(reg.get("birthdate")),
        "placework": reg.get("company"),
        "gender": gender_from_dbrain(reg.get("dbrain_response")),
        "consent_thirdparty": True,
        "consent_recurrent": False,
        "consent_pko_agree": consent_pko(agreements),
        "smscode": reg.get("phone_verification_code"),
        "addresses": build_addresses(reg),
        "typework": map_typework(reg.get("employment"), dont_work),
        "salary": map_salary(reg.get("earnings"), dont_work),
        "lids": build_lids(visitor, params),
        "services": build_services(agreements),
        "account": build_account(reg),
        "device_info": build_device_info(visitor),
        "scans": build_scans(files),
    }


# ---- dbrain ----

def build_dbrain(reg: dict) -> dict:
    data = _parse_json(reg.get("dbrain_response"))
    return {"service_answer": {"dbrain": {"photos": [{"type": 1, "data": data}]}}}


def build_container(
    reg: dict,
    visitor: dict | None,
    params: dict | None,
    agreements_text: Any,
    files: list[dict] | None,
) -> dict:
    return {
        "reg_id": reg["id"],
        "main": build_main(reg, visitor, params, agreements_text, files),
        "dbrain": build_dbrain(reg),
        "schema_version": "ext",
    }


# ---- статус по http_logs (паритет pipeline.py) ----

def _extract_errors(body: Any) -> str | None:
    if not isinstance(body, dict):
        return None
    errors = body.get("errors")
    if not isinstance(errors, list):
        return None
    texts = [e.get("errortext") for e in errors if isinstance(e, dict) and e.get("errortext")]
    return "; ".join(texts) if texts else None


def _is_duplicate(body: Any) -> bool:
    text = _extract_errors(body)
    return bool(text and re.search(r"уже существует|существует", text, re.IGNORECASE))


def _status_zero(body: Any) -> bool:
    if not isinstance(body, dict):
        return False
    s = body.get("status")
    return s == 0 or s == "0"


def _create_success(log: dict) -> bool:
    body = _parse_json(log.get("body_response"))
    return isinstance(body, dict) and not _status_zero(body)


def determine_status(http_logs: list[dict]) -> dict:
    create_logs = sorted(
        [l for l in http_logs if str(l.get("url") or "").endswith("/api/rest/request/create")],
        key=lambda x: x.get("id") or 0,
    )
    dbrain_logs = sorted(
        [l for l in http_logs if str(l.get("url") or "").endswith("/api/rest/dbrain/request")],
        key=lambda x: x.get("id") or 0,
    )

    def result(status: str, creditrequest_id=None, peopleMainId=None, last_error=None) -> dict:
        return {
            "status": status,
            "creditrequest_id": creditrequest_id,
            "peopleMainId": peopleMainId,
            "last_error": last_error,
        }

    if not create_logs:
        return result(ExtStatus.DRAFT)

    success = [l for l in create_logs if _create_success(l)]
    create = success[-1] if success else create_logs[-1]
    body = _parse_json(create.get("body_response"))

    if _create_success(create):
        cid = body.get("id") if isinstance(body, dict) else None
        pid = body.get("peopleMainId") if isinstance(body, dict) else None
        if dbrain_logs:
            dbody = _parse_json(dbrain_logs[-1].get("body_response"))
            if isinstance(dbody, dict) and not _status_zero(dbody):
                return result(ExtStatus.ENRICHED, cid, pid)
            if isinstance(dbody, dict):
                return result(ExtStatus.VALIDATION_ERROR, cid, pid, _extract_errors(dbody))
            return result(ExtStatus.TRANSFER_ERROR, cid, pid, "dbrain: нет ответа")
        return result(ExtStatus.CREATED, cid, pid)

    if isinstance(body, dict) and _status_zero(body):
        if _is_duplicate(body):
            return result(ExtStatus.DUPLICATE, None, None, _extract_errors(body))
        return result(ExtStatus.VALIDATION_ERROR, None, None, _extract_errors(body))
    return result(ExtStatus.TRANSFER_ERROR, None, None, "create: нет ответа")
