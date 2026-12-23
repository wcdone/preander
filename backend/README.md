# Preander — Python backend

Python-версия бэкенда сервиса-очереди (паритет 1:1 с Node-версией в `../apps`,
`../packages`). Приём контейнеров от Регистрации → обогащение → передача в
Спутник двумя связанными POST-запросами. REST для кабинета менеджера.

## Стек

Python 3.11+ · FastAPI + Pydantic v2 · Motor (async MongoDB) · httpx · bcrypt ·
PyJWT · uvicorn.

## Окружения

| Окружение | ENV          | Спутник (SPUTNIK_BASE_URL) |
|-----------|--------------|----------------------------|
| dev       | development  | `https://md.sptnk.co`      |
| prod      | production   | `https://lk2.moneyday.su`  |

Запросы к Спутнику (`base` + путь):
- create — `POST {SPUTNIK_BASE_URL}/api/rest/request/create`
- dbrain — `POST {SPUTNIK_BASE_URL}/api/rest/dbrain/request`

Файлы конфигурации:
- `.env.dev` — dev-окружение (Спутник `md.sptnk.co`);
- `.env.prod` — prod-окружение (Спутник `lk2.moneyday.su`);
- `.env` — активный (создаётся копированием одного из двух, в `.gitignore`).

Если `SPUTNIK_BASE_URL` не задан, он выводится из `ENV` (`development` →
`md.sptnk.co`, `production` → `lk2.moneyday.su`). Явный `SPUTNIK_BASE_URL` в
`.env` всегда имеет приоритет (например, для staging).

## Структура

```
app/
  config.py      # .env-параметры + вывод base_url по ENV
  logger.py      # логирование
  statuses.py    # статусная модель (паритет со status.ts)
  models.py      # pydantic-схемы + валидация входного контейнера
  validation.py  # валидация тела create (main) по формату Спутника
  db.py          # Motor, connect/close, ensure_indexes (вкл. TTL)
  repository.py  # ingest/claim/release/update/versioned-update/write_log/cleanup
  sputnik.py     # httpx + Basic auth + логирование + sanitize заголовков
  gnivc.py       # клиент ГНИВЦ (ИНН); шаг getINN пока отключён в цепочке
  dadata.py      # Дадата: suggest/clean + маппинг + валидация адресов
  transforms.py  # реестр функций трансформации (validate_create_request + noop)
  pipeline.py    # build_create/build_dbrain/process_request
  metrics.py     # Prometheus-метрики
  api/main.py    # FastAPI: приём (/api/v1) + кабинет (/api/cabinet) + /metrics
  worker.py      # asyncio-цикл claim, параллельная обработка
  ext/           # ext-воркер: импорт заявок из внешней MySQL (worker, container, statuses)
scripts/
  seed_user.py      # создание/обновление пользователя кабинета
  cleanup.py        # очистка старых заявок
  resend_stuck.py   # массовая повторная отправка зависших/ошибочных заявок
prometheus/
  alerts.yml     # алерты (рост очереди, ошибки Спутника)
tests/
docker/
  Dockerfile.api / Dockerfile.worker / Dockerfile.extworker
docker-compose.yml
```

## API приёма (Регистрация → сервис)

Регистрация отправляет клиентские данные одним POST-запросом.

**Endpoint:** `POST /api/v1/requests`

**Auth:** whitelist IP + токен.
- заголовок `Authorization: Bearer <INGEST_TOKEN>`;
- IP клиента должен быть в `INGEST_IP_WHITELIST` (пусто = проверка отключена, dev).

### Контейнер (тело запроса)

Полный пример — [`examples/container.json`](examples/container.json) (данные анонимизированы).

```bash
# можно сразу использовать как тело запроса:
curl -X POST http://localhost:3000/api/v1/requests \
  -H "Authorization: Bearer ${INGEST_TOKEN}" \
  -H "Content-Type: application/json" \
  -d @examples/container.json
```

Поля:
- `reg_id` — **обязательное**, число, уникальный id заявки от Регистрации (ключ идемпотентности);
- `main` — **обязательное**, объект-анкета (тело запроса `create` в Спутник — как есть);
- `dbrain.service_answer` — необязательно, результаты распознавания (тело запроса `dbrain`);
- `schema_version` — необязательно, строка версии схемы.

### Пример запроса

```bash
curl -X POST http://localhost:3000/api/v1/requests \
  -H "Authorization: Bearer ${INGEST_TOKEN}" \
  -H "Content-Type: application/json" \
  -d @examples/container.json
```

### Ответ

```json
{ "status": "accepted", "request_id": "660c9f...", "duplicate": false }
```

- `201` — заявка создана (`duplicate: false`);
- `200` — дубль: такой `reg_id` уже принят, заявка не перезаписывается (`duplicate: true`).

### Коды ошибок

| Код | Смысл |
|-----|-------|
| 400 | невалидный JSON |
| 401 | нет/неверный токен |
| 403 | IP не в whitelist |
| 413 | тело больше `INGEST_MAX_BODY_BYTES` |
| 422 | не прошёл схему (нет `reg_id`/`main`, неверные типы) |
| 429 | rate limit превышен |
| 500 | внутренняя ошибка (Mongo недоступен) |

Ошибка возвращается в виде `{"error":{"code":"...","message":"..."}}`.

## Запуск — dev

### Локально (без Docker)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.dev .env            # заполнить INGEST_TOKEN, SPUTNIK_USER/PASS

# терминал 1 — API на :3000
uvicorn app.api.main:app --host 0.0.0.0 --port 3000
# терминал 2 — воркер
python -m app.worker
# терминал 3 — ext-воркер (импорт из внешней MySQL, EXT_DB_* из .env.dev)
python -m app.ext.worker
```

Требуется MongoDB на `MONGO_URI` (по умолчанию `mongodb://localhost:27017`).
ext-воркеру дополнительно нужна внешняя MySQL (см. `../mysql/`) — `EXT_DB_*` в `.env`.

### Docker

```bash
cd backend
cp .env.dev .env
docker compose up --build
```

Поднимает четыре сервиса: `api` (:3000), `worker`, `ext-worker` (импорт из
внешней MySQL), `cabinet` (:3001, nginx раздаёт React SPA и проксирует `/api/` на api).

> `ext-worker` читает тестовую MySQL (`../mysql/`): в Docker — по сети
> (`EXT_DB_HOST=mysql` переопределён в `docker-compose.yml`), локально — `127.0.0.1`.

- Кабинет (админка): http://localhost:3001
- API health: http://localhost:3000/health

## Запуск — prod

```bash
cd backend
cp .env.prod .env            # задать реальные секреты и whitelist IP
docker compose up -d --build
# масштабирование воркеров:
docker compose up -d --scale worker=3
```

Кабинет в prod так же раздаётся сервисом `cabinet` на `:3001`.

Воркер обрабатывает до `WORKER_CONCURRENCY` заявок параллельно (в одном
процессе). При пиках поднимай либо `WORKER_CONCURRENCY`, либо число реплик
(`--scale worker=N`).

Перед prod обязательно задать в `.env.prod`: `INGEST_TOKEN`,
`INGEST_IP_WHITELIST`, `SPUTNIK_USER/PASS`, `CABINET_JWT_SECRET`,
`CABINET_IP_WHITELIST`.

## Пользователи кабинета

Роли: `admin` (полный доступ + управление пользователями) и `manager`
(просмотр/правка/отправка заявок, без управления пользователями).

### Локально

```bash
# админ
python scripts/seed_user.py admin <пароль> admin
# менеджер
python scripts/seed_user.py manager1 <пароль> manager
```

Третий аргумент — роль (по умолчанию `manager`). Если юзер с таким логином уже
есть — скрипт обновит пароль и роль.

### Docker

```bash
# админ
docker compose exec api python scripts/seed_user.py admin <пароль> admin
# менеджер
docker compose exec api python scripts/seed_user.py manager1 <пароль> manager
```

Стек должен быть запущен (`docker compose up -d`). Дальше пользователей можно
создавать уже из UI кабинета (страница «Пользователи», доступна только `admin`).

## Очистка старых заявок

Удаляет заявки старше `RETENTION_DAYS` дней (и их логи). `RETENTION_DAYS=0` —
очистка отключена.

Два механизма:
1. **Автоматический (TTL-индексы).** При старте (`ensure_indexes`) на
   `requests.created_at` и `logs.created_at` создаются TTL-индексы с
   `expireAfterSeconds = RETENTION_DAYS * 86400` (если `RETENTION_DAYS > 0`).
   Mongo сама удаляет старые документы фоновым процессом.
2. **Ручной/по cron (`scripts/cleanup.py`)** — каскадное удаление:
   сначала логи по `request_id`, затем сами заявки.

```bash
# локально
python scripts/cleanup.py

# docker
cd backend && docker compose exec api python scripts/cleanup.py
```

Пример cron (раз в сутки, на хосте/виртуалке с доступом к Mongo):

```cron
0 3 * * * cd /path/to/backend && .venv/bin/python scripts/cleanup.py
```

## Метрики (Prometheus)

API отдаёт метрики на `GET /metrics` (без auth):

- `preander_ingest_total{result}` — счётчик приёма (`created`/`duplicate`);
- `preander_queue_size` — заявок в очереди на обработку (`новая` + `повторная подготовка`);
- `preander_requests_by_status{status}` — заявок по каждому статусу;
- `preander_sputnik_error_total` — заявок в статусах ошибок Спутника
  (`ошибка валидации/передачи`, `дубль`).

Гейджи пересчитываются из Mongo при каждом scrape. Алерты — в
[`prometheus/alerts.yml`](prometheus/alerts.yml) (рост очереди, ошибки Спутника).

Для `uvicorn`/API метрики на том же порту (`:3000`), для воркера — счётчики
обработки в логах. В проде `/metrics` обычно закрывают от внешних сетей
(whitelist на уровне фаервола/nginx), Prometheus ходит по внутренней сети.

## Кабинет (React SPA)

Исходники — в `../apps/cabinet`. В Docker раздаётся сервисом `cabinet` (nginx на
`:3001`, проксирует `/api/` на api-контейнер). Для разработки фронта:

```bash
cd ../apps/cabinet && npm install && npm run dev   # Vite на :5173, прокси /api -> :3000
```

## Тесты

```bash
cd backend
source .venv/bin/activate   # если venv уже создан
pip install -e ".[dev]"      # установить dev-зависимости (pytest, pytest-asyncio)
pytest
```

Тесты запускаются локально (нужен venv + dev-зависимости). В Docker-образ
они не входят.
