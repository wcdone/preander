# Preander — MongoDB (Docker)

Отдельный контейнер MongoDB для сервиса preander. Располагается изолированно от
`backend/`, общается с ним по внутренней docker-сети `preander-net`.

## Безопасность (3 уровня)

1. **Auth в Mongo** — включён `--auth`: root-юзер + прикладной юзер `preander`
   с правами `readWrite` только на БД `preander`. Без кредов вход невозможен.
2. **Порт не торчит наружу** — `27017` публикуется только на `127.0.0.1`
   (loopback). Для интернета MongoDB закрыта физически.
3. **Whitelist внешних IP** — через SSH-туннель, а не прямой доступ к порту.

## Первый запуск

```bash
cd ~/src/preander/mongo
cp .env.example .env          # вписать/сгенерировать пароли
docker network create preander-net   # если сети ещё нет
docker compose up -d
```

При первом старте (пустой volume) entrypoint создаёт root-юзера и app-юзера
`preander` (скрипт `docker-entrypoint-initdb.d/01-init-user.sh`).

## Как подключаться

### Бэкенд (Docker)

Из `backend/docker-compose.yml` — по сети, hostname `mongo`:

```
mongodb://preander:${MONGO_APP_PASSWORD}@mongo:27017/preander?authSource=preander
```

### Локальный сервер (mongosh / Compass на хосте)

```bash
mongosh "mongodb://preander:ПАРОЛЬ@127.0.0.1:27017/preander?authSource=preander"
```

Root (администрирование):

```bash
mongosh "mongodb://root:ПАРОЛЬ@127.0.0.1:27017/admin"
```

### Whitelist-машина (удалённый доступ) — SSH-туннель

Mongo не слушает внешний порт, поэтому доступ только через SSH-порт-форвард.
На машине, которой разрешён доступ, выполняем:

```bash
ssh -N -L 27017:127.0.0.1:27017 user@<server-ip>
```

После этого локально (на той же машине) mongosh / Compass цепляется к
`mongodb://preander:ПАРОЛЬ@localhost:27017/preander?authSource=preander`.

Двойная защита: туннель не поднимется без SSH-доступа (ключи/пароль), а внутри
Mongo дополнительно требует app-креды. Сама Mongo в интернет не выходит.

## Смена паролей

- **app-юзер** (`preander`): из root-сессии:
  ```js
  db.getSiblingDB('preander').changeUserPassword('preander', 'НОВЫЙ_ПАРОЛЬ');
  ```
- **root**: `db.changeUserPassword('root', 'НОВЫЙ_ПАРОЛЬ');` в БД `admin`.
- Не забыть обновить `MONGO_APP_PASSWORD` в `.env` бэкенда после смены.

## Полный сброс (удалить все данные и пересоздать)

```bash
docker compose down -v
docker compose up -d
```

## Примечание

Образ `mongo:7`. Если нужен конкретный патч-релиз — замени на `mongo:7.0.x`.
