# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Create dedicated non-root user (matches Kubernetes securityContext UID 10001)
RUN groupadd --gid 10001 osci \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin osci \
    && mkdir -p /var/lib/osci/runtime \
    && chown -R 10001:10001 /var/lib/osci

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=10001:10001 app/ /app/app/
COPY --chown=10001:10001 monitoring/ /app/monitoring/

USER 10001:10001

EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--no-server-header"]
