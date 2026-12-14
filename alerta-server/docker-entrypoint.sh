#!/bin/sh
set -e

if [ -n "$ADMIN_USERS" ] && [ -n "$ADMIN_PASSWORD" ]; then
  alertad user --all --password "$ADMIN_PASSWORD" || true
fi

exec "$@"
