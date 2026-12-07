#!/usr/bin/env bash
set -euo pipefail

# Free Render services do not support a separate pre-deploy command.
# Validate private environment settings before touching the production database.
# The checker reports variable names only and never prints credential values.
python check_deployment.py

# Apply schema migrations with the direct/unpooled database endpoint.
python manage.py migrate --noinput

exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-10000}" \
  --workers 1 \
  --threads 2 \
  --timeout 120
