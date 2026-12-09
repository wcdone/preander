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

## Быстрый старт

Подробные инструкции — в README компонентов:

- **Бэкенд (dev/prod)** — [`backend/README.md`](backend/README.md)
- **MongoDB** — [`mongo/README.md`](mongo/README.md)

Коротко (dev):

```bash
# 1. MongoDB
cd mongo && docker compose up -d

# 2. Бэкенд (api + worker)
cd ../backend && docker compose up --build

# 3. Кабинет (dev-режим, прокси /api -> :3000)
cd ../apps/cabinet && npm install && npm run dev
```

## Статусная модель

`новая → подготовка → трансформация → отправка → заявка создана → заявка обогащена`
+ ошибки: `ошибка подготовки`, `ошибка трансформации`, `ошибка валидации спутник`,
`ошибка передачи в спутник`, `дубль в спутнике`, ручной рестарт через
`повторная подготовка`.

## TODO

Незакрытые пункты — см. [`todo.md`](todo.md).
