#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

if [[ "${1:-}" == "--clean" ]]; then
  echo "==> Stopping stack and removing volumes..."
  docker compose down -v
else
  echo "==> Stopping stack (keeping PostgreSQL data volume)..."
  docker compose down
fi
