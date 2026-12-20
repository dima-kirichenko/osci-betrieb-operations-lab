#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${OSCI_BASE_URL:-http://127.0.0.1:8080}"

pretty() {
  if command -v jq >/dev/null 2>&1; then
    if [[ $# -gt 0 ]]; then
      jq "$1"
    else
      jq .
    fi
  else
    python3 -c '
import json, sys
data = json.load(sys.stdin)
keys_arg = sys.argv[1].strip()
if keys_arg.startswith("{") and keys_arg.endswith("}"):
    keys = [k.strip() for k in keys_arg[1:-1].split(",") if k.strip()]
    data = {k: data.get(k) for k in keys}
print(json.dumps(data, indent=2, ensure_ascii=False))
' "${1:-}"
  fi
}

echo "1) Health / Readiness:"
curl -fsS "${BASE_URL}/readyz" | pretty

echo ""
echo "2) Sending valid signed XÖV test message (AcceptDelivery):"
curl -fsS -X POST "${BASE_URL}/api/demo/send" \
  -H "Content-Type: application/json" \
  -d '{"note":"CLI Demo-Zustellung"}' | pretty '{accepted, state, message_id, dialog_id, receipt_sha256}'

echo ""
echo "3) Fetching & decrypting as Receiver (FetchDelivery + ACK):"
curl -fsS -X POST "${BASE_URL}/api/demo/fetch" | pretty '{fetched, message_id, state, decrypted_by_receiver}'

echo ""
echo "4) Sending tampered signature (expected: REJECTED / OSCI-ERR-4012):"
curl -fsS -X POST "${BASE_URL}/api/demo/send-invalid" | pretty '{accepted, state, error_code, error_detail}'

echo ""
echo "5) Simulating expiring certificate (CRIT = 3 days):"
curl -fsS -X POST "${BASE_URL}/api/faults" \
  -H "Content-Type: application/json" \
  -d '{"action":"cert_crit"}' | pretty

echo ""
echo "6) Checkmk Local Check output during simulated incident:"
curl -fsS "${BASE_URL}/api/checkmk"

echo ""
echo "7) Resetting simulated faults:"
curl -fsS -X POST "${BASE_URL}/api/faults" \
  -H "Content-Type: application/json" \
  -d '{"action":"reset"}' | pretty

echo ""
echo "8) Verifying SHA-256 audit hash-chain:"
curl -fsS -X POST "${BASE_URL}/api/audit/verify" | pretty
