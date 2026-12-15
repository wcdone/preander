# Деплой Preander на VPS (GitHub Actions → GHCR → VPS)

Топология: VPS крутит `api` + `worker` + `cabinet` в Docker. Mongo — на отдельной
машине, доступ по приватному IP провайдера. Host nginx терминирует TLS.

Цепочка: **PR → CI (pytest + build) → merge в main → сборка 3 образов в GHCR →
SSH на VPS → `compose pull && up -d`**. Откат — переключение `IMAGE_TAG` на старый SHA.

---

## 1. Разово: подготовка VPS

```bash
# docker + compose plugin
curl -fsSL https://get.docker.com | sh

# отдельный deploy-юзер (не root), в группу docker
useradd -m -s /bin/bash deploy
usermod -aG docker deploy

# swap (чтобы не OOM при pull/restart)
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
```

## 2. Разово: клон репо + доступ к GHCR

Под `deploy`:

```bash
sudo -u deploy -H bash -lc '
  mkdir -p ~/.ssh && chmod 700 ~/.ssh
  # deploy-key (read-only) для git pull — положить в ~/.ssh/id_ed25519
  ssh-keyscan github.com >> ~/.ssh/known_hosts
  git clone git@github.com:wcdone/preander.git /opt/preander

  # доступ к приватным образам GHCR (PAT с scope read:packages, НЕ хранить в Actions)
  docker login ghcr.io -u wcdone
'
```

Создать `/opt/preander/.env` из шаблона и вписать реальные секреты:

```bash
cp /opt/preander/deploy/.env.prod.example /opt/preander/.env
chmod 600 /opt/preander/.env
vim /opt/preander/.env   # реальные пароли, MONGO_URI -> приватный IP Mongo
```

## 3. Mongo на отдельной машине

- Подключение по **приватному IP провайдера**, НЕ публичному.
- Mongo: `--auth` включён, `bindIp` = приватный интерфейс, фаервол — только IP VPS.
- Prod `MONGO_URI` в `.env` на VPS:
  ```
  MONGO_URI=mongodb://preander:PASSWORD@<private-ip>:27017/preander?authSource=preander
  ```
- Бэкапы — отдельный cron на Mongo-машине (`mongodump` + ретеншн).

## 4. GitHub: Environments и секреты

`Settings → Environments → production`:

- Protection rule: **required reviewer** (approval перед прод-деплоем).
- Secrets:
  - `VPS_HOST` — IP/домен VPS
  - `VPS_USER` — `deploy`
  - `VPS_SSH_KEY` — приватный ключ (deploy-юзер может только `git pull` + `docker compose`)
  - `VPS_SSH_PORT` — если не 22 (опционально)

GHCR-пуш идёт по `GITHUB_TOKEN` (автоматически, `packages: write` — уже в workflow).

## 5. Первый деплой

```bash
cd /opt/preander
./deploy/deploy.sh
```

Дальше каждый push в `main` деплоит автоматически.

## 6. Откат

```bash
cd /opt/preander
./deploy/deploy.sh <старый-sha>   # immutable-образ, тег = SHA коммита
```

## 7. Host nginx + TLS

Конфиг — `deploy/nginx-preander.conf`. Положить в `/etc/nginx/sites-available/preander`,
симлинк в `sites-enabled`, `nginx -t && systemctl reload nginx`.

Сертификат кладётся отдельно (`/etc/nginx/ssl/fullchain.pem`, `privkey.pem`),
затем раскомментировать блок `443 ssl` и редирект `80 → 443`.

Порты контейнеров открыты только на loopback (`127.0.0.1:3000` / `127.0.0.1:3001`),
наружу — только host nginx.

## Hardening (рекомендуется)

- Пиннинг action'ов по SHA (см. коммит-хеши в marketplace) или `step-security/harden-runner`.
- Скан образов trivy/grype в CI перед пушем.
- Dependabot на `python`/`npm`/`docker` (базовые образы).
- Алерты на healthcheck'и (uptime-kuma) + логи в journald/Loki.
