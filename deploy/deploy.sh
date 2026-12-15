#!/usr/bin/env bash
# Деплой/откат Preander на VPS.
#   ./deploy/deploy.sh          # git pull -> выкатить образ по HEAD main
#   ./deploy/deploy.sh <sha>    # откат/выкат конкретного образа (immutable)
#
# Ожидаемый расклад на сервере: клон репозитория в /opt/preander,
# рядом с docker-compose.prod.yml лежит .env (секреты, chmod 600, не в git).
set -euo pipefail

cd "$(dirname "$0")/.."

# Синхронизируем compose/deploy.sh с main (deploy-key с read-only доступом)
git pull --ff-only

TAG="${1:-$(git rev-parse HEAD)}"

if grep -q '^IMAGE_TAG=' .env 2>/dev/null; then
  sed -i "s|^IMAGE_TAG=.*|IMAGE_TAG=${TAG}|" .env
else
  printf 'IMAGE_TAG=%s\n' "${TAG}" >> .env
fi

docker compose pull
docker compose up -d --remove-orphans
docker image prune -f

echo "deployed ${TAG}"
