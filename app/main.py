"""FastAPI application for the OSCI-Betrieb Operations Lab."""

from __future__ import annotations

import datetime as dt
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import Settings
from app.crypto import DemoPKI, canonical_json, sha256_hex
from app.db import Database
from app.metrics import MESSAGES_TOTAL, build_checkmk_local_checks, refresh_prometheus_gauges
from app.soap import (
    SoapParseError,
    build_accept_delivery_soap,
    build_fault_soap,
    build_receipt_soap,
    parse_soap_request,
)

STATIC_DIR = Path(__file__).parent / "static"

settings = Settings.from_env()
logging.basicConfig(
    level=getattr(logging, settings.log_level, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("osci-ops-lab")

pki = DemoPKI(settings.runtime_dir)
db = Database(settings)


def _wait_for_db(retries: int = 20, delay: float = 1.0) -> None:
    for attempt in range(1, retries + 1):
        if db.ping():
            return
        logger.info("Waiting for PostgreSQL (%d/%d)...", attempt, retries)
        time.sleep(delay)
    raise RuntimeError("PostgreSQL did not become reachable in time.")


def _create_synthetic_xoev_payload(note: str = "") -> dict[str, Any]:
    now_iso = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    case_id = f"DEMO-FALL-{uuid.uuid4().hex[:8].upper()}"
    return {
        "schema": settings.default_xoev_standard,
        "testdatenHinweis": "SYNTHETISCHE DEMO-DATEN — KEINE ECHTEN PERSONENDATEN",
        "vorgangsId": case_id,
        "erstelltAm": now_iso,
        "absender": settings.default_sender_key,
        "empfaenger": settings.default_recipient_key,
        "fachinhalt": {
            "meldegrund": "99-DEMO-TEST",
            "betreff": note.strip() or "Synthetische XÖV-Zustellung für Betriebstest",
            "statusCode": "OK",
        },
    }


def _submit_signed_demo_message(note: str = "", tamper_signature: bool = False) -> dict[str, Any]:
    message_id = f"msg-{uuid.uuid4().hex[:12]}"
    dialog_id = f"dlg-{uuid.uuid4().hex[:8]}"
    dvdv = db.lookup_dvdv(settings.default_service_key)
    if not dvdv:
        raise HTTPException(status_code=503, detail="DVDV demo entry missing.")

    payload = _create_synthetic_xoev_payload(note=note)
    inner_env = pki.seal_inner_envelope(payload)
    inner_json = canonical_json(inner_env)
    inner_sha256 = sha256_hex(inner_json)

    transport_sig = pki.sign_transport_digest(inner_sha256)
    if tamper_signature:
        transport_sig = "TAMPERED_" + transport_sig[9:]

    outer_xml = build_accept_delivery_soap(
        message_id=message_id,
        dialog_id=dialog_id,
        originator=settings.default_sender_key,
        recipient_mailbox=dvdv["mailbox_id"],
        service_key=dvdv["service_key"],
        xoev_standard=dvdv["xoev_standard"],
        inner_sha256=inner_sha256,
        transport_signature_b64=transport_sig,
        encrypted_key_b64=inner_env["encryptedKeyB64"],
        cipher_value_b64=inner_env["cipherValueB64"],
    )

    sig_valid = pki.verify_transport_digest(inner_sha256, transport_sig)
    if not sig_valid:
        db.store_message(
            message_id=message_id,
            dialog_id=dialog_id,
            originator_key=settings.default_sender_key,
            recipient_mailbox=dvdv["mailbox_id"],
            service_key=dvdv["service_key"],
            xoev_standard=dvdv["xoev_standard"],
            state="REJECTED",
            inner_sha256=inner_sha256,
            outer_envelope_xml=outer_xml,
            inner_envelope_dict=inner_env,
            error_code="OSCI-ERR-4012",
            error_detail="Transport-Signatur ungültig — Nachricht abgelehnt.",
            payload_size_bytes=len(inner_json.encode("utf-8")),
            audit_event_type="ACCEPT_DELIVERY_REJECTED",
            audit_outcome="REJECTED",
            audit_detail="Äußere Transportsignatur fehlgeschlagen (OSCI-ERR-4012). Nachricht nicht zugestellt.",
        )
        MESSAGES_TOTAL.labels(operation="AcceptDelivery", outcome="rejected").inc()
        return {
            "accepted": False,
            "state": "REJECTED",
            "message_id": message_id,
            "dialog_id": dialog_id,
            "error_code": "OSCI-ERR-4012",
            "error_detail": "Transport-Signatur ungültig — vom Intermediär abgelehnt.",
            "inner_sha256": inner_sha256,
            "outer_envelope_xml": outer_xml,
        }

    receipt_sha = sha256_hex(f"{message_id}|{dialog_id}|{inner_sha256}|ACCEPTED")
    receipt_sig = pki.sign_receipt(receipt_sha)
    receipt_xml = build_receipt_soap(
        operation="AcceptDelivery",
        message_id=message_id,
        dialog_id=dialog_id,
        intermediary_id=settings.intermediary_id,
        status="ACCEPTED",
        detail="Transport-Signatur geprüft. ContentPackage ungeöffnet im Postfach abgelegt.",
        receipt_sha256=receipt_sha,
        intermediary_signature_b64=receipt_sig,
    )
    db.store_message(
        message_id=message_id,
        dialog_id=dialog_id,
        originator_key=settings.default_sender_key,
        recipient_mailbox=dvdv["mailbox_id"],
        service_key=dvdv["service_key"],
        xoev_standard=dvdv["xoev_standard"],
        state="ACCEPTED",
        inner_sha256=inner_sha256,
        outer_envelope_xml=outer_xml,
        inner_envelope_dict=inner_env,
        receipt_xml=receipt_xml,
        receipt_sha256=receipt_sha,
        payload_size_bytes=len(inner_json.encode("utf-8")),
        audit_event_type="ACCEPT_DELIVERY",
        audit_outcome="OK",
        audit_detail="Transport-Signatur OK; ContentPackage verschlüsselt im Postfach abgelegt (Intermediär blind).",
    )
    MESSAGES_TOTAL.labels(operation="AcceptDelivery", outcome="accepted").inc()
    return {
        "accepted": True,
        "state": "ACCEPTED",
        "message_id": message_id,
        "dialog_id": dialog_id,
        "recipient_mailbox": dvdv["mailbox_id"],
        "inner_sha256": inner_sha256,
        "receipt_sha256": receipt_sha,
        "outer_envelope_xml": outer_xml,
        "receipt_xml": receipt_xml,
        "intermediary_blind_note": "Der Intermediär hat nur den verschlüsselten Umschlag gespeichert und kann die Fachdaten nicht lesen.",
    }


@asynccontextmanager
async def lifespan(_: FastAPI):
    _wait_for_db()
    db.bootstrap_seed_data(pki)
    if settings.seed_demo_messages:
        counts = db.message_counts()
        if sum(counts.values()) == 0:
            logger.info("Seeding initial synthetic demo messages...")
            _submit_signed_demo_message(note="Initiale Demo-Zustellung 1 (Warteschlange)")
            res = _submit_signed_demo_message(note="Initiale Demo-Zustellung 2 (abgeholt & quittiert)")
            row = db.fetch_next_accepted(settings.default_recipient_mailbox)
            if row:
                db.acknowledge_message(row["message_id"], settings.default_recipient_key)
                MESSAGES_TOTAL.labels(operation="FetchDelivery", outcome="ok").inc()
            logger.info("Seeded demo messages (last id=%s).", res["message_id"])
    yield


app = FastAPI(
    title="OSCI-Betrieb Operations Lab",
    description="Synthetic OSCI-Intermediär demo for infrastructure, GitOps, PostgreSQL, and Checkmk operations.",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class SendDemoRequest(BaseModel):
    note: str = Field(default="", max_length=200)


class FaultUpdateRequest(BaseModel):
    action: Literal["cert_warn", "cert_crit", "inject_backlog", "readiness_degrade", "reset"]
    count: int = Field(default=6, ge=1, le=25)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "alive", "service": "osci-ops-lab"}


@app.get("/readyz")
def readyz() -> JSONResponse:
    db_ok = db.ping()
    faults = db.get_faults()
    degraded = faults.get("readiness_degraded", "false") == "true"
    if not db_ok:
        return JSONResponse(
            status_code=503,
            content={"ready": False, "reason": "PostgreSQL unreachable"},
        )
    if degraded:
        return JSONResponse(
            status_code=503,
            content={"ready": False, "reason": "Simulated readiness degradation active"},
        )
    return JSONResponse(status_code=200, content={"ready": True, "database": "ok"})


@app.get("/metrics")
def metrics() -> PlainTextResponse:
    counts = db.message_counts()
    certs = db.list_certificates()
    audit = db.verify_audit_chain()
    pg = db.pg_stats()
    faults = db.get_faults()
    ready = db.ping() and faults.get("readiness_degraded", "false") != "true"
    payload = refresh_prometheus_gauges(
        counts=counts,
        certs=certs,
        audit_valid=bool(audit.get("valid")),
        pg_stats=pg,
        ready=ready,
    )
    return PlainTextResponse(payload.decode("utf-8"), media_type="text/plain; version=0.0.4")


@app.post("/osci/soap")
async def osci_soap_endpoint(request: Request) -> Response:
    body_bytes = await request.body()
    xml_text = body_bytes.decode("utf-8", errors="replace")
    try:
        parsed = parse_soap_request(xml_text)
    except SoapParseError as exc:
        MESSAGES_TOTAL.labels(operation="SOAP", outcome="parse_error").inc()
        return Response(
            content=build_fault_soap("soap:Client", str(exc)),
            status_code=400,
            media_type="text/xml; charset=utf-8",
        )

    if parsed.operation == "AcceptDelivery":
        if not parsed.recipient_mailbox or not parsed.inner_sha256:
            return Response(
                content=build_fault_soap("soap:Client", "Missing RecipientMailbox or InnerDigestSHA256."),
                status_code=400,
                media_type="text/xml; charset=utf-8",
            )
        valid_sig = bool(parsed.signature_b64) and pki.verify_transport_digest(
            parsed.inner_sha256, parsed.signature_b64
        )
        msg_id = parsed.message_id or f"soap-{uuid.uuid4().hex[:10]}"
        dlg_id = parsed.dialog_id or f"dlg-{uuid.uuid4().hex[:8]}"
        if not valid_sig:
            MESSAGES_TOTAL.labels(operation="AcceptDelivery", outcome="rejected").inc()
            db.append_audit(
                event_type="SOAP_ACCEPT_REJECTED",
                actor=parsed.originator or "unknown",
                message_id=msg_id,
                outcome="REJECTED",
                detail="SOAP AcceptDelivery: Transport-Signatur ungültig.",
            )
            return Response(
                content=build_fault_soap("osci:SignatureInvalid", "Outer transport signature invalid."),
                status_code=403,
                media_type="text/xml; charset=utf-8",
            )
        receipt_sha = sha256_hex(f"{msg_id}|{dlg_id}|{parsed.inner_sha256}|ACCEPTED")
        receipt_sig = pki.sign_receipt(receipt_sha)
        xml_resp = build_receipt_soap(
            operation="AcceptDelivery",
            message_id=msg_id,
            dialog_id=dlg_id,
            intermediary_id=settings.intermediary_id,
            status="ACCEPTED",
            detail="SOAP AcceptDelivery akzeptiert.",
            receipt_sha256=receipt_sha,
            intermediary_signature_b64=receipt_sig,
        )
        MESSAGES_TOTAL.labels(operation="AcceptDelivery", outcome="accepted").inc()
        return Response(content=xml_resp, status_code=200, media_type="text/xml; charset=utf-8")

    if parsed.operation == "FetchDelivery":
        mailbox = parsed.recipient_mailbox or settings.default_recipient_mailbox
        row = db.fetch_next_accepted(mailbox)
        if not row:
            xml_resp = build_receipt_soap(
                operation="FetchDelivery",
                message_id="-",
                dialog_id=parsed.dialog_id or "-",
                intermediary_id=settings.intermediary_id,
                status="EMPTY",
                detail=f"Keine offenen Nachrichten im Postfach {mailbox}.",
                receipt_sha256=sha256_hex(f"EMPTY|{mailbox}"),
                intermediary_signature_b64=pki.sign_receipt(sha256_hex(f"EMPTY|{mailbox}")),
            )
            return Response(content=xml_resp, status_code=200, media_type="text/xml; charset=utf-8")
        receipt_sha = sha256_hex(f"{row['message_id']}|FETCHED")
        xml_resp = build_receipt_soap(
            operation="FetchDelivery",
            message_id=row["message_id"],
            dialog_id=row["dialog_id"],
            intermediary_id=settings.intermediary_id,
            status="FETCHED",
            detail="Nachricht zur Abholung ausgeliefert.",
            receipt_sha256=receipt_sha,
            intermediary_signature_b64=pki.sign_receipt(receipt_sha),
        )
        MESSAGES_TOTAL.labels(operation="FetchDelivery", outcome="ok").inc()
        return Response(content=xml_resp, status_code=200, media_type="text/xml; charset=utf-8")

    receipt_sha = sha256_hex(f"{parsed.message_id}|PROCESS_OK")
    xml_resp = build_receipt_soap(
        operation="ProcessDelivery",
        message_id=parsed.message_id or "-",
        dialog_id=parsed.dialog_id or "-",
        intermediary_id=settings.intermediary_id,
        status="ACKNOWLEDGED",
        detail="Quittierung verarbeitet.",
        receipt_sha256=receipt_sha,
        intermediary_signature_b64=pki.sign_receipt(receipt_sha),
    )
    return Response(content=xml_resp, status_code=200, media_type="text/xml; charset=utf-8")


@app.get("/api/overview")
def api_overview() -> dict[str, Any]:
    db_ok = db.ping()
    counts = db.message_counts() if db_ok else {}
    certs = db.list_certificates() if db_ok else []
    audit_check = db.verify_audit_chain() if db_ok else {"valid": False, "reason": "DB down"}
    pg = db.pg_stats() if db_ok else {}
    faults = db.get_faults()
    degraded = faults.get("readiness_degraded", "false") == "true"
    checkmk = build_checkmk_local_checks(
        settings=settings,
        counts=counts,
        certs=certs,
        audit_result=audit_check,
        pg_stats=pg,
        db_ok=db_ok,
        readiness_degraded=degraded,
    )
    return {
        "intermediary_id": settings.intermediary_id,
        "demo_notice": "Fiktive Testdaten / Demo-Simulation — keine KoSIT-zertifizierte OSCI-Bibliothek, keine Echtdaten.",
        "ready": db_ok and not degraded,
        "faults": faults,
        "counts": counts,
        "certificates": certs,
        "audit_integrity": audit_check,
        "postgres": pg,
        "checkmk": checkmk,
        "dvdv": db.list_dvdv() if db_ok else [],
        "messages": db.list_messages(limit=15) if db_ok else [],
        "audit_log": db.list_audit(limit=18) if db_ok else [],
    }


@app.get("/api/dvdv")
def api_dvdv() -> list[dict[str, Any]]:
    return db.list_dvdv()


@app.get("/api/messages")
def api_messages(limit: int = 25) -> list[dict[str, Any]]:
    return db.list_messages(limit=max(1, min(limit, 100)))


@app.get("/api/messages/{message_id}")
def api_message_detail(message_id: str) -> dict[str, Any]:
    detail = db.get_message_detail(message_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Message not found.")
    return detail


@app.post("/api/demo/send")
def api_demo_send(req: SendDemoRequest | None = None) -> dict[str, Any]:
    note = req.note if req else ""
    return _submit_signed_demo_message(note=note, tamper_signature=False)


@app.post("/api/demo/send-invalid")
def api_demo_send_invalid() -> dict[str, Any]:
    return _submit_signed_demo_message(
        note="Manipulierte Testnachricht (Signaturfehler-Demo)",
        tamper_signature=True,
    )


@app.post("/api/demo/fetch")
def api_demo_fetch() -> dict[str, Any]:
    import json

    row = db.fetch_next_accepted(settings.default_recipient_mailbox)
    if not row:
        return {"fetched": False, "detail": "Keine offenen Nachrichten (ACCEPTED) im Postfach."}
    inner = json.loads(row["inner_envelope_json"])
    decrypted_payload = pki.open_inner_envelope(inner)
    db.acknowledge_message(row["message_id"], settings.default_recipient_key)
    MESSAGES_TOTAL.labels(operation="FetchDelivery", outcome="ok").inc()
    MESSAGES_TOTAL.labels(operation="ProcessDelivery", outcome="acknowledged").inc()
    return {
        "fetched": True,
        "message_id": row["message_id"],
        "dialog_id": row["dialog_id"],
        "state": "ACKNOWLEDGED",
        "decrypted_by_receiver": decrypted_payload,
        "verification_note": "Empfänger hat die innere AES-256-GCM-Nutzlast entschlüsselt und die RSA-PSS-Autorensignatur erfolgreich geprüft.",
    }


@app.get("/api/audit")
def api_audit(limit: int = 30) -> list[dict[str, Any]]:
    return db.list_audit(limit=max(1, min(limit, 100)))


@app.post("/api/audit/verify")
def api_audit_verify() -> dict[str, Any]:
    return db.verify_audit_chain()


@app.get("/api/checkmk")
def api_checkmk() -> PlainTextResponse:
    db_ok = db.ping()
    counts = db.message_counts() if db_ok else {}
    certs = db.list_certificates() if db_ok else []
    audit_check = db.verify_audit_chain() if db_ok else {"valid": False, "reason": "DB down"}
    pg = db.pg_stats() if db_ok else {}
    faults = db.get_faults()
    degraded = faults.get("readiness_degraded", "false") == "true"
    checks = build_checkmk_local_checks(
        settings=settings,
        counts=counts,
        certs=certs,
        audit_result=audit_check,
        pg_stats=pg,
        db_ok=db_ok,
        readiness_degraded=degraded,
    )
    return PlainTextResponse("\n".join(c["line"] for c in checks) + "\n")


@app.post("/api/faults")
def api_faults(req: FaultUpdateRequest) -> dict[str, Any]:
    if req.action == "cert_warn":
        db.set_fault("cert_expiry_override_days", "20")
        return {"status": "applied", "action": req.action, "detail": "Intermediär-Zertifikat auf 20 Tage Restlaufzeit simuliert (WARN)."}
    if req.action == "cert_crit":
        db.set_fault("cert_expiry_override_days", "3")
        return {"status": "applied", "action": req.action, "detail": "Intermediär-Zertifikat auf 3 Tage Restlaufzeit simuliert (CRIT)."}
    if req.action == "readiness_degrade":
        db.set_fault("readiness_degraded", "true")
        return {"status": "applied", "action": req.action, "detail": "/readyz liefert nun HTTP 503 (Kubernetes Readiness-Simulation)."}
    if req.action == "inject_backlog":
        created = []
        for idx in range(req.count):
            r = _submit_signed_demo_message(note=f"Stau-Simulation #{idx + 1} (nicht abgeholt)")
            created.append(r["message_id"])
        return {"status": "applied", "action": req.action, "created_count": len(created)}
    if req.action == "reset":
        db.set_fault("cert_expiry_override_days", "")
        db.set_fault("readiness_degraded", "false")
        return {"status": "reset", "detail": "Alle simulierten Störungsflags wurden zurückgesetzt."}
    raise HTTPException(status_code=400, detail="Unsupported fault action.")
