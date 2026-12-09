#!/bin/bash
set -e

# Выполняется при ПЕРВОЙ инициализации БД (auth ещё не включён).
# Создаёт прикладного пользователя с правами readWrite только на БД preander.
# Креды читаются из переменных окружения контейнера (APP_USER / APP_PASSWORD).
DB="${MONGO_INITDB_DATABASE:-preander}"

mongosh --quiet <<EOF
db = db.getSiblingDB('${DB}');
db.createUser({
  user: '${APP_USER}',
  pwd: '${APP_PASSWORD}',
  roles: [{ role: 'readWrite', db: '${DB}' }]
});
EOF
