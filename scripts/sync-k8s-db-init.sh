#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
INIT_SQL="${REPO_ROOT}/db/init.sql"
CONFIGMAP="${REPO_ROOT}/k8s/base/db-init-configmap.yaml"

CHECK_MODE=false
case "${1:-}" in
  "") ;;
  --check) CHECK_MODE=true ;;
  *)
    echo "Usage: $0 [--check]" >&2
    exit 2
    ;;
esac

if [[ ! -f "${INIT_SQL}" ]]; then
  echo "ERROR: missing ${INIT_SQL}" >&2
  exit 1
fi

tmp="$(mktemp)"
trap 'rm -f "${tmp}"' EXIT

{
  cat <<'EOF_HEADER'
apiVersion: v1
kind: ConfigMap
metadata:
  name: osci-db-init
  namespace: osci-lab
  labels:
    app.kubernetes.io/name: osci-postgres
data:
  init.sql: |
EOF_HEADER
  awk '{ if (length($0) > 0) print "    " $0; else print "" }' "${INIT_SQL}"
} > "${tmp}"

if [[ "${CHECK_MODE}" == "true" ]]; then
  if [[ ! -f "${CONFIGMAP}" ]]; then
    echo "ERROR: missing ${CONFIGMAP}; run $0" >&2
    exit 1
  fi
  if ! diff -u "${CONFIGMAP}" "${tmp}"; then
    echo "ERROR: k8s/base/db-init-configmap.yaml is out of sync with db/init.sql; run $0" >&2
    exit 1
  fi
  echo "OK: k8s/base/db-init-configmap.yaml matches db/init.sql"
else
  install -m 0644 "${tmp}" "${CONFIGMAP}"
  echo "Updated k8s/base/db-init-configmap.yaml from db/init.sql"
fi
