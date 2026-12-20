"""Unit tests for double-envelope crypto, SOAP/XML handling, audit hashing, and Checkmk output."""

from __future__ import annotations

import base64
import re
from pathlib import Path

import pytest

from app.config import Settings
from app.crypto import DemoPKI, canonical_json, compute_audit_hash, sha256_hex
from app.metrics import build_checkmk_local_checks
from app.soap import (
    SoapParseError,
    build_accept_delivery_soap,
    parse_soap_request,
)

CHECKMK_LINE_RE = re.compile(r'^[0-3] "[^"]+" [^\s]+ .+$')


def test_double_envelope_roundtrip_and_tamper_detection(tmp_path: Path) -> None:
    pki = DemoPKI(tmp_path)
    payload = {
        "vorgangsId": "DEMO-FALL-TEST01",
        "fachinhalt": {"betreff": "Synthetischer Rundlauftest"},
    }
    inner = pki.seal_inner_envelope(payload)

    # Ciphertext must not contain plaintext payload
    assert "Synthetischer Rundlauftest" not in inner["cipherValueB64"]
    assert "DEMO-FALL-TEST01" not in canonical_json(inner)

    # Receiver can decrypt and verify Sender signature
    opened = pki.open_inner_envelope(inner)
    assert opened == payload

    # Outer transport signature verification
    digest = sha256_hex(canonical_json(inner))
    sig = pki.sign_transport_digest(digest)
    assert pki.verify_transport_digest(digest, sig) is True
    assert pki.verify_transport_digest(digest, "INVALID_" + sig[8:]) is False

    # Tampered ciphertext fails author signature verification
    bad_inner = dict(inner)
    raw = bytearray(base64.b64decode(bad_inner["cipherValueB64"]))
    raw[0] ^= 0xFF
    bad_inner["cipherValueB64"] = base64.b64encode(bytes(raw)).decode("ascii")
    with pytest.raises(Exception):
        pki.open_inner_envelope(bad_inner)


def test_soap_build_parse_and_xxe_block() -> None:
    xml = build_accept_delivery_soap(
        message_id="msg-test123",
        dialog_id="dlg-test456",
        originator="DE-TEST-ABSENDER-001",
        recipient_mailbox="postfach-dsrv-demo-01",
        service_key="urn:xoev-de:demo:service:sozial-testmeldung",
        xoev_standard="XÖV-Testnachricht 1.0",
        inner_sha256="a" * 64,
        transport_signature_b64="c2lnbmF0dXJl",
        encrypted_key_b64="a2V5",
        cipher_value_b64="Y2lwaGVy",
    )
    parsed = parse_soap_request(xml)
    assert parsed.operation == "AcceptDelivery"
    assert parsed.message_id == "msg-test123"
    assert parsed.recipient_mailbox == "postfach-dsrv-demo-01"
    assert parsed.inner_sha256 == "a" * 64

    xxe_payload = '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><soap:Envelope/>'
    with pytest.raises(SoapParseError):
        parse_soap_request(xxe_payload)

    with pytest.raises(SoapParseError):
        parse_soap_request("<soap:Envelope><soap:Body><osci:UnknownOp/></soap:Body></soap:Envelope>")


def test_audit_hash_chain_is_deterministic() -> None:
    prev = "0" * 64
    h1 = compute_audit_hash(prev, "ACCEPT_DELIVERY", "sender", "msg-1", "OK", "accepted")
    h2 = compute_audit_hash(prev, "ACCEPT_DELIVERY", "sender", "msg-1", "OK", "accepted")
    h_tampered = compute_audit_hash(prev, "ACCEPT_DELIVERY", "sender", "msg-1", "OK", "edited!")
    assert h1 == h2
    assert h1 != h_tampered


def test_checkmk_local_check_format_and_thresholds() -> None:
    settings = Settings.from_env()
    healthy = build_checkmk_local_checks(
        settings=settings,
        counts={"ACCEPTED": 1, "ACKNOWLEDGED": 3, "REJECTED": 0},
        certs=[{"role": "intermediary", "common_name": "CN=Demo", "days_remaining": 120.0, "simulated_expiry": False}],
        audit_result={"valid": True, "checked_entries": 5},
        pg_stats={"cache_hit_ratio_pct": 99.1, "connections": 3, "db_size_mb": 8.4},
        db_ok=True,
        readiness_degraded=False,
    )
    assert len(healthy) == 5
    for chk in healthy:
        assert chk["state"] == 0
        assert CHECKMK_LINE_RE.match(chk["line"]), f"Invalid Checkmk line: {chk['line']}"

    degraded = build_checkmk_local_checks(
        settings=settings,
        counts={"ACCEPTED": 12, "ACKNOWLEDGED": 0, "REJECTED": 1},
        certs=[{"role": "intermediary", "common_name": "CN=Demo", "days_remaining": 2.0, "simulated_expiry": True}],
        audit_result={"valid": False, "checked_entries": 5, "broken_at_seq": 3, "reason": "hash mismatch"},
        pg_stats={"cache_hit_ratio_pct": 70.0, "connections": 5, "db_size_mb": 8.4},
        db_ok=True,
        readiness_degraded=True,
    )
    states_by_service = {c["service"]: c["state"] for c in degraded}
    assert states_by_service["OSCI Intermediary Readiness"] == 2
    assert states_by_service["OSCI Mailbox Queue"] == 2
    assert states_by_service["OSCI Certificate Expiry"] == 2
    assert states_by_service["OSCI Audit Integrity"] == 2
    assert states_by_service["OSCI PostgreSQL Stats"] == 1
    for chk in degraded:
        assert CHECKMK_LINE_RE.match(chk["line"]), f"Invalid Checkmk line: {chk['line']}"
