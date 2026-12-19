-- Отдельная БД под каждый микросервис (database-per-service).
-- Выполняется postgres-образом ТОЛЬКО при первой инициализации пустого
-- volume pg_data. Если volume уже создан — docker volume rm taxi-micro_pg_data
-- (осторожно: удалит данные).
CREATE DATABASE auth_db;
CREATE DATABASE order_db;
CREATE DATABASE offer_db;
CREATE DATABASE driver_db;
CREATE DATABASE payment_db;
CREATE DATABASE ride_db;
