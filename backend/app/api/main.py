"""FastAPI-приложение: API приёма (/api/v1) + REST кабинета (/api/cabinet).

Паритет с server.ts + routes/ingest.ts + routes/cabinet.ts.
"""
from __future__ import annotations

import json
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

import bcrypt
import httpx
import jwt
from bson import ObjectId
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST

from ..config import config
from ..dadata import map_dadata_to_address, validate_address
from ..db import close_db, connect_db, ensure_indexes, get_db
from ..logger import logger
from ..metrics import INGEST_TOTAL, refresh_status_gauges, render_metrics
from ..models import validate_container
from ..repository import (
    audit_container,
    ingest_container,
    set_status,
    update_request_with_version,
    write_log,
)
from ..statuses import Status, is_resendable, is_resettable

JWT_TTL_SECONDS = 8 * 60 * 60


@asynccontextmanager
async def lifespan(_: FastAPI):
    await connect_db()
    await ensure_indexes()
    yield
    await close_db()


app = FastAPI(title="preander-api", lifespan=lifespan)


def to_json(obj: Any) -> Any:
    """Рекурсивно сериализует ObjectId/datetime (аналог JSON-сериализации Fastify)."""
    if isinstance(obj, ObjectId):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: to_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_json(v) for v in obj]
    return obj


def client_ip(req: Request) -> str:
    xff = req.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return req.client.host if req.client else ""


class RateLimiter:
    """Простой in-memory sliding window (паритет с @fastify/rate-limit)."""

    def __init__(self, max_hits: int, window_ms: int) -> None:
        self.max = max_hits
        self.window = window_ms / 1000.0
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        dq = self._hits[key]
        while dq and now - dq[0] > self.window:
            dq.popleft()
        if len(dq) >= self.max:
            return False
        dq.append(now)
        return True


_ingest_limiter = RateLimiter(
    config.api.ingest_rate_limit_max, config.api.ingest_rate_limit_window_ms
)


def sign_token(login: str) -> str:
    payload = {
        "sub": login,
        "exp": datetime.now(timezone.utc) + timedelta(seconds=JWT_TTL_SECONDS),
    }
    return jwt.encode(payload, config.cabinet.jwt_secret, algorithm="HS256")


def verify_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, config.cabinet.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


async def require_auth(req: Request) -> tuple[dict | None, int | None]:
    """JWT + whitelist IP + проверка пользователя в БД.

    Возвращает (user, err_status), где user = {"login": ..., "roles": [...]}.
    err_status — 401/403 при ошибке авторизации, иначе None.
    """
    auth = req.headers.get("authorization")
    if not auth or not auth.startswith("Bearer "):
        return None, 401
    payload = verify_token(auth[7:])
    if not payload:
        return None, 401
    if config.cabinet.ip_whitelist and client_ip(req) not in config.cabinet.ip_whitelist:
        return None, 403
    login_name = payload.get("sub")
    if not login_name:
        return None, 401
    user = await get_db()["users"].find_one({"login": login_name})
    if not user or user.get("disabled"):
        return None, 401
    return {"login": login_name, "roles": user.get("roles", [])}, None


async def require_admin(req: Request) -> tuple[dict | None, int | None]:
    """require_auth + проверка роли admin (иначе 403)."""
    user, err = await require_auth(req)
    if err:
        return None, err
    if "admin" not in user["roles"]:
        return None, 403
    return user, None


def _auth_error(status: int) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": "Unauthorized" if status == 401 else "Forbidden"},
    )


# ---------- API приёма (ТЗ §5) ----------

@app.post("/api/v1/requests")
async def ingest(req: Request):
    # Auth: whitelist IP + токен
    token = req.headers.get("authorization")
    expected = config.api.ingest_token
    if expected and token != f"Bearer {expected}":
        return JSONResponse(
            status_code=401,
            content={"error": {"code": "UNAUTHORIZED", "message": "Unauthorized"}},
        )
    ip = client_ip(req)
    if config.api.ingest_ip_whitelist and ip not in config.api.ingest_ip_whitelist:
        return JSONResponse(
            status_code=403,
            content={"error": {"code": "FORBIDDEN", "message": "Forbidden"}},
        )
    if not _ingest_limiter.allow(ip):
        return JSONResponse(
            status_code=429,
            content={"error": {"code": "TOO_MANY_REQUESTS", "message": "Too Many Requests"}},
        )

    raw = await req.body()
    if len(raw) > config.api.ingest_max_body_bytes:
        return JSONResponse(
            status_code=413,
            content={"error": {"code": "PAYLOAD_TOO_LARGE", "message": "Payload Too Large"}},
        )
    try:
        body: Any = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "INVALID_JSON", "message": "Invalid JSON body"}},
        )

    val = validate_container(body)
    if not val["ok"]:
        return JSONResponse(
            status_code=val["code"],
            content={"error": {"code": "VALIDATION_FAILED", "message": val["message"]}},
        )

    try:
        res = await ingest_container(body)
    except Exception as err:
        # E11000 — гонка двух одновременных POST (ТЗ §5)
        if getattr(err, "code", None) == 11000:
            logger.warn("duplicate key race on ingest")
            reg_id = body.get("reg_id")
            doc = await get_db()["requests"].find_one({"reg_id": reg_id})
            if doc:
                return JSONResponse(
                    status_code=200,
                    content={"status": "accepted", "request_id": str(doc["_id"]), "duplicate": True},
                )
        logger.error("ingest internal error", err=str(err))
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "INTERNAL", "message": "Internal error"}},
        )

    created = res["created"]
    request_id = res["request_id"]
    INGEST_TOTAL.labels(result="created" if created else "duplicate").inc()

    await write_log({
        "request_id": ObjectId(request_id),
        "system": "registration",
        "step": "ingest",
        "direction": "request",
        "method": "POST",
        "url": "/api/v1/requests",
        "headers": {},
        "body": body,
        "http_code": 201 if created else 200,
    })

    return JSONResponse(
        status_code=201 if created else 200,
        content={"status": "accepted", "request_id": request_id, "duplicate": not created},
    )


@app.get("/health")
async def health():
    return {"ok": True, "service": "preander-api"}


@app.get("/metrics")
async def metrics():
    await refresh_status_gauges()
    return Response(content=render_metrics(), media_type=CONTENT_TYPE_LATEST)


# ---------- Кабинет менеджера (ТЗ §7) ----------

@app.post("/api/cabinet/login")
async def login(req: Request):
    try:
        body = await req.json()
    except Exception:
        body = {}
    login_name = body.get("login")
    password = body.get("password")
    if not login_name or not password:
        return JSONResponse(status_code=400, content={"error": "login and password required"})

    user = await get_db()["users"].find_one({"login": login_name})
    if not user or user.get("disabled"):
        return JSONResponse(status_code=401, content={"error": "Invalid credentials"})
    ok = bcrypt.checkpw(password.encode(), user["password_hash"].encode())
    if not ok:
        return JSONResponse(status_code=401, content={"error": "Invalid credentials"})
    return {"token": sign_token(login_name), "roles": user.get("roles", [])}


@app.get("/api/cabinet/requests")
async def list_requests(req: Request):
    _, err = await require_auth(req)
    if err:
        return _auth_error(err)

    q = req.query_params
    filter_doc: dict[str, Any] = {}
    statuses = q.getlist("status")
    if statuses:
        filter_doc["status"] = {"$in": statuses}
    date_from = q.get("dateFrom")
    date_to = q.get("dateTo")
    if date_from or date_to:
        created: dict[str, datetime] = {}
        if date_from:
            created["$gte"] = datetime.fromisoformat(date_from)
        if date_to:
            created["$lte"] = datetime.fromisoformat(date_to)
        filter_doc["created_at"] = created

    limit = min(int(q.get("limit", "50")), 500)
    offset = int(q.get("offset", "0"))
    sort_dir = 1 if q.get("sort") == "asc" else -1
    sort_by = q.get("sortBy", "created_at")
    if sort_by not in ("created_at", "reg_id", "status", "creditrequest_id"):
        sort_by = "created_at"

    col = get_db()["requests"]
    items = (
        await col.find(filter_doc, {"container": 0})
        .sort(sort_by, sort_dir)
        .skip(offset)
        .limit(limit)
        .to_list(None)
    )
    total = await col.count_documents(filter_doc)
    return {"items": to_json(items), "total": total, "limit": limit, "offset": offset}


@app.get("/api/cabinet/requests/{rid}")
async def get_request(rid: str, req: Request):
    _, err = await require_auth(req)
    if err:
        return _auth_error(err)
    if not ObjectId.is_valid(rid):
        return JSONResponse(status_code=400, content={"error": "Invalid id"})
    doc = await get_db()["requests"].find_one({"_id": ObjectId(rid)})
    if not doc:
        return JSONResponse(status_code=404, content={"error": "Not found"})
    doc.setdefault("transformation", [])
    return to_json(doc)


@app.get("/api/cabinet/requests/{rid}/logs")
async def get_logs(rid: str, req: Request):
    _, err = await require_auth(req)
    if err:
        return _auth_error(err)
    if not ObjectId.is_valid(rid):
        return JSONResponse(status_code=400, content={"error": "Invalid id"})
    logs = (
        await get_db()["logs"]
        .find({"request_id": ObjectId(rid)})
        .sort("created_at", 1)
        .to_list(None)
    )
    return {"items": to_json(logs)}


@app.get("/api/cabinet/requests/{rid}/audit")
async def get_audit(rid: str, req: Request):
    """Журнал действий по заявке (создание, смены статуса, правки контейнера)."""
    _, err = await require_auth(req)
    if err:
        return _auth_error(err)
    if not ObjectId.is_valid(rid):
        return JSONResponse(status_code=400, content={"error": "Invalid id"})
    items = (
        await get_db()["audit_log"]
        .find({"request_id": ObjectId(rid)})
        .sort("created_at", 1)
        .to_list(None)
    )
    return {"items": to_json(items)}


@app.put("/api/cabinet/requests/{rid}")
async def put_request(rid: str, req: Request):
    user, err = await require_auth(req)
    if err:
        return _auth_error(err)
    if not ObjectId.is_valid(rid):
        return JSONResponse(status_code=400, content={"error": "Invalid id"})

    try:
        body = await req.json()
    except Exception:
        body = {}
    version = body.get("version")
    container = body.get("container")
    if not isinstance(version, int) or container is None:
        return JSONResponse(status_code=400, content={"error": "version and container required"})

    existing = await get_db()["requests"].find_one({"_id": ObjectId(rid)})
    if not existing:
        return JSONResponse(status_code=404, content={"error": "Not found"})

    # reg_id — ключ идемпотентности, менять нельзя (§5).
    new_reg_id = container.get("reg_id")
    if new_reg_id is not None and new_reg_id != existing.get("reg_id"):
        return JSONResponse(status_code=422, content={"error": "reg_id is immutable"})

    res = await update_request_with_version(rid, version, {"container": container})
    if res["conflict"]:
        return JSONResponse(status_code=409, content={"error": "Conflict"})
    await audit_container(ObjectId(rid), user["login"], res["version"])
    return {"ok": True, "version": res["version"]}


@app.post("/api/cabinet/requests/{rid}/resend")
async def resend(rid: str, req: Request):
    user, err = await require_auth(req)
    if err:
        return _auth_error(err)
    if not ObjectId.is_valid(rid):
        return JSONResponse(status_code=400, content={"error": "Invalid id"})

    doc = await get_db()["requests"].find_one({"_id": ObjectId(rid)})
    if not doc:
        return JSONResponse(status_code=404, content={"error": "Not found"})
    if not is_resendable(doc.get("status")):
        return JSONResponse(
            status_code=409,
            content={"error": f'Resend not allowed from status "{doc.get("status")}"'},
        )

    await set_status(
        ObjectId(rid),
        Status.REPREPARING,
        actor=user["login"],
        extra={"locked_by": None, "locked_at": None},
    )
    return {"ok": True, "status": Status.REPREPARING}


@app.post("/api/cabinet/requests/{rid}/reset")
async def reset_request(rid: str, req: Request):
    user, err = await require_auth(req)
    if err:
        return _auth_error(err)
    if not ObjectId.is_valid(rid):
        return JSONResponse(status_code=400, content={"error": "Invalid id"})

    doc = await get_db()["requests"].find_one({"_id": ObjectId(rid)})
    if not doc:
        return JSONResponse(status_code=404, content={"error": "Not found"})
    if not is_resettable(doc.get("status")):
        return JSONResponse(
            status_code=409,
            content={"error": f'Reset not allowed from status "{doc.get("status")}"'},
        )

    await set_status(
        ObjectId(rid),
        Status.REPREPARING,
        actor=user["login"],
        extra={"locked_by": None, "locked_at": None},
    )
    return {"ok": True, "status": Status.REPREPARING}


@app.get("/api/cabinet/scans/preview")
async def scan_preview(req: Request):
    """Предпросмотр фото скана: бэкенд скачивает файл по URL и стримит его клиенту.

    Фото-хост закрыт IP-whitelist (доступен только с IP бэкенда), поэтому фронт
    не может открыть ссылку напрямую — качаем через API от имени бэкенда.
    """
    _, err = await require_auth(req)
    if err:
        return _auth_error(err)

    url = req.query_params.get("url")
    if not url:
        return JSONResponse(status_code=400, content={"error": "url is required"})

    # SSRF-защита: только http/https, опциональный whitelist хостов.
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return JSONResponse(status_code=400, content={"error": "invalid url"})

    allowed_hosts = config.cabinet.photo_preview_allowed_hosts
    if allowed_hosts and parsed.hostname not in allowed_hosts:
        return JSONResponse(status_code=403, content={"error": "host not allowed"})

    timeout = config.cabinet.photo_preview_timeout_ms / 1000
    max_bytes = config.cabinet.photo_preview_max_bytes

    client = httpx.AsyncClient(timeout=timeout, follow_redirects=False)
    try:
        upstream = await client.send(client.build_request("GET", url), stream=True)
    except httpx.HTTPError as exc:
        await client.aclose()
        return JSONResponse(status_code=502, content={"error": f"upstream error: {exc}"})

    if upstream.status_code != 200:
        await upstream.aclose()
        await client.aclose()
        return JSONResponse(
            status_code=502, content={"error": f"upstream status {upstream.status_code}"}
        )

    content_type = upstream.headers.get("content-type", "application/octet-stream")
    content_length = upstream.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > max_bytes:
        await upstream.aclose()
        await client.aclose()
        return JSONResponse(status_code=413, content={"error": "file too large"})

    async def iter_file():
        try:
            total = 0
            async for chunk in upstream.aiter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    break
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(iter_file(), media_type=content_type)


# ---------- Дадата (подсказки и стандартизация адресов) ----------

@app.get("/api/cabinet/dadata/suggest")
async def dadata_suggest(req: Request):
    _, err = await require_auth(req)
    if err:
        return _auth_error(err)

    query = req.query_params.get("query", "").strip()
    if not query:
        return JSONResponse(status_code=400, content={"error": "query is required"})
    if not config.dadata.token:
        return JSONResponse(status_code=500, content={"error": "DADATA_TOKEN не задан"})

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": f"Token {config.dadata.token}",
    }
    try:
        async with httpx.AsyncClient(
            timeout=config.dadata.http_timeout_ms / 1000
        ) as client:
            resp = await client.post(
                config.dadata.suggest_url,
                json={"query": query, "count": 10},
                headers=headers,
            )
    except httpx.HTTPError as exc:
        return JSONResponse(status_code=502, content={"error": f"dadata: {exc}"})

    if resp.status_code != 200:
        return JSONResponse(status_code=502, content={"error": f"dadata HTTP {resp.status_code}"})

    return {"suggestions": resp.json().get("suggestions", [])}


@app.post("/api/cabinet/dadata/clean")
async def dadata_clean(req: Request):
    _, err = await require_auth(req)
    if err:
        return _auth_error(err)

    try:
        body = await req.json()
    except Exception:
        body = {}
    query = str(body.get("query", "")).strip()
    address_type = body.get("address_type")
    if not query:
        return JSONResponse(status_code=400, content={"error": "query is required"})
    if address_type not in (0, 1, 2):
        return JSONResponse(status_code=400, content={"error": "address_type должен быть 0/1/2"})
    if not config.dadata.token:
        return JSONResponse(status_code=500, content={"error": "DADATA_TOKEN не задан"})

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
            resp = await client.post(config.dadata.clean_url, json=[query], headers=headers)
    except httpx.HTTPError as exc:
        return JSONResponse(status_code=502, content={"error": f"dadata: {exc}"})

    if resp.status_code != 200:
        return JSONResponse(status_code=502, content={"error": f"dadata HTTP {resp.status_code}"})

    arr = resp.json()
    data = arr[0] if isinstance(arr, list) and arr else {}
    address = map_dadata_to_address(data, address_type)
    errors = validate_address(address)
    return {"address": address, "errors": errors}


# ---------- Управление пользователями (только admin) ----------

@app.get("/api/cabinet/users")
async def list_users(req: Request):
    _, err = await require_admin(req)
    if err:
        return _auth_error(err)

    users = await get_db()["users"].find({}).to_list(None)
    items = [
        to_json({
            "login": u.get("login"),
            "roles": u.get("roles", []),
            "disabled": bool(u.get("disabled", False)),
            "disabled_at": u.get("disabled_at"),
            "created_at": u.get("created_at"),
        })
        for u in users
    ]
    return {"items": items}


@app.post("/api/cabinet/users")
async def create_user(req: Request):
    _, err = await require_admin(req)
    if err:
        return _auth_error(err)

    try:
        body = await req.json()
    except Exception:
        body = {}
    login_name = body.get("login")
    password = body.get("password")
    if not login_name or not password:
        return JSONResponse(status_code=400, content={"error": "login and password required"})

    roles = body.get("roles") if isinstance(body.get("roles"), list) else []
    if not roles:
        roles = ["manager"]

    users = get_db()["users"]
    if await users.find_one({"login": login_name}):
        return JSONResponse(status_code=409, content={"error": "Login already exists"})

    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt(10)).decode()
    await users.insert_one({
        "login": login_name,
        "password_hash": password_hash,
        "roles": roles,
        "disabled": False,
        "disabled_at": None,
        "created_at": datetime.now(timezone.utc).replace(tzinfo=None),
    })
    return {"ok": True}


@app.put("/api/cabinet/users/{login}")
async def update_user(login: str, req: Request):
    _, err = await require_admin(req)
    if err:
        return _auth_error(err)

    try:
        body = await req.json()
    except Exception:
        body = {}

    users = get_db()["users"]
    if not await users.find_one({"login": login}):
        return JSONResponse(status_code=404, content={"error": "Not found"})

    patch: dict[str, Any] = {}
    if isinstance(body.get("roles"), list):
        patch["roles"] = body["roles"]
    if body.get("password"):
        patch["password_hash"] = bcrypt.hashpw(
            body["password"].encode(), bcrypt.gensalt(10)
        ).decode()
    if patch:
        await users.update_one({"login": login}, {"$set": patch})
    return {"ok": True}


@app.post("/api/cabinet/users/{login}/disable")
async def disable_user(login: str, req: Request):
    user, err = await require_admin(req)
    if err:
        return _auth_error(err)

    users = get_db()["users"]
    if not await users.find_one({"login": login}):
        return JSONResponse(status_code=404, content={"error": "Not found"})
    if login == user["login"]:
        return JSONResponse(status_code=409, content={"error": "Cannot disable yourself"})

    await users.update_one(
        {"login": login},
        {"$set": {
            "disabled": True,
            "disabled_at": datetime.now(timezone.utc).replace(tzinfo=None),
        }},
    )
    return {"ok": True}


@app.post("/api/cabinet/users/{login}/enable")
async def enable_user(login: str, req: Request):
    _, err = await require_admin(req)
    if err:
        return _auth_error(err)

    users = get_db()["users"]
    if not await users.find_one({"login": login}):
        return JSONResponse(status_code=404, content={"error": "Not found"})

    await users.update_one(
        {"login": login},
        {"$set": {"disabled": False, "disabled_at": None}},
    )
    return {"ok": True}
