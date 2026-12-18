"""Конфигурация из переменных окружения (те же ключи, что в Node-версии)."""
from __future__ import annotations

import os
import socket

from dotenv import load_dotenv

load_dotenv(os.getenv("ENV_FILE") or ".env")


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _str(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def _list(name: str) -> list[str]:
    raw = os.getenv(name, "")
    return [s.strip() for s in raw.split(",") if s.strip()]


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


_ENV_RAW = _str("ENV", _str("NODE_ENV", "development")).lower()


def _normalize_env(raw: str) -> str:
    return "production" if raw in ("prod", "production") else "development"


ENV = _normalize_env(_ENV_RAW)

# Базовый URL Спутника по умолчанию (перекрывается SPUTNIK_BASE_URL).
SPUTNIK_BASE_URLS = {
    "development": "https://md.sptnk.co",
    "production": "https://lk2.moneyday.su",
}


class _Mongo:
    uri = _str("MONGO_URI", "mongodb://localhost:27017")
    db = _str("MONGO_DB", "preander")


class _Api:
    port = _int("API_PORT", 3000)
    ingest_token = _str("INGEST_TOKEN", "")
    ingest_ip_whitelist = _list("INGEST_IP_WHITELIST")
    ingest_max_body_bytes = _int("INGEST_MAX_BODY_BYTES", 1048576)
    ingest_rate_limit_max = _int("INGEST_RATE_LIMIT_MAX", 60)
    ingest_rate_limit_window_ms = _int("INGEST_RATE_LIMIT_WINDOW_MS", 60000)


class _Sputnik:
    base_url = _str("SPUTNIK_BASE_URL", SPUTNIK_BASE_URLS[ENV])
    user = _str("SPUTNIK_USER", "")
    password = _str("SPUTNIK_PASS", "")


class _Worker:
    # ID воркера. Пусто = hostname контейнера (уникален при docker compose --scale).
    worker_id = _str("WORKER_ID", "") or socket.gethostname()
    poll_interval_ms = _int("WORKER_POLL_INTERVAL_MS", 1000)
    lease_timeout_ms = _int("LEASE_TIMEOUT_MS", 60000)
    transform_max_attempts = _int("TRANSFORM_MAX_ATTEMPTS", 3)
    send_max_attempts = _int("SEND_MAX_ATTEMPTS", 3)
    http_timeout_ms = _int("HTTP_TIMEOUT_MS", 30000)
    retry_delay_ms = _int("RETRY_DELAY_MS", 5000)
    # Число заявок, обрабатываемых одним воркером параллельно.
    concurrency = _int("WORKER_CONCURRENCY", 10)


class _Cabinet:
    jwt_secret = _str("CABINET_JWT_SECRET", "dev-insecure-secret-change-me")
    ip_whitelist = _list("CABINET_IP_WHITELIST")
    photo_preview_timeout_ms = _int("PHOTO_PREVIEW_TIMEOUT_MS", 30000)
    photo_preview_max_bytes = _int("PHOTO_PREVIEW_MAX_BYTES", 10485760)
    photo_preview_allowed_hosts = _list("PHOTO_PREVIEW_ALLOWED_HOSTS")


class _Gnivc:
    base_url = _str("GNIVC_BASE_URL", "")
    master_token = _str("GNIVC_MASTER_TOKEN", "")
    document_code = _str("GNIVC_DOCUMENT_CODE", "21")
    http_timeout_ms = _int("GNIVC_HTTP_TIMEOUT_MS", 30000)
    token_ttl_seconds = _int("GNIVC_TOKEN_TTL_SECONDS", 3600)


class _Dadata:
    token = _str("DADATA_TOKEN", "")
    secret = _str("DADATA_SECRET", "")
    suggest_url = _str(
        "DADATA_SUGGEST_URL",
        "https://suggestions.dadata.ru/suggestions/api/4_1/rs/suggest/address",
    )
    clean_url = _str(
        "DADATA_CLEAN_URL",
        "https://cleaner.dadata.ru/api/v1/clean/address",
    )
    http_timeout_ms = _int("DADATA_HTTP_TIMEOUT_MS", 10000)


class _Ext:
    # Внешняя БД сервиса регистрации (MySQL, read-only).
    db_host = _str("EXT_DB_HOST", "")
    db_port = _int("EXT_DB_PORT", 3306)
    db_name = _str("EXT_DB_NAME", "aperkon3_mday")
    db_user = _str("EXT_DB_USER", "")
    db_pass = _str("EXT_DB_PASS", "")
    db_pool_size = _int("EXT_DB_POOL_SIZE", 10)

    # Воркер импорта ext-заявок.
    worker_id = _str("EXT_WORKER_ID", "") or socket.gethostname()
    step_filter = _int("EXT_STEP_FILTER", 7)
    poll_interval_ms = _int("EXT_POLL_INTERVAL_MS", 1000)
    empty_poll_interval_ms = _int("EXT_EMPTY_POLL_INTERVAL_MS", 5000)
    batch_size = _int("EXT_BATCH_SIZE", 100)
    concurrency = _int("EXT_CONCURRENCY", 10)
    lease_timeout_ms = _int("EXT_LEASE_TIMEOUT_MS", 60000)
    reconcile_interval_ms = _int("EXT_RECONCILE_INTERVAL_MS", 30000)
    rescan_interval_ms = _int("EXT_RESCAN_INTERVAL_MS", 30000)
    nonfinal_ttl_ms = _int("EXT_NONFINAL_TTL_MS", 3600000)
    verbose = _bool("EXT_VERBOSE", False)
    sync_from = _int("EXT_SYNC_FROM", 0)


class _Config:
    env = ENV
    log_level = _str("LOG_LEVEL", "info")
    mongo = _Mongo
    api = _Api
    sputnik = _Sputnik
    worker = _Worker
    cabinet = _Cabinet
    gnivc = _Gnivc
    dadata = _Dadata
    ext = _Ext
    retention_days = _int("RETENTION_DAYS", 0)


config = _Config()
