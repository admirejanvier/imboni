# Imboni backend image.
# NOTE: written without access to Docker on the development machine; build and
# test it in CI or on a Docker host before relying on it.
FROM python:3.14-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod

WORKDIR /app

COPY requirements.txt requirements-prod.txt ./
RUN pip install --upgrade pip && pip install -r requirements-prod.txt

COPY . .

# Unprivileged runtime user; media directory is the only writable app path.
RUN useradd --system --uid 10001 --home /app imboni \
    && mkdir -p /app/media /app/staticfiles \
    && chown -R imboni:imboni /app/media /app/staticfiles
USER imboni

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/').status==200 else 1)"

ENTRYPOINT ["sh", "/app/deploy/entrypoint.sh"]
