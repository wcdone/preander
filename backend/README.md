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
  models.py      # pydantic-схемы + validate_container
  db.py          # Motor, connect/close, ensure_indexes
  repository.py  # ingest/claim/release/update/versioned-update/write_log
  sputnik.py     # httpx + Basic auth + логирование + sanitize заголовков
  transforms.py  # реестр функций трансформации (noop + реестр)
  pipeline.py    # build_create/build_dbrain/process_request
  api/main.py    # FastAPI: приём (/api/v1) + кабинет (/api/cabinet)
  worker.py      # asyncio-цикл claim
scripts/
  seed_user.py   # создание/обновление пользователя кабинета
  cleanup.py     # очистка старых заявок
tests/
docker/
  Dockerfile.api / Dockerfile.worker
docker-compose.yml
```

## API приёма (Регистрация → сервис)

Регистрация отправляет клиентские данные одним POST-запросом.

**Endpoint:** `POST /api/v1/requests`

**Auth:** whitelist IP + токен.
- заголовок `Authorization: Bearer <INGEST_TOKEN>`;
- IP клиента должен быть в `INGEST_IP_WHITELIST` (пусто = проверка отключена, dev).

### Контейнер (тело запроса)

```json
{
  "reg_id": 1283863,
  "main": {
    "product": "R001",
    "creditsum": 20000,
    "creditterm": 30,
    "surname": "Тихонов",
    "name": "Валерий",
    "midname": "Сергеевич",
    "phone": "79501662702",
    "email": null,
    "series": "9424",
    "number": "211676",
    "docdate": "2025-02-27T00:00:00+07:00",
    "docorg": "МВД ПО УДМУРТСКОЙ РЕСП.",
    "birthplace": "с. Алнаши",
    "birthdate": "2004-09-21T00:00:00+07:00",
    "gender": 1,
    "smscode": "44503",
    "addresses": [
      {
        "index": "427793",
        "address_type": 0,
        "region_name": "Удмуртская респ",
        "city_name": "Можга",
        "street_name": "Кирова",
        "house": "42"
      }
    ],
    "typework": 8,
    "salary": 53000,
    "lids": {
      "utm_source": "mobile-googleplay",
      "lid_status": "taken_given"
    },
    "account": { "type": "sbp" },
    "device_info": {
      "user_agent": "Mozilla/5.0 ...",
      "ip_address": "78.85.5.165"
    },
    "scans": [
      { "type": 1, "path": "https://api.moneyday.su/api/v1/get_photo_from_s3/1283863/1" }
    ]
  },
  "dbrain": {
    "service_answer": {
      "dbrain": { "photos": [] }
    }
  }
}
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
  -d @container.json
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
```

Требуется MongoDB на `MONGO_URI` (по умолчанию `mongodb://localhost:27017`).

### Docker

```bash
cd backend
cp .env.dev .env
docker compose up --build
```

Поднимает три сервиса: `api` (:3000), `worker`, `cabinet` (:3001, nginx раздаёт
React SPA и проксирует `/api/` на api).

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
очистка отключена (ничего не делает).

```bash
# локально
python scripts/cleanup.py

# docker
docker compose exec api python scripts/cleanup.py
```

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
