"""Тесты маппинга Дадата → адрес контейнера."""
from app.dadata import map_dadata_to_address, validate_address


def test_map_full_address():
    data = {
        "postal_code": "356275",
        "region_kladr_id": "2600000000000",
        "region_with_type": "Ставропольский край",
        "region_fias_id": "327a060b-878c-4fb4-8dc4-d5595871a3d8",
        "area": "Грачевский",
        "area_type": "р-н",
        "area_fias_id": "41fd0e9d-3258-4c3b-af2f-60e196ad1c21",
        "settlement": "Октябрь",
        "settlement_type": "х",
        "settlement_fias_id": "5aeba3aa-09fc-4c0a-83ed-a5a7dda265af",
        "street": "Молодежная",
        "street_type": "ул",
        "street_fias_id": "d0e81890-6c76-44e2-9b35-2b6e2da9f2eb",
        "house": "17",
        "house_fias_id": "5ee84ac0-eb9a-4b42-b814-2f5f7c27c255",
        "flat": "89",
    }
    addr = map_dadata_to_address(data, 0)

    assert addr["address_type"] == 0
    assert addr["index"] == "356275"
    assert addr["region_short"] == "26"
    assert addr["region_name"] == "Ставропольский край"
    assert addr["region"] == "327a060b-878c-4fb4-8dc4-d5595871a3d8"
    assert addr["area_name"] == "Грачевский"
    assert addr["area_ext"] == "р-н"
    assert addr["area"] == "41fd0e9d-3258-4c3b-af2f-60e196ad1c21"
    assert addr["place_name"] == "Октябрь"
    assert addr["place_ext"] == "х"
    assert addr["place"] == "5aeba3aa-09fc-4c0a-83ed-a5a7dda265af"
    assert addr["street_name"] == "Молодежная"
    assert addr["street_ext"] == "ул"
    assert addr["street"] == "d0e81890-6c76-44e2-9b35-2b6e2da9f2eb"
    assert addr["house"] == "17"
    assert addr["house_guid"] == "5ee84ac0-eb9a-4b42-b814-2f5f7c27c255"
    assert addr["flat"] == "89"


def test_map_city_only_address():
    data = {
        "postal_code": "127642",
        "region_kladr_id": "7700000000000",
        "region_with_type": "г Москва",
        "region_fias_id": "0c5b2444-70a0-4932-980c-b4dc0d3f02b5",
        "city": "Москва",
        "city_type": "г",
        "city_fias_id": "city-fias",
        "street": "Сухонская",
        "street_type": "ул",
        "street_fias_id": "95dbf7fb-0dd4-4a04-8100-4f6c847564b5",
        "house": "11",
    }
    addr = map_dadata_to_address(data, 1)

    assert addr["address_type"] == 1
    assert addr["region_short"] == "77"
    assert addr["city_name"] == "Москва"
    assert addr["city_ext"] == "г"
    assert addr["city"] == "city-fias"
    # нет area/settlement — эти поля отсутствуют
    assert "area_name" not in addr
    assert "place_name" not in addr


def test_region_short_from_empty_kladr():
    addr = map_dadata_to_address({"region_with_type": "X"}, 0)
    assert "region_short" not in addr
    assert addr["region_name"] == "X"


def test_validate_address_ok():
    addr = {
        "index": "356275",
        "address_type": 0,
        "region_short": "26",
        "region_name": "Ставропольский край",
        "house": "17",
    }
    assert validate_address(addr) == []


def test_validate_address_missing():
    assert validate_address({"index": "1"}) == [
        "address_type", "region_short", "region_name", "house",
    ]


def test_validate_address_type_zero_not_missing():
    # address_type=0 — валидное значение (регистрация), не должно считаться пустым.
    addr = {
        "index": "1",
        "address_type": 0,
        "region_short": "26",
        "region_name": "Край",
        "house": "1",
    }
    assert validate_address(addr) == []
