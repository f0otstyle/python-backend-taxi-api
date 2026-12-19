# Taxi API

Микросервисный бэкенд для заказа такси. Контур состоит из `auth-service`,
`order-service`, `offer-service`, `driver-service`, `ride-service` и
`payment-service`. Каждый сервис работает со своей базой PostgreSQL.

Команды локального запуска, миграций и тестов собраны в
[MICROSERVICES.md](MICROSERVICES.md). Compose-конфигурация находится в
[`docker-compose.yaml`](docker-compose.yaml), а проверка микросервисов — в
[`microservices.yaml`](.github/workflows/microservices.yaml).
