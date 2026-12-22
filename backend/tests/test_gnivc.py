"""Тесты GnivcClient (gnivc.ru: токен + ИНН)."""
import httpx
import pytest

from app.config import config
from app.gnivc import GnivcClient, GnivcError, reset_token_cache

PERSON = {
    "id": "1283863",
    "lastName": "Иванов",
    "firstName": "Иван",
    "secondName": "Иванович",
    "passportSeries": "00 00",
    "passportNumber": "123456",
    "birthday": "1990-01-01",
    "documentCode": "21",
}


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    reset_token_cache()
    monkeypatch.setattr(config.gnivc, "base_url", "https://gnivc.ru")
    monkeypatch.setattr(config.gnivc, "master_token", "test-master")
    yield
    reset_token_cache()


def _client(handler) -> GnivcClient:
    return GnivcClient(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_get_inn_flow():
    calls: list[tuple[str, str, dict]] = []

    async def handler(request):
        calls.append((request.method, request.url.path, dict(request.headers)))
        if request.url.path == "/auth/v1/token":
            return httpx.Response(200, json={
                "accessToken": "tok123",
                "accessTokenEndDate": "2099-01-01T00:00:00+03:00",
            })
        if request.url.path == "/ion/v1/inn":
            return httpx.Response(200, json={"responseDocumentItems": [{"inn": "770123456789"}]})
        return httpx.Response(404)

    inn = await _client(handler).get_inn(1283863, PERSON)

    assert inn == "770123456789"
    assert [c[1] for c in calls] == ["/auth/v1/token", "/ion/v1/inn"]
    # токен-запрос: тело с masterToken
    assert calls[0][0] == "POST"
    # inn-запрос: Bearer + X-Request-Id
    inn_call = calls[1]
    assert inn_call[2]["authorization"] == "Bearer dG9rMTIz"
    assert inn_call[2]["x-request-id"] == "1283863"


@pytest.mark.asyncio
async def test_token_cached_across_calls():
    token_calls: list[int] = []

    async def handler(request):
        if request.url.path == "/auth/v1/token":
            token_calls.append(1)
            return httpx.Response(200, json={
                "accessToken": "tok",
                "accessTokenEndDate": "2099-01-01T00:00:00+03:00",
            })
        if request.url.path == "/ion/v1/inn":
            return httpx.Response(200, json={"responseDocumentItems": [{"inn": "770123456789"}]})
        return httpx.Response(404)

    client = _client(handler)
    await client.get_inn(1, PERSON)
    await client.get_inn(2, PERSON)

    assert len(token_calls) == 1  # токен взят один раз


@pytest.mark.asyncio
async def test_business_error():
    async def handler(request):
        if request.url.path == "/auth/v1/token":
            return httpx.Response(200, json={"accessToken": "tok"})
        if request.url.path == "/ion/v1/inn":
            return httpx.Response(200, json={
                "responseDocumentItems": [{"businessError": {"code": "404", "message": "ИНН не найден"}}]
            })
        return httpx.Response(404)

    with pytest.raises(GnivcError, match="ИНН не найден"):
        await _client(handler).get_inn(1, PERSON)


@pytest.mark.asyncio
async def test_token_error():
    async def handler(request):
        return httpx.Response(500, json={"message": "внутренняя ошибка"})

    with pytest.raises(GnivcError, match="не удалось получить токен"):
        await _client(handler).get_inn(1, PERSON)


@pytest.mark.asyncio
async def test_network_error():
    async def handler(request):
        raise httpx.ConnectError("connection refused")

    with pytest.raises(GnivcError, match="gnivc.ru недоступен"):
        await _client(handler).get_inn(1, PERSON)
