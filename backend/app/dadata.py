"""Дадата: маппинг ответа clean/address в поля адреса контейнера + валидация.

Схема контейнера (addresses[]) — из формата передачи в Спутник:
  index, address_type, region_short, region_name, region,
  area_name, area, area_ext, city_name, city, city_ext,
  place_name, place, place_ext, street_name, street, street_ext,
  house, house_guid, corpus, building, flat.
"""
from __future__ import annotations

from typing import Any

import httpx

from .config import config
from .validation import ADDRESS_REQUIRED


def map_dadata_to_address(data: dict[str, Any], address_type: int) -> dict[str, Any]:
    """Маппинг ответа clean/address в поля адреса контейнера.

    region_short — первые 2 цифры region_kladr_id (код региона, как на госномерах).
    """
    addr: dict[str, Any] = {"address_type": address_type}

    def put(container_key: str, dadata_key: str) -> None:
        v = data.get(dadata_key)
        if v:
            addr[container_key] = str(v)

    put("index", "postal_code")

    region_kladr = str(data.get("region_kladr_id") or "")
    if len(region_kladr) >= 2:
        addr["region_short"] = region_kladr[:2]

    region_name = data.get("region_with_type") or data.get("region")
    if region_name:
        addr["region_name"] = str(region_name)

    put("region", "region_fias_id")
    put("area_name", "area")
    put("area", "area_fias_id")
    put("area_ext", "area_type")
    put("city_name", "city")
    put("city", "city_fias_id")
    put("city_ext", "city_type")
    put("place_name", "settlement")
    put("place", "settlement_fias_id")
    put("place_ext", "settlement_type")
    put("street_name", "street")
    put("street", "street_fias_id")
    put("street_ext", "street_type")
    put("house", "house")
    put("house_guid", "house_fias_id")
    put("corpus", "block")
    put("flat", "flat")
    return addr


def validate_address(addr: dict[str, Any]) -> list[str]:
    """Возвращает список отсутствующих обязательных полей адреса."""
    missing: list[str] = []
    for f in ADDRESS_REQUIRED:
        v = addr.get(f)
        if v is None or (isinstance(v, str) and not v.strip()):
            missing.append(f)
    return missing


async def clean_address(query: str, address_type: int) -> dict[str, Any] | None:
    """Стандартизует адрес через Дадату (clean/address).

    Возвращает маппнутый адрес (map_dadata_to_address) или None, если токен не
    задан / Дадата недоступна / HTTP-ошибка. Не бросает исключений — вызов из
    ext-воркера безопасен: при сбое адрес остаётся как есть.
    """
    if not config.dadata.token:
        return None

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": f"Token {config.dadata.token}",
    }
    if config.dadata.secret:
        headers["X-Secret"] = config.dadata.secret

    try:
        async with httpx.AsyncClient(
            timeout=config.dadata.http_timeout_ms / 1000
        ) as client:
            resp = await client.post(
                config.dadata.clean_url, json=[query], headers=headers
            )
    except httpx.HTTPError:
        return None

    if resp.status_code != 200:
        return None

    arr = resp.json()
    data = arr[0] if isinstance(arr, list) and arr else {}
    return map_dadata_to_address(data, address_type)
