#!/usr/bin/env python3
"""Стресс-тест ingest API сервиса-очереди.

Читает XML-дамп http_logs (поля model_id / url / body), собирает контейнеры
и шлёт POST {INGEST_URL} в N потоков. Каждый запрос и его ответ пишутся
в JSONL-лог (одна строка = один обмен).

Сборка контейнера:
  - reg_id                 = model_id
  - main                   = body строки с url .../request/create
  - dbrain.service_answer  = body["service_answer"] строки с url .../dbrain/request
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from xml.etree import ElementTree

import requests
from dotenv import load_dotenv

CREATE_URL_SUFFIX = "/api/rest/request/create"
DBRAIN_URL_SUFFIX = "/api/rest/dbrain/request"

_log_lock = threading.Lock()
_tls = threading.local()


def _session() -> requests.Session:
    """Свой Session на поток (connection reuse)."""
    if not hasattr(_tls, "session"):
        _tls.session = requests.Session()
    return _tls.session


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _mask_headers(headers: dict) -> dict:
    return {k: ("***" if k.lower() == "authorization" else v) for k, v in headers.items()}


def _safe_json(text: str):
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text


def load_config(argv: list[str]) -> dict:
    load_dotenv()

    p = argparse.ArgumentParser(description="Стресс-тест ingest API")
    p.add_argument("--file", default=None, help="путь к XML-дампу (перекрывает XML_FILE)")
    p.add_argument("--url", default=None, help="URL приёма (перекрывает INGEST_URL)")
    p.add_argument("--threads", type=int, default=None, help="число потоков (перекрывает THREADS)")
    p.add_argument("--repeat", type=int, default=None, help="сколько раз отправить каждую регистрацию (перекрывает REPEAT)")
    p.add_argument("--token", default=None, help="ingest-токен (перекрывает INGEST_TOKEN)")
    p.add_argument("--log", default=None, help="файл лога (перекрывает LOG_FILE)")
    args = p.parse_args(argv)

    cfg = {
        "url": args.url or os.getenv("INGEST_URL", "").strip(),
        "file": args.file or os.getenv("XML_FILE", "").strip(),
        "threads": args.threads if args.threads is not None else int(os.getenv("THREADS", "4")),
        "repeat": args.repeat if args.repeat is not None else int(os.getenv("REPEAT", "1")),
        "token": args.token if args.token is not None else os.getenv("INGEST_TOKEN", "").strip(),
        "log": (args.log or os.getenv("LOG_FILE", "").strip()) or _default_log_name(),
    }

    errors = []
    if not cfg["url"]:
        errors.append("INGEST_URL не задан")
    if not cfg["file"] or not os.path.isfile(cfg["file"]):
        errors.append(f"XML-файл не найден: {cfg['file']!r}")
    if cfg["threads"] < 1:
        errors.append("THREADS должен быть >= 1")
    if cfg["repeat"] < 1:
        errors.append("REPEAT должен быть >= 1")
    if errors:
        p.error("; ".join(errors))

    return cfg


def _default_log_name() -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), f"stress-{stamp}.log")


def parse_xml(path: str) -> dict[int, dict]:
    """Возвращает {model_id: {"create": body|None, "dbrain": body|None}}."""
    root = ElementTree.parse(path).getroot()
    grouped: dict[int, dict] = {}

    for row in root.iter("row"):
        fields = {}
        for f in row.findall("field"):
            fields[f.get("name")] = (f.text or "").strip()
        if not ("model_id" in fields and "url" in fields and "body" in fields):
            continue

        mid = int(fields["model_id"])
        url = fields["url"]
        try:
            body = json.loads(fields["body"])
        except json.JSONDecodeError as e:
            print(f"[warn] model_id={mid}: не JSON в body ({e})", file=sys.stderr)
            continue

        g = grouped.setdefault(mid, {"create": None, "dbrain": None})
        if url.endswith(CREATE_URL_SUFFIX):
            g["create"] = body
        elif url.endswith(DBRAIN_URL_SUFFIX):
            g["dbrain"] = body

    return grouped


def build_container(model_id: int, group: dict) -> dict:
    dbrain: dict = {}
    if group.get("dbrain"):
        dbrain = {"service_answer": group["dbrain"].get("service_answer")}
    return {
        "reg_id": model_id,
        "main": group.get("create") or {},
        "dbrain": dbrain,
    }


def send_one(cfg: dict, container: dict, reg_id: int) -> dict:
    headers = {"Content-Type": "application/json"}
    if cfg["token"]:
        headers["Authorization"] = f"Bearer {cfg['token']}"

    req_log = {
        "method": "POST",
        "url": cfg["url"],
        "headers": _mask_headers(headers),
        "body": container,
    }
    started = time.monotonic()

    try:
        resp = _session().post(cfg["url"], json=container, headers=headers, timeout=30)
        duration_ms = int((time.monotonic() - started) * 1000)
        return {
            "ts": _now_iso(),
            "reg_id": reg_id,
            "request": req_log,
            "response": {"status": resp.status_code, "body": _safe_json(resp.text)},
            "duration_ms": duration_ms,
            "error": None,
        }
    except requests.RequestException as e:
        duration_ms = int((time.monotonic() - started) * 1000)
        return {
            "ts": _now_iso(),
            "reg_id": reg_id,
            "request": req_log,
            "response": None,
            "duration_ms": duration_ms,
            "error": str(e),
        }


def write_log_entry(log_file, entry: dict) -> None:
    with _log_lock:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def main(argv: list[str]) -> int:
    cfg = load_config(argv)

    grouped = parse_xml(cfg["file"])
    if not grouped:
        print("В XML не найдено строк с нужными url", file=sys.stderr)
        return 1

    registrations = [
        (mid, build_container(mid, g)) for mid, g in grouped.items()
        if g.get("create") is not None
    ]
    missing = [mid for mid, g in grouped.items() if g.get("create") is None]
    if missing:
        print(f"[warn] model_id без create-строки, пропущены: {missing}", file=sys.stderr)

    tasks = registrations * cfg["repeat"]

    print(f"Регистраций: {len(registrations)}, повторов: {cfg['repeat']} "
          f"→ всего запросов: {len(tasks)}")
    print(f"Потоков: {cfg['threads']}, URL: {cfg['url']}")
    print(f"Лог: {cfg['log']}")
    print("-" * 60)

    codes: dict[int, int] = {}
    errors = 0
    total_ms = 0

    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=cfg["threads"]) as ex:
        futures = {
            ex.submit(send_one, cfg, container, mid): mid
            for mid, container in tasks
        }
        done = 0
        for fut in as_completed(futures):
            entry = fut.result()
            write_log_entry(cfg["log"], entry)
            done += 1

            if entry["response"] is not None:
                codes[entry["response"]["status"]] = codes.get(entry["response"]["status"], 0) + 1
            else:
                errors += 1
            total_ms += entry["duration_ms"]

            if done % 100 == 0:
                print(f"  ... {done}/{len(tasks)}")

    elapsed = time.monotonic() - started

    print("-" * 60)
    print("Статистика:")
    print(f"  всего:         {len(tasks)}")
    for code in sorted(codes):
        print(f"  HTTP {code}:        {codes[code]}")
    if errors:
        print(f"  сетевые ошибки: {errors}")
    print(f"  время:         {elapsed:.2f}s")
    print(f"  скорость:      {len(tasks) / elapsed:.1f} req/s" if elapsed else "  скорость: n/a")
    if len(tasks):
        print(f"  среднее время: {total_ms / len(tasks):.0f} ms/запрос")
    print(f"  лог:           {cfg['log']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
