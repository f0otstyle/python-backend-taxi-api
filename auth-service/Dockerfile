# Сборка из КОРНЯ репозитория: docker build -f auth-service/Dockerfile .
# (в образ кладутся и общие модули error_handler.py / logging_log.py,
#  которые сервис импортирует плоскими импортами)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY auth-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# плоская структура импортов: uvicorn запускается из папки с кодом
COPY auth-service/app/ /app/

# общие модули уровня репозитория
COPY error_handler.py logging_log.py schema_migration.py microservice_runtime.py /app/

COPY db_revisions/ /app/db_revisions/

EXPOSE 8001

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]
