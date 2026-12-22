#!/usr/bin/env bash
# Daily Postgres backup script (gzip-compressed SQL dump with 14-day retention).
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
DB_USER="${POSTGRES_USER:-helix}"
DB_NAME="${POSTGRES_DB:-helix}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/helix-${STAMP}.sql.gz"

mkdir -p "${BACKUP_DIR}"
docker compose exec -T postgres pg_dump -U "${DB_USER}" -d "${DB_NAME}" --clean --if-exists | gzip > "${OUT_FILE}"
find "${BACKUP_DIR}" -name "helix-*.sql.gz" -mtime +"${RETENTION_DAYS}" -delete
echo "Backup written: ${OUT_FILE}"
