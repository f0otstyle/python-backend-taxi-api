# Микросервисы taxi-api

Локальный Compose-файл — `docker-compose.yaml`. Он запускает шесть сервисов, PostgreSQL, Redis, Kafka и RabbitMQ. API слушают только loopback. Инфраструктурные порты доступны внутри Compose.

## Запуск в PowerShell

```powershell
$env:JWT_SECRET_KEY = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
docker compose -f docker-compose.yaml config --quiet
docker compose -f docker-compose.yaml up --build --wait --wait-timeout 240
```

Для повторной работы сохрани секрет в своём локальном окружении. Для существующего тома PostgreSQL или RabbitMQ используй учётные данные, с которыми он был создан. SQL из `infra/init-dbs/` выполняется при первом запуске пустого тома. Если в старом томе отсутствует одна из баз, её создаёт оператор PostgreSQL.

| API | Порт на хосте | Назначение |
|---|---:|---|
| Auth | 8001 | Регистрация, вход, `GET /auth/users/me` |
| Order | 8000 | Создание, история, отмена до назначения |
| Offer | 8002 | `GET /offers/{order_id}` для пассажира; `/health`, `/ready`, `/docs` |
| Driver | 8003 | Статус, координаты, персональные офферы |
| Ride | 8004 | Чтение, начало, отмена после назначения и завершение поездки |
| Payment | 8081 | Карта и баланс пассажира |

Все пользовательские API принимают Bearer-токен. На локальном стенде включи
`ALLOW_TEST_DRIVER_REGISTRATION=true` и вызови `POST /drivers` с полями
`name` и `car`. Профиль привязывается к аккаунту из токена и начинает
в статусе `offline`. Повторная регистрация того же аккаунта получает
`409`. По умолчанию тестовая регистрация выключена. В рабочем окружении
профиль создаёт оператор и связывает `drivers.auth_user_id` с аккаунтом.

Для карты используй `POST /pay/create_card`, для тестового пополнения —
`POST /pay/top-up` с полем `money`, для баланса — `GET /pay/balance`.
Идентификатор аккаунта сервис берёт из Bearer-токена.

`GET /offers/{order_id}` показывает записи поиска для заказа пассажира.
`GET /drivers/offers/me` показывает персональные офферы профиля водителя.
Ответ `202` на принятие
означает, что заявка записана. Окончательный статус — `assigned` или
`rejected`. Поездку можно прочитать через `GET /taxi/{order_id}/ride`,
после чего вызвать `start` и `finish`. Статус оплаты виден в заказе
как `completed` или `payment_failed`.

## Миграции и эксплуатация

У каждой БД своя версия в `alembic_version`. Для обновления локального Compose миграция запускается перед readiness. Она останавливается на исторических дублях платежей, поездок или активных назначений. Перед повтором сверь их и разреши расхождения в данных. Для старых строк auth без email нужно восстановить проверенное соответствие аккаунтам. Email из нового запроса сам по себе такого соответствия не устанавливает.

Для управляемого развёртывания запускай миграцию перед API, с правами владельца схемы. Пример для `order_db`:

```powershell
docker compose -f docker-compose.yaml run --rm --no-deps -e AUTO_MIGRATE_SCHEMA=true order-service python -m schema_migration
```

Установи `AUTO_MIGRATE_SCHEMA=false` в окружении API после миграции. Сервисы проверят версию схемы при запуске. Для внешнего стенда назначь отдельные PostgreSQL-роли для каждой базы. Compose принимает `AUTH_DB_USER` и `AUTH_DB_PASSWORD` для auth, а также пары с префиксами `ORDER`, `OFFER`, `DRIVER`, `RIDE` и `PAYMENT`. Роли приложения нужны права на таблицы своей БД и чтение `alembic_version`. Запускай миграцию ролью владельца схемы. Секреты передавай из хранилища, на входе используй TLS.

Фиксированный тариф стенда задаёт `FLAT_TRIP_PRICE`, по умолчанию 350.00. Ручное пополнение включается только тестовым флагом `ALLOW_TEST_TOPUP=true`.

Для диагностики проверяй `/ready`. Внутренний `/metrics` у воркеров отдаёт количество неопубликованных строк и возраст самой старой. В Kafka смотри lag, в RabbitMQ глубину очередей ошибок. Kafka сохраняет в `taxi.invalid-events` позицию ошибочного события без его тела. Повторный запуск по исходной позиции возможен в пределах срока хранения исходного топика. Постоянная ошибка БД останавливает продвижение offset, пока воркер восстанавливается.

`kafka-init` создаёт топики один раз за запуск и завершается с кодом `0`.
Предупреждение про точки и подчёркивания касается имён метрик Kafka.
Точка подключения сервисов — `kafka:9092` внутри Compose.

```powershell
docker compose -f docker-compose.yaml exec kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 --describe --all-groups
docker compose -f docker-compose.yaml exec rabbitmq rabbitmqctl list_queues name messages_ready messages_unacknowledged
```

## Проверки

Для тестов без инфраструктуры установи зависимости `payment-service/requirements.txt`, `pytest` и `httpx`. Запусти из корня:

```powershell
python -m pytest -q tests/microservices
```

Для сквозного прогона используй отдельное имя проекта и тестовые порты.
Основная поездка регистрирует водителя и пассажира через HTTP.

```powershell
$env:TAXI_COMPOSE_PROJECT = 'taxi-e2e-local-' + (Get-Date -Format 'yyyyMMddHHmmss')
$env:ALLOW_TEST_TOPUP = 'true'
$env:ALLOW_TEST_DRIVER_REGISTRATION = 'true'
$env:FLAT_TRIP_PRICE = '350.00'
$env:AUTH_PORT = '18001'
$env:ORDER_PORT = '18000'
$env:OFFER_PORT = '18002'
$env:DRIVER_PORT = '18003'
$env:RIDE_PORT = '18004'
$env:PAYMENT_PORT = '18081'
docker compose --project-name $env:TAXI_COMPOSE_PROJECT -f docker-compose.yaml up --build --wait --wait-timeout 240
$env:TAXI_E2E = '1'
python -m pytest -q tests/microservices/test_trip_e2e.py
docker compose --project-name $env:TAXI_COMPOSE_PROJECT -f docker-compose.yaml down -v
```

Тестовый workflow собирает сервисы на PR и проверяет реальный сценарий поездки, гонки назначения, отмену и отказ списания. Тестовые тома в CI удаляются вместе с окружением.
