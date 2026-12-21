#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
DEFAULT_ARGOCD_VERSION="v3.6.7"
DEFAULT_ARGOCD_INSTALL_SHA256="d66136c93d0bb5af563e5dc784dfdf1276e13a2e2dbcd559454c84ebebcfbb04"
ARGOCD_VERSION="${ARGOCD_VERSION:-${DEFAULT_ARGOCD_VERSION}}"
ARGOCD_INSTALL_SHA256="${ARGOCD_INSTALL_SHA256:-${DEFAULT_ARGOCD_INSTALL_SHA256}}"
ARGOCD_INSTALL_URL="https://raw.githubusercontent.com/argoproj/argo-cd/${ARGOCD_VERSION}/manifests/install.yaml"

if [[ "${ARGOCD_VERSION}" != "${DEFAULT_ARGOCD_VERSION}" && "${ARGOCD_INSTALL_SHA256}" == "${DEFAULT_ARGOCD_INSTALL_SHA256}" ]]; then
  echo "ERROR: set ARGOCD_INSTALL_SHA256 explicitly when overriding ARGOCD_VERSION" >&2
  exit 2
fi

if [[ -n "${KUBECTL:-}" ]]; then
  read -r -a KUBECTL_CMD <<< "${KUBECTL}"
elif command -v kubectl >/dev/null 2>&1 && kubectl cluster-info >/dev/null 2>&1; then
  KUBECTL_CMD=(kubectl)
elif command -v k3s >/dev/null 2>&1; then
  if [[ "${EUID}" -eq 0 ]]; then
    KUBECTL_CMD=(k3s kubectl)
  else
    KUBECTL_CMD=(sudo -n k3s kubectl)
  fi
else
  echo "ERROR: no working kubectl found; set KUBECTL=... or run where cluster access exists" >&2
  exit 1
fi

if ! "${KUBECTL_CMD[@]}" get nodes >/dev/null 2>&1; then
  echo "ERROR: kubectl cannot reach the cluster (${KUBECTL_CMD[*]} get nodes failed)" >&2
  exit 1
fi

manifest="$(mktemp)"
trap 'rm -f "${manifest}"' EXIT

echo "==> Downloading Argo CD ${ARGOCD_VERSION} manifest..."
curl -fsSL "${ARGOCD_INSTALL_URL}" -o "${manifest}"

echo "==> Verifying manifest checksum..."
actual_sha256="$(sha256sum "${manifest}" | awk '{print $1}')"
if [[ "${actual_sha256}" != "${ARGOCD_INSTALL_SHA256}" ]]; then
  echo "ERROR: Argo CD ${ARGOCD_VERSION} manifest checksum mismatch" >&2
  echo "  expected: ${ARGOCD_INSTALL_SHA256}" >&2
  echo "  actual:   ${actual_sha256}" >&2
  exit 1
fi

echo "==> Ensuring argocd namespace exists..."
"${KUBECTL_CMD[@]}" create namespace argocd --dry-run=client -o yaml | "${KUBECTL_CMD[@]}" apply -f - >/dev/null

echo "==> Installing/updating Argo CD (server-side apply)..."
"${KUBECTL_CMD[@]}" apply --server-side --force-conflicts -f "${manifest}" >/dev/null

echo "==> Applying Argo CD command parameters (HTTP behind local port-forward)..."
"${KUBECTL_CMD[@]}" apply -f "${REPO_ROOT}/gitops/argocd/argocd-cmd-params-cm.yaml"
"${KUBECTL_CMD[@]}" -n argocd rollout restart deployment/argocd-server >/dev/null

echo "==> Waiting for Argo CD rollouts..."
"${KUBECTL_CMD[@]}" -n argocd rollout status deployment/argocd-server --timeout=180s
"${KUBECTL_CMD[@]}" -n argocd rollout status deployment/argocd-repo-server --timeout=180s
"${KUBECTL_CMD[@]}" -n argocd rollout status statefulset/argocd-application-controller --timeout=180s

echo "==> Applying GitOps bootstrap manifests..."
"${KUBECTL_CMD[@]}" apply -f "${REPO_ROOT}/gitops/argocd/argocd-cm-healthcheck.yaml"
"${KUBECTL_CMD[@]}" apply -f "${REPO_ROOT}/gitops/argocd/root-app.yaml"

echo "==> Done. Root Application status:"
"${KUBECTL_CMD[@]}" -n argocd get application osci-ops-lab-root 2>/dev/null || true
cat <<'EOF_NEXT'

Useful commands:
  kubectl -n argocd get applications
  kubectl -n argocd port-forward svc/argocd-server 8443:443
  kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d
EOF_NEXT
