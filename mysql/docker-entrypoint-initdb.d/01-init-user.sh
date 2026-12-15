#!/bin/bash
set -e

# Выполняется при ПЕРВОЙ инициализации БД (пустой volume).
# Создаёт прикладного пользователя с mysql_native_password — совместимость
# с aiomysql/PyMySQL без пакета cryptography. Креды — из env контейнера
# (APP_USER / APP_PASSWORD / MYSQL_DATABASE).
DB="${MYSQL_DATABASE:-aperkon3_mday}"
USER="${APP_USER:-preander}"
PASS="${APP_PASSWORD:?APP_PASSWORD не задан}"

mysql -uroot -p"${MYSQL_ROOT_PASSWORD}" <<EOF
CREATE USER IF NOT EXISTS '${USER}'@'%' IDENTIFIED WITH mysql_native_password BY '${PASS}';
GRANT ALL PRIVILEGES ON \`${DB}\`.* TO '${USER}'@'%';
FLUSH PRIVILEGES;
EOF
