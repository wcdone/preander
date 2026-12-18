# Preander — сервис-очередь сообщений

Приём контейнеров от Регистрации → обогащение → передача в Спутник двумя
связанными POST-запросами. Кабинет менеджера для просмотра/правки/повторной
отправки.

## Структура

- **`backend/`** — Python-бэкенд (FastAPI): API приёма, воркер, ext-воркер, REST кабинета, скрипты.
- **`mongo/`** — MongoDB в Docker (изолированная, с auth, whitelist через SSH-туннель).
- **`mysql/`** — тестовая MySQL (внешняя БД регистрации, источник ext-воркера) в Docker.
- **`apps/cabinet/`** — React SPA кабинета менеджера (проксирует `/api/cabinet` на API).

## Стек

- **Бэкенд:** Python 3.11+ · FastAPI + Pydantic v2 · Motor (async MongoDB) · httpx · bcrypt · PyJWT · uvicorn.
- **Фронт:** React 18 + Vite + TanStack Query + Zustand.
- **БД:** MongoDB 7 (Docker).

## Быстрый старт (Docker, весь проект)

Подробные инструкции — в README компонентов:

- **Бэкенд (dev/prod)** — [`backend/README.md`](backend/README.md)
- **MongoDB** — [`mongo/README.md`](mongo/README.md)
- **MySQL (тестовая)** — [`mysql/README.md`](mysql/README.md)

```bash
# 1. Сеть + MongoDB
docker network create preander-net 2>/dev/null || true
cd mongo && cp .env.example .env   # dev-пароли уже прописаны, менять не нужно
docker compose up -d

# 2. Тестовая MySQL (БД aperkon3_mday + юзер preander) — источник ext-воркера
cd ../mysql && cp .env.example .env   # dev-пароль уже прописан (preander-dev)
docker compose up -d
#   опционально: наполнить data.sql (схема + INSERT-ы) и залить в БД:
#   ./import.sh

# 3. Бэкенд + кабинет + ext-воркер (api + worker + ext-worker + cabinet)
cd ../backend && cp .env.dev .env   # INGEST_TOKEN, SPUTNIK_USER/PASS — задать реальные
docker compose up -d --build

# 4. Создать первого админа кабинета
docker compose exec api python scripts/seed_user.py admin <пароль> admin
```

> **ext-воркер** (сервис `ext-worker`) читает тестовую MySQL по сети Docker
> (`EXT_DB_HOST=mysql` переопределён в `backend/docker-compose.yml`); при запуске
> на хосте (`python -m app.ext.worker`) — `127.0.0.1` из `.env.dev`.

Готово:

- **Кабинет (админка)** — http://localhost:3001 (nginx раздаёт SPA, проксирует `/api/` на api)
- **API health** — http://localhost:3000/health
- **Логин кабинета (REST)** — `POST http://localhost:3000/api/cabinet/login`

Кабинет теперь входит в `docker compose` (сервис `cabinet`), отдельно `npm run dev`
нужен только для разработки фронта (см. ниже).

## Запуск фронта в dev-режиме (разработка кабинета)

```bash
cd apps/cabinet && npm install && npm run dev   # Vite на :5173, прокси /api -> :3000
```

## Статусная модель

`новая → подготовка → трансформация → отправка → заявка создана → заявка обогащена`
+ ошибки: `ошибка подготовки`, `ошибка трансформации`, `ошибка валидации спутник`,
`ошибка передачи в спутник`, `дубль в спутнике`, ручной рестарт через
`повторная подготовка`.

### Соответствие статусов основного пути и ext-воркера

| Основной путь | Ext-воркер |
|---|---|
| новая | Черновик |
| заявка создана | заявка создана ext |
| заявка обогащена | заявка обогащена ext |
| ошибка валидации спутник | ошибка валидации спутник ext |
| ошибка передачи в спутник | ошибка передачи в спутник ext |
| дубль в спутнике | дубль в спутнике ext |
| — | внешняя система не завершила обработку ext |

Статус ext-воркера определяется по `http_logs` внешней БД (обмен create/dbrain
с Спутником); `worker_status` внешней системы (`draft`, `queued`, `delayed`,
`processing`, `created`, `stopped`) в Mongo не хранится и в кабинете не отображается.

## TODO

Незакрытые пункты — см. [`todo.md`](todo.md).
