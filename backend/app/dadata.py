"""Дадата: маппинг ответа clean/address в поля адреса контейнера + валидация.

Схема контейнера (addresses[]) — из формата передачи в Спутник:
  index, address_type, region_short, region_name, region,
  area_name, area, area_ext, city_name, city, city_ext,
  place_name, place, place_ext, street_name, street, street_ext,
  house, house_guid, corpus, building, flat.
"""
from __future__ import annotations

from typing import Any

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
