#!/usr/bin/env bash
# Restore a Postgres backup created by deploy/backup_postgres.sh.
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "Usage: $0 <path/to/helix-YYYYMMDDTHHMMSSZ.sql.gz>" >&2
  exit 1
fi

BACKUP_FILE="$1"
DB_USER="${POSTGRES_USER:-helix}"
DB_NAME="${POSTGRES_DB:-helix}"

if [ ! -f "${BACKUP_FILE}" ]; then
  echo "Backup file not found: ${BACKUP_FILE}" >&2
  exit 1
fi

gunzip -c "${BACKUP_FILE}" | docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U "${DB_USER}" -d "${DB_NAME}"
echo "Restore complete from: ${BACKUP_FILE}"
