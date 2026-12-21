#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ARGOCD_VERSION="${ARGOCD_VERSION:-v3.6.7}"
ARGOCD_INSTALL_URL="https://raw.githubusercontent.com/argoproj/argo-cd/${ARGOCD_VERSION}/manifests/install.yaml"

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

echo "==> Ensuring argocd namespace exists..."
"${KUBECTL_CMD[@]}" create namespace argocd --dry-run=client -o yaml | "${KUBECTL_CMD[@]}" apply -f - >/dev/null

echo "==> Installing/updating Argo CD (server-side apply)..."
"${KUBECTL_CMD[@]}" apply --server-side --force-conflicts -f "${manifest}" >/dev/null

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
