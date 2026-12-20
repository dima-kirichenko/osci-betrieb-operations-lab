"""Live integration tests against a running local OSCI-Betrieb Operations Lab.

Run with:
    OSCI_RUN_LIVE_TESTS=1 pytest tests/test_live_integration.py
"""

from __future__ import annotations

import os
import re

import httpx
import pytest

BASE_URL = os.environ.get("OSCI_BASE_URL", "http://127.0.0.1:8080")
CHECKMK_LINE_RE = re.compile(r'^[0-3] "[^"]+" [^\s]+ .+$')

pytestmark = pytest.mark.skipif(
    os.environ.get("OSCI_RUN_LIVE_TESTS") != "1",
    reason="Set OSCI_RUN_LIVE_TESTS=1 to run against live Docker Compose stack.",
)


def test_live_end_to_end_flow_and_fault_simulation() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        # 1. Health & Readiness
        assert client.get("/healthz").status_code == 200
        ready = client.get("/readyz")
        assert ready.status_code == 200
        assert ready.json()["ready"] is True

        # 2. Dashboard HTML loads offline
        html = client.get("/")
        assert html.status_code == 200
        assert "OSCI-Betrieb Operations Lab" in html.text

        # 3. Reset any prior faults
        assert client.post("/api/faults", json={"action": "reset"}).status_code == 200

        # 4. Valid double-envelope send + inspect (no plaintext leaked!) + fetch/decrypt
        send_resp = client.post("/api/demo/send", json={"note": "pytest-integration-secret-check"})
        assert send_resp.status_code == 200
        send_data = send_resp.json()
        assert send_data["accepted"] is True
        msg_id = send_data["message_id"]

        detail = client.get(f"/api/messages/{msg_id}").json()
        assert "pytest-integration-secret-check" not in str(detail)

        # Drain accepted messages until we receive our test payload (or confirm roundtrip)
        fetched_found = False
        for _ in range(15):
            f_resp = client.post("/api/demo/fetch").json()
            if not f_resp["fetched"]:
                break
            if f_resp["message_id"] == msg_id:
                assert f_resp["state"] == "ACKNOWLEDGED"
                assert f_resp["decrypted_by_receiver"]["fachinhalt"]["betreff"] == "pytest-integration-secret-check"
                fetched_found = True
                break
        assert fetched_found, "Sent message was not fetched and decrypted."

        # 5. Tampered outer signature is rejected
        bad = client.post("/api/demo/send-invalid").json()
        assert bad["accepted"] is False
        assert bad["state"] == "REJECTED"
        assert bad["error_code"] == "OSCI-ERR-4012"

        # 6. Fault injection triggers Checkmk CRIT & /readyz 503, then reset recovers
        assert client.post("/api/faults", json={"action": "cert_crit"}).status_code == 200
        assert client.post("/api/faults", json={"action": "readiness_degrade"}).status_code == 200
        assert client.get("/readyz").status_code == 503

        cmk_text = client.get("/api/checkmk").text.strip()
        lines = cmk_text.splitlines()
        assert len(lines) == 5
        for line in lines:
            assert CHECKMK_LINE_RE.match(line), f"Bad Checkmk line: {line}"
        assert any(line.startswith('2 "OSCI Certificate Expiry"') for line in lines)
        assert any(line.startswith('2 "OSCI Intermediary Readiness"') for line in lines)

        # Reset & verify recovery
        assert client.post("/api/faults", json={"action": "reset"}).status_code == 200
        assert client.get("/readyz").status_code == 200

        # 7. Prometheus /metrics & Audit hash-chain integrity
        metrics_resp = client.get("/metrics")
        assert metrics_resp.status_code == 200
        assert "osci_audit_chain_valid 1.0" in metrics_resp.text

        audit = client.post("/api/audit/verify").json()
        assert audit["valid"] is True

        # 8. SOAP endpoint rejects XXE payloads
        xxe = client.post(
            "/osci/soap",
            content='<!DOCTYPE x [<!ENTITY a "b">]><soap:Envelope/>',
            headers={"Content-Type": "text/xml"},
        )
        assert xxe.status_code == 400
