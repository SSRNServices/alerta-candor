#!/bin/sh
set -e

# Initialize DB schema, seed plugin_configs, and ensure admin users exist before workers fork
if [ -n "$ADMIN_USERS" ] && [ -n "$ADMIN_PASSWORD" ]; then
  alertad user --all --password "$ADMIN_PASSWORD" || true
else
  alertad users >/dev/null 2>&1 || true
fi

if [ "$1" = "gunicorn" ] && [ "$#" -eq 1 ]; then
  exec gunicorn \
    --bind 0.0.0.0:8080 \
    --workers "${GUNICORN_WORKERS:-4}" \
    --threads "${GUNICORN_THREADS:-2}" \
    --timeout "${GUNICORN_TIMEOUT:-60}" \
    --forwarded-allow-ips="*" \
    --access-logfile - \
    --error-logfile - \
    wsgi:app
fi

exec "$@"
