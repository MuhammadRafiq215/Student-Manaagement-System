#!/usr/bin/env bash
set -euo pipefail

# Free Render services do not support a separate pre-deploy command.
# Apply schema migrations at startup for this single-instance starter deploy.
# manage.py automatically selects DATABASE_URL_UNPOOLED for migrations.
python manage.py migrate --noinput

exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-10000}" \
  --workers 1 \
  --threads 2 \
  --timeout 120
