# Preander — сервис-очередь сообщений

Приём контейнеров от Регистрации → обогащение → передача в Спутник (`md.sptnk.co`)
двумя связанными POST-запросами. Кабинет менеджера для просмотра/правки/повторной отправки.

## Архитектура

```
Регистрация ──(API, whitelist IP + токен)──► API приёма (Fastify)
                                              │
                                              ▼
                                        MongoDB (requests + logs + users)
                                              ▲
                                        (atomic claim)
                                      ┌─────┴──────┐
                                      ▼            ▼
                                   Воркер #1 ... Воркер #N
                                      └─────┬──────┘
                                            ▼ (Basic auth)
                                        Спутник md.sptnk.co
                                              ▲
                                        Кабинет менеджера (React SPA)
```

Три процесса + Mongo:
- **API приёма** — `apps/api`: принимает контейнер, кладёт в БД, отвечает `request_id`.
- **Воркер** — `apps/worker`: claim → трансформация → create → dbrain.
- **Кабинет** — `apps/cabinet`: React SPA, список/карточка/редактирование/повторная отправка.
- **Shared** — `packages/shared`: типы, конфиг, Mongo-модели, HTTP-клиент Спутника, конвейер.

## Стек

Node.js 22 + TypeScript · Fastify · MongoDB (официальный драйвер) · React + Vite + TanStack Query + Zustand · pino · Docker.

## Быстрый старт (локально)

```bash
cp .env.example .env          # заполнить секреты
npm install
npm run dev:api               # терминал 1 — API на :3000
npm run dev:worker            # терминал 2 — воркер
npm run dev:cabinet           # терминал 3 — SPA на :5173 (прокси /api -> :3000)
```

Требуется запущенный MongoDB на `mongodb://localhost:27017`.

Создать пользователя кабинета:

```bash
npm run seed:user -- admin secret123 manager
```

Очистка старых заявок (по `RETENTION_DAYS`):

```bash
npm run cleanup
```

## Docker

```bash
cp .env.example .env
docker compose up --build
# масштабирование воркеров:
docker compose up --scale worker=3
```

## Конфигурация

Все параметры — через переменные окружения (см. `.env.example`):
таймауты, число попыток, lease, whitelist IP, Basic-креды Спутника, лимиты.

## Статусная модель

`новая → подготовка → трансформация → отправка → заявка создана → заявка обогащена`
+ ошибки: `ошибка подготовки`, `ошибка трансформации`, `ошибка валидации спутник`,
`ошибка передачи в спутник`, ручной рестарт через `повторная подготовка`.

## TODO

Незакрытые пункты и заглушки — см. [`todo.md`](todo.md).
