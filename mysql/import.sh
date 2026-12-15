#!/bin/bash
set -e
# Импорт data.sql в тестовую БД.
# Требование: контейнер поднят (docker compose up -d в этом каталоге).
cd "$(dirname "$0")"

set -a
[ -f .env ] && . ./.env
set +a

DB="${MYSQL_DATABASE:-aperkon3_mday}"
docker compose exec -T mysql mysql -uroot -p"${MYSQL_ROOT_PASSWORD}" "${DB}" < data.sql
echo "OK: data.sql импортирован в ${DB}"
