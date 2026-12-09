# Preander — сервис-очередь сообщений

Приём контейнеров от Регистрации → обогащение → передача в Спутник двумя
связанными POST-запросами. Кабинет менеджера для просмотра/правки/повторной
отправки.

## Структура

- **`backend/`** — Python-бэкенд (FastAPI): API приёма, воркер, REST кабинета, скрипты.
- **`mongo/`** — MongoDB в Docker (изолированная, с auth, whitelist через SSH-туннель).
- **`apps/cabinet/`** — React SPA кабинета менеджера (проксирует `/api/cabinet` на API).

## Стек

- **Бэкенд:** Python 3.11+ · FastAPI + Pydantic v2 · Motor (async MongoDB) · httpx · bcrypt · PyJWT · uvicorn.
- **Фронт:** React 18 + Vite + TanStack Query + Zustand.
- **БД:** MongoDB 7 (Docker).

## Быстрый старт (Docker, весь проект)

Подробные инструкции — в README компонентов:

- **Бэкенд (dev/prod)** — [`backend/README.md`](backend/README.md)
- **MongoDB** — [`mongo/README.md`](mongo/README.md)

```bash
# 1. MongoDB (один раз: создать сеть + поднять БД)
docker network create preander-net 2>/dev/null || true
cd mongo && cp .env.example .env   # вписать пароли (или сгенерировать)
docker compose up -d

# 2. Бэкенд + кабинет (api + worker + cabinet)
cd ../backend && cp .env.dev .env   # заполнить INGEST_TOKEN, SPUTNIK_USER/PASS
docker compose up -d --build

# 3. Создать первого админа кабинета
docker compose exec api python scripts/seed_user.py admin <пароль> admin
```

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

## TODO

Незакрытые пункты — см. [`todo.md`](todo.md).
