# TODO — что осталось

Сервис мигрирован с Node (`packages/shared`, `scripts/*.ts`) на Python
(`backend/app`, `scripts/*.py`). Ниже — только незакрытое.

## Функциональность

1. **Загрузка фотографий в кабинете** (ТЗ §7/§12.8). Предпросмотр есть
   (`GET /api/cabinet/scans/preview` — бэкенд стримит файл по ссылке с IP
   бэкенда), но multipart-загрузка файлов (формат, лимиты, хранение) не
   реализована.

## Инфраструктура / DevOps

2. **CI/CD** — пайплайн (lint + typecheck + pytest + сборка образов) не настроен.

## Открытые вопросы к владельцу Спутника (не закрыть самим)

3. **At-least-once дедуп create при потере ответа.** Детект дубля работает
   (HTTP 2xx/4xx + `status:0` + `errortext` «уже существует» → статус
   `дубль в спутнике`). Но при дубле `id`/`peopleMainId` = `null` — после
   потерянного ответа create восстановить их для dbrain автоматически нельзя,
   только вручную из кабинета. Вопрос владельцу: есть ли метод поиска уже
   созданной заявки по `reg_id` (или паспорту/телефону), чтобы достать
   `creditrequest_id` и довести до dbrain без ручного вмешательства.

## Бэклог

- **Форма редактирования addresses в кабинете.** В `ContainerForm.tsx`
  коллекция `addresses` не выведена (есть только основные поля, вложенные
  объекты `lids`/`card`/`device_info` и коллекции `services`/`scans`). Нужно
  добавить add/remove для адресов: `index`, `address_type`, `region_short`,
  `region_name`, `region`, `area_*`, `city_*`, `place_*`, `street_*`, `house`,
  `house_guid`, `corpus`, `building`, `flat`.

## Ext-worker — следующие задачи (после реализации воркера)

- **Трансформация стандартизации адреса перед валидацией.** Ext-воркер
  сохраняет сырые адреса (`address_reg`/`address_residence`) в `main.addresses`
  как `{address_type, raw, region_name}`. Нужна функция трансформации в
  `transforms.py`, которая выполняется **перед** `validate_create_request` и
  стандартизует адрес через существующий `POST /api/cabinet/dadata/clean`
  (FIAS-иды, `index`, `region_short`, `house`). DaData в воркере не зовём:
  сервис может быть недоступен — контейнер обязан записаться и без
  стандартизации. Отдельная задача, в рамки ext-воркера не входит.

- **Маппинг типов фото подтверждён**: `9→1`, `34→34`, `36→36`, прочие — identity.
  Реализуется в ext-воркере (`sputnik_scan_type()`).

- **Прод-развёртывание ext-worker** (отдельный заход, ветка `feature/cicd-deploy`):
  сервис `ext-worker` в `docker-compose.prod.yml` (образ `ghcr.io/wcdone/preander-extworker:${IMAGE_TAG}`,
  `env_file: .env`, без хардкода `EXT_DB_HOST`), `EXT_DB_*` в прод-`.env` (хост облачной MySQL),
  сборка + пуш образа в CI. Туда же: `logging:`-ротация (max-size/max-file) — в dev-compose есть,
  в prod-compose нет (иначе прод-логи растут без лимита).
