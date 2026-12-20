#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

BACKUP_DIR="${REPO_ROOT}/backups"
mkdir -p "${BACKUP_DIR}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
DB_NAME="${POSTGRES_DB:-osci_demo}"
DB_USER="${POSTGRES_USER:-osci_app}"
OUT_FILE="${BACKUP_DIR}/${DB_NAME}_${TS}.sql.gz"

echo "==> Creating compressed PostgreSQL dump: ${OUT_FILE}"
docker compose exec -T postgres pg_dump -U "${DB_USER}" -d "${DB_NAME}" --clean --if-exists | gzip > "${OUT_FILE}"
sha256sum "${OUT_FILE}" > "${OUT_FILE}.sha256"

echo "==> Verifying gzip integrity and checksum..."
gzip -t "${OUT_FILE}"
sha256sum -c "${OUT_FILE}.sha256"
ls -lh "${OUT_FILE}" "${OUT_FILE}.sha256"
