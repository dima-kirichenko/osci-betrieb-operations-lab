#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

echo "==> 1. Docker Compose config check"
docker compose config -q
echo "    OK"

echo "==> 2. Python syntax check"
python3 -m compileall -q app monitoring tests
echo "    OK"

echo "==> 3. Kubernetes Kustomize render checks"
if command -v kubectl >/dev/null 2>&1; then
  kubectl kustomize k8s/overlays/dev >/dev/null
  kubectl kustomize k8s/overlays/prod-ref >/dev/null
  echo "    OK (dev + prod-ref rendered cleanly)"
else
  echo "    SKIP (kubectl not found)"
fi

echo "==> 3b. K8s DB init ConfigMap sync check"
./scripts/sync-k8s-db-init.sh --check

echo "==> 4. OpenTofu credential-free validation"
if command -v tofu >/dev/null 2>&1; then
  ./scripts/tofu-dryrun.sh
else
  echo "    SKIP (tofu not found)"
fi

echo "==> 5. Ansible syntax check"
if command -v ansible-playbook >/dev/null 2>&1; then
  (cd iac/ansible && ansible-playbook -i inventory/hosts.example.yml --syntax-check playbooks/site.yml)
  echo "    OK"
else
  echo "    SKIP (ansible-playbook not found — enter 'nix develop' to run)"
fi

echo "==> 6. Secret & private key hygiene scan"
python3 - <<'PY'
from pathlib import Path
import re
import sys

repo = Path(".")
skip_dirs = {".git", ".terraform", "__pycache__", ".pytest_cache", "runtime", "backups"}
patterns = [
    ("PEM private key", re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY")),
    ("Proxmox API token UUID", re.compile(r"=[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")),
]
hits = []
for p in repo.rglob("*"):
    if any(part in skip_dirs for part in p.parts) or not p.is_file():
        continue
    if p.suffix in {".png", ".jpg", ".gz", ".pyc"}:
        continue
    try:
        text = p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    for label, pat in patterns:
        if pat.search(text):
            if "xxxxxxxx" in text and label == "Proxmox API token UUID":
                continue
            hits.append(f"{p}: {label}")
if hits:
    print("SECRET SCAN FAILED:\n" + "\n".join(hits), file=sys.stderr)
    sys.exit(1)
print("    OK (no private keys or Proxmox API tokens found)")
PY

echo "==> All configured validation checks passed."
