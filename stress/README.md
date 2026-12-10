# Стресс-тест ingest API

Отправляет регистрации из XML-дампа `http_logs` на `POST /api/v1/requests`.

## Установка

```bash
cd stress
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # подставить INGEST_URL, XML_FILE, THREADS, INGEST_TOKEN
```

## Запуск

```bash
python3 load_test.py                     # конфиг из .env
python3 load_test.py --file ./big.xml --threads 16 --repeat 2
```

Параметры CLI перекрывают `.env`: `--file`, `--url`, `--threads`, `--repeat`,
`--token`, `--log`.

## Как собирается запрос

Из XML берутся строки с полями `model_id`, `url`, `body`. Строки группируются по
`model_id` (= `reg_id`):

- `url` оканчивается на `/api/rest/request/create` → `body` кладётся в `main`;
- `url` оканчивается на `/api/rest/dbrain/request` → `body["service_answer"]`
  кладётся в `dbrain.service_answer`.

Итог: `{"reg_id": model_id, "main": {...}, "dbrain": {"service_answer": {...}}}`.

## Лог

JSONL (одна строка = один обмен), удобно читать `cat`/`grep`/`jq`:

```json
{"ts": "...", "reg_id": 1285028, "request": {"method": "POST", "url": "...", "headers": {...}, "body": {...}}, "response": {"status": 201, "body": {...}}, "duration_ms": 42, "error": null}
```

- `response == null` + `error` заполнено → сетевая ошибка;
- токен в логе маскируется (`***`).

## Примечание

У ingest есть rate-limit по IP (`INGEST_RATE_LIMIT_MAX`) — при большом N
часть ответов будет `429`, это нормально и видно в статистике.
