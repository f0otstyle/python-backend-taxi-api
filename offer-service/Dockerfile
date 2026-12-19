# Сборка из КОРНЯ репозитория: docker build -f offer-service/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY offer-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY offer-service/app/ /app/

COPY error_handler.py logging_log.py schema_migration.py kafka_delivery.py microservice_runtime.py outbox_delivery.py /app/

COPY db_revisions/ /app/db_revisions/

EXPOSE 8002

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8002"]
