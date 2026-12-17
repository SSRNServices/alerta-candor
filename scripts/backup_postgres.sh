#!/usr/bin/env bash
set -euo pipefail

# Automated PostgreSQL backup script for Alerta.
# Daily cron example (02:00 UTC/local):
# 0 2 * * * /opt/alerta-stack/scripts/backup_postgres.sh >> /var/log/alerta-backup.log 2>&1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

if [ -n "${ENV_FILE:-}" ] && [ -f "$ENV_FILE" ]; then
  DOTENV_PATH="$ENV_FILE"
  DEFAULT_BACKUP_DIR="${REPO_DIR}/backups"
elif [ -f "/opt/alerta-stack/.env" ]; then
  DOTENV_PATH="/opt/alerta-stack/.env"
  DEFAULT_BACKUP_DIR="/opt/alerta-stack/backups"
elif [ -f "${REPO_DIR}/.env" ]; then
  DOTENV_PATH="${REPO_DIR}/.env"
  DEFAULT_BACKUP_DIR="${REPO_DIR}/backups"
else
  echo "[$(date -Is)] ERROR: Could not locate .env file at /opt/alerta-stack/.env or ${REPO_DIR}/.env" >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "$DOTENV_PATH"
set +a

: "${POSTGRES_USER:?POSTGRES_USER must be set in $DOTENV_PATH}"
: "${POSTGRES_DB:?POSTGRES_DB must be set in $DOTENV_PATH}"

BACKUP_DIR="${BACKUP_DIR:-$DEFAULT_BACKUP_DIR}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

BACKUP_FILE="$BACKUP_DIR/alerta_$(date +%Y%m%d_%H%M%S).sql.gz"
cleanup_on_error() {
  rm -f "$BACKUP_FILE"
}
trap cleanup_on_error ERR

umask 077
docker exec alerta-postgres pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" | gzip > "$BACKUP_FILE"
chmod 600 "$BACKUP_FILE"
trap - ERR

# Prune backups older than RETENTION_DAYS
find "$BACKUP_DIR" -maxdepth 1 -type f -name 'alerta_*.sql.gz' -mtime +"$RETENTION_DAYS" -delete

echo "[$(date -Is)] Backup completed: ${BACKUP_FILE} (retention=${RETENTION_DAYS}d)"
