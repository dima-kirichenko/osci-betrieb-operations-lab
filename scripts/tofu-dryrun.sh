#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}/iac/tofu"

echo "==> OpenTofu credential-free init & validate (dry-run mode)..."
tofu init -backend=false -input=false
tofu fmt -check -recursive
tofu validate
echo "==> OpenTofu validation succeeded (no Proxmox credentials required)."
