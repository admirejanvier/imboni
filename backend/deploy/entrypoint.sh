#!/bin/sh
# Container start-up: apply migrations, idempotent bootstraps, static files, then serve.
set -eu

python manage.py migrate --noinput
python manage.py bootstrap_access
python manage.py collectstatic --noinput

exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:8000 \
  --workers "${GUNICORN_WORKERS:-3}" \
  --timeout 60 \
  --access-logfile - \
  --forwarded-allow-ips "${GUNICORN_FORWARDED_ALLOW_IPS:-127.0.0.1}"
