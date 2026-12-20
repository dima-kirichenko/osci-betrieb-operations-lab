#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

PORT="${OSCI_PORT:-8080}"
BIND_HOST="${OSCI_BIND_HOST:-127.0.0.1}"
READY_URL="http://127.0.0.1:${PORT}/readyz"

if ! command -v docker >/dev/null 2>&1; then
  echo "ERROR: docker is not installed or not in PATH." >&2
  exit 1
fi

echo "==> Starting OSCI-Betrieb Operations Lab (PostgreSQL 16 + OSCI-Intermediär)..."
OSCI_BIND_HOST="${BIND_HOST}" OSCI_PORT="${PORT}" docker compose up -d --build

echo "==> Waiting for readiness probe at ${READY_URL} ..."
for i in $(seq 1 30); do
  if curl -fsS "${READY_URL}" >/dev/null 2>&1; then
    break
  fi
  if [[ "$i" -eq 30 ]]; then
    echo "ERROR: Service did not become ready in time. Recent logs:" >&2
    docker compose logs --tail=40 >&2
    exit 1
  fi
  sleep 1
done

echo ""
echo "================================================================="
echo "  OSCI-Betrieb Operations Lab is READY"
echo "  Web Ops Console : http://${BIND_HOST}:${PORT}"
echo "  SOAP Endpoint   : http://${BIND_HOST}:${PORT}/osci/soap"
echo "  Checkmk Checks  : http://${BIND_HOST}:${PORT}/api/checkmk"
echo "  Prometheus      : http://${BIND_HOST}:${PORT}/metrics"
echo "  Stop            : ./scripts/stop.sh"
echo "================================================================="
echo ""
echo "Current Checkmk Local Check output:"
curl -fsS "http://127.0.0.1:${PORT}/api/checkmk"
