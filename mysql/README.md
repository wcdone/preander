# Preander — MySQL (тестовая БД сервиса регистрации, Docker)

Тестовый аналог внешней БД сервиса регистрации (`aperkon3_mday`, MySQL 8.4) —
для локальной разработки/отладки ext-воркера. Аналог `mongo/`, общается с
бэкендом по внутренней docker-сети `preander-net`.

## Первый запуск

```bash
cd ~/src/preander/mysql
cp .env.example .env          # dev-пароли уже прописаны (preander-dev), менять не нужно
docker network create preander-net   # если сети ещё нет
docker compose up -d
```

При первом старте (пустой volume) entrypoint создаёт БД `aperkon3_mday` и
прикладного пользователя `preander` (скрипт `docker-entrypoint-initdb.d/01-init-user.sh`).

## Импорт тестовых данных

1. Положи схему и данные в `data.sql` (файл в `.gitignore`).
2. Выполни: `./import.sh` (контейнер должен быть поднят).

## Как подключаться

- Бэкенд на хосте (локально): `EXT_DB_HOST=127.0.0.1`, порт `3306`.
- Бэкенд в Docker (docker-compose): hostname `mysql` (сеть `preander-net`).

```
mysql -h 127.0.0.1 -P 3306 -u preander -p aperkon3_mday
```

## Полный сброс (удалить данные и пересоздать)

```bash
docker compose down -v
docker compose up -d
```

## Примечание

Образ `mysql:8.4` (паритет с продом 8.4.4). Прикладной юзер создаётся с
`mysql_native_password` — иначе aiomysql/PyMySQL без `cryptography` не сможет
подключиться к `caching_sha2_password` (нужен RSA-обмен).
