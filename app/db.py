"""PostgreSQL persistence layer for OSCI-Betrieb Operations Lab."""

from __future__ import annotations

import datetime as dt
import json
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from app.config import Settings
from app.crypto import DemoPKI, compute_audit_hash

GENESIS_HASH = "0" * 64


class Database:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @contextmanager
    def connect(self) -> Iterator[psycopg.Connection[dict[str, Any]]]:
        with psycopg.connect(self.settings.database_url, row_factory=dict_row) as conn:
            yield conn

    def ping(self) -> bool:
        try:
            with self.connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                    return cur.fetchone() is not None
        except Exception:
            return False

    def bootstrap_seed_data(self, pki: DemoPKI) -> None:
        """Seed synthetic mailboxes, DVDV service entries, and certificate metadata."""
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO mailboxes (mailbox_id, owner_key, display_name, quota_messages, active)
                    VALUES (%s, %s, %s, %s, TRUE)
                    ON CONFLICT (mailbox_id) DO NOTHING
                    """,
                    (
                        self.settings.default_recipient_mailbox,
                        self.settings.default_recipient_key,
                        "DSRV Demo-Postfach (synthetisch, keine Echtdaten)",
                        500,
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO mailboxes (mailbox_id, owner_key, display_name, quota_messages, active)
                    VALUES (%s, %s, %s, %s, TRUE)
                    ON CONFLICT (mailbox_id) DO NOTHING
                    """,
                    (
                        "postfach-statistik-demo-02",
                        "DE-TEST-STATISTIK-DEMO",
                        "Team Statistics Demo-Postfach (synthetisch)",
                        500,
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO dvdv_entries (
                        service_key, authority_key, xoev_standard, mailbox_id,
                        cert_fingerprint, description, active
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, TRUE)
                    ON CONFLICT (service_key) DO UPDATE
                    SET cert_fingerprint = EXCLUDED.cert_fingerprint,
                        updated_at = NOW()
                    """,
                    (
                        self.settings.default_service_key,
                        self.settings.default_recipient_key,
                        self.settings.default_xoev_standard,
                        self.settings.default_recipient_mailbox,
                        pki.receiver.fingerprint,
                        "Synthetische Dienstbeschreibung analog DVDV für Testmeldungen",
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO dvdv_entries (
                        service_key, authority_key, xoev_standard, mailbox_id,
                        cert_fingerprint, description, active
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, TRUE)
                    ON CONFLICT (service_key) DO UPDATE
                    SET cert_fingerprint = EXCLUDED.cert_fingerprint,
                        updated_at = NOW()
                    """,
                    (
                        "urn:xoev-de:demo:service:statistik-bericht",
                        "DE-TEST-STATISTIK-DEMO",
                        "XÖV-Statistik-Demo 1.0 (synthetisch)",
                        "postfach-statistik-demo-02",
                        pki.receiver.fingerprint,
                        "Synthetische Dienstbeschreibung für aggregierte Demo-Statistiken",
                    ),
                )
                for ident in pki.all_identities():
                    cur.execute(
                        """
                        INSERT INTO certificates (role, common_name, fingerprint, not_before, not_after, notes)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (role) DO UPDATE
                        SET common_name = EXCLUDED.common_name,
                            fingerprint = EXCLUDED.fingerprint,
                            not_before = EXCLUDED.not_before,
                            not_after = EXCLUDED.not_after,
                            updated_at = NOW()
                        """,
                        (
                            ident.role,
                            ident.common_name,
                            ident.fingerprint,
                            ident.not_before,
                            ident.not_after,
                            "Ephemeres Demo-Zertifikat (kein HSM, keine Produktiv-PKI)",
                        ),
                    )
                cur.execute("SELECT COUNT(*) AS cnt FROM audit_log")
                if cur.fetchone()["cnt"] == 0:
                    self._append_audit_in_tx(
                        cur,
                        event_type="SYSTEM_START",
                        actor=self.settings.intermediary_id,
                        message_id="",
                        outcome="OK",
                        detail="OSCI-Demo-Intermediär initialisiert (synthetische PKI & DVDV-Einträge geladen).",
                    )
            conn.commit()

    def _append_audit_in_tx(
        self,
        cur: psycopg.Cursor[dict[str, Any]],
        *,
        event_type: str,
        actor: str,
        message_id: str,
        outcome: str,
        detail: str,
    ) -> str:
        cur.execute("SELECT pg_advisory_xact_lock(424242)")
        cur.execute("SELECT entry_hash FROM audit_log ORDER BY seq DESC LIMIT 1")
        row = cur.fetchone()
        prev_hash = row["entry_hash"] if row else GENESIS_HASH
        entry_hash = compute_audit_hash(prev_hash, event_type, actor, message_id, outcome, detail)
        cur.execute(
            """
            INSERT INTO audit_log (event_type, actor, message_id, outcome, detail, prev_hash, entry_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (event_type, actor, message_id, outcome, detail, prev_hash, entry_hash),
        )
        return entry_hash

    def append_audit(
        self,
        *,
        event_type: str,
        actor: str,
        message_id: str,
        outcome: str,
        detail: str,
    ) -> str:
        with self.connect() as conn:
            with conn.cursor() as cur:
                h = self._append_audit_in_tx(
                    cur,
                    event_type=event_type,
                    actor=actor,
                    message_id=message_id,
                    outcome=outcome,
                    detail=detail,
                )
            conn.commit()
            return h

    def store_message(
        self,
        *,
        message_id: str,
        dialog_id: str,
        originator_key: str,
        recipient_mailbox: str,
        service_key: str,
        xoev_standard: str,
        state: str,
        inner_sha256: str,
        outer_envelope_xml: str,
        inner_envelope_dict: dict[str, str],
        receipt_xml: str = "",
        receipt_sha256: str = "",
        error_code: str = "",
        error_detail: str = "",
        payload_size_bytes: int = 0,
        audit_event_type: str = "ACCEPT_DELIVERY",
        audit_outcome: str = "OK",
        audit_detail: str = "",
    ) -> None:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO messages (
                        message_id, dialog_id, originator_key, recipient_mailbox,
                        service_key, xoev_standard, state, inner_sha256,
                        outer_envelope_xml, inner_envelope_json, receipt_xml,
                        receipt_sha256, error_code, error_detail, payload_size_bytes
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        message_id,
                        dialog_id,
                        originator_key,
                        recipient_mailbox,
                        service_key,
                        xoev_standard,
                        state,
                        inner_sha256,
                        outer_envelope_xml,
                        json.dumps(inner_envelope_dict),
                        receipt_xml,
                        receipt_sha256,
                        error_code,
                        error_detail,
                        payload_size_bytes,
                    ),
                )
                self._append_audit_in_tx(
                    cur,
                    event_type=audit_event_type,
                    actor=originator_key,
                    message_id=message_id,
                    outcome=audit_outcome,
                    detail=audit_detail or f"Nachricht im Status {state} protokolliert.",
                )
            conn.commit()

    def fetch_next_accepted(self, mailbox_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT *
                    FROM messages
                    WHERE recipient_mailbox = %s AND state = 'ACCEPTED'
                    ORDER BY accepted_at ASC
                    LIMIT 1
                    FOR UPDATE SKIP LOCKED
                    """,
                    (mailbox_id,),
                )
                row = cur.fetchone()
                if not row:
                    return None
                cur.execute(
                    "UPDATE messages SET state = 'FETCHED', fetched_at = NOW() WHERE message_id = %s",
                    (row["message_id"],),
                )
                self._append_audit_in_tx(
                    cur,
                    event_type="FETCH_DELIVERY",
                    actor=mailbox_id,
                    message_id=row["message_id"],
                    outcome="OK",
                    detail="Verschlüsseltes ContentPackage vom Empfänger-Postfach abgeholt.",
                )
            conn.commit()
            row["state"] = "FETCHED"
            return row

    def acknowledge_message(self, message_id: str, actor: str) -> None:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE messages SET state = 'ACKNOWLEDGED', acked_at = NOW() WHERE message_id = %s",
                    (message_id,),
                )
                self._append_audit_in_tx(
                    cur,
                    event_type="PROCESS_DELIVERY_ACK",
                    actor=actor,
                    message_id=message_id,
                    outcome="OK",
                    detail="Empfänger hat Entschlüsselung & Autorensignatur verifiziert und quittiert.",
                )
            conn.commit()

    def message_counts(self) -> dict[str, int]:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT state, COUNT(*) AS cnt FROM messages GROUP BY state")
                counts = {r["state"]: int(r["cnt"]) for r in cur.fetchall()}
        for st in ("ACCEPTED", "FETCHED", "ACKNOWLEDGED", "REJECTED", "QUARANTINED"):
            counts.setdefault(st, 0)
        return counts

    def list_messages(self, limit: int = 25) -> list[dict[str, Any]]:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT message_id, dialog_id, originator_key, recipient_mailbox,
                           service_key, xoev_standard, state, inner_sha256,
                           receipt_sha256, error_code, error_detail,
                           payload_size_bytes, accepted_at, fetched_at, acked_at
                    FROM messages
                    ORDER BY accepted_at DESC
                    LIMIT %s
                    """,
                    (limit,),
                )
                return list(cur.fetchall())

    def get_message_detail(self, message_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM messages WHERE message_id = %s", (message_id,))
                row = cur.fetchone()
                if not row:
                    return None
                inner = json.loads(row["inner_envelope_json"])
                # Never expose plaintext (the Intermediär doesn't have it anyway).
                row["inner_envelope_preview"] = {
                    "algorithm": inner.get("algorithm"),
                    "signatureAlgorithm": inner.get("signatureAlgorithm"),
                    "recipientCertFingerprint": inner.get("recipientCertFingerprint"),
                    "cipherValuePreview": inner.get("cipherValueB64", "")[:140] + "...",
                    "note": "Ende-zu-Ende verschlüsselt — für den Intermediär nicht lesbar.",
                }
                del row["inner_envelope_json"]
                return row

    def list_dvdv(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM dvdv_entries ORDER BY service_key")
                return list(cur.fetchall())

    def lookup_dvdv(self, service_key: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM dvdv_entries WHERE service_key = %s AND active = TRUE",
                    (service_key,),
                )
                return cur.fetchone()

    def list_certificates(self) -> list[dict[str, Any]]:
        faults = self.get_faults()
        override_str = faults.get("cert_expiry_override_days", "").strip()
        override_days = int(override_str) if override_str.lstrip("-").isdigit() and override_str != "" else None
        now = dt.datetime.now(dt.timezone.utc)
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM certificates ORDER BY role")
                rows = list(cur.fetchall())
        for row in rows:
            actual_days = (row["not_after"] - now).total_seconds() / 86400.0
            effective_days = (
                float(override_days)
                if override_days is not None and row["role"] == "intermediary"
                else actual_days
            )
            row["days_remaining"] = round(effective_days, 1)
            row["simulated_expiry"] = override_days is not None and row["role"] == "intermediary"
            if effective_days <= self.settings.cert_crit_days:
                row["status"] = "CRIT"
            elif effective_days <= self.settings.cert_warn_days:
                row["status"] = "WARN"
            else:
                row["status"] = "OK"
        return rows

    def list_audit(self, limit: int = 30) -> list[dict[str, Any]]:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT seq, event_time, event_type, actor, message_id,
                           outcome, detail, prev_hash, entry_hash
                    FROM audit_log
                    ORDER BY seq DESC
                    LIMIT %s
                    """,
                    (limit,),
                )
                return list(cur.fetchall())

    def verify_audit_chain(self) -> dict[str, Any]:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT seq, event_type, actor, message_id, outcome, detail, prev_hash, entry_hash
                    FROM audit_log
                    ORDER BY seq ASC
                    """
                )
                rows = cur.fetchall()
        expected_prev = GENESIS_HASH
        for row in rows:
            if row["prev_hash"] != expected_prev:
                return {
                    "valid": False,
                    "checked_entries": len(rows),
                    "broken_at_seq": row["seq"],
                    "reason": "prev_hash mismatch",
                }
            recomputed = compute_audit_hash(
                row["prev_hash"],
                row["event_type"],
                row["actor"],
                row["message_id"],
                row["outcome"],
                row["detail"],
            )
            if row["entry_hash"] != recomputed:
                return {
                    "valid": False,
                    "checked_entries": len(rows),
                    "broken_at_seq": row["seq"],
                    "reason": "entry_hash mismatch",
                }
            expected_prev = row["entry_hash"]
        return {
            "valid": True,
            "checked_entries": len(rows),
            "head_hash": expected_prev,
            "broken_at_seq": None,
            "reason": "SHA-256 Hash-Kette vollständig intakt.",
        }

    def get_faults(self) -> dict[str, str]:
        try:
            with self.connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT flag_name, flag_value FROM fault_state")
                    return {r["flag_name"]: r["flag_value"] for r in cur.fetchall()}
        except Exception:
            return {"cert_expiry_override_days": "", "readiness_degraded": "false"}

    def set_fault(self, flag_name: str, flag_value: str) -> None:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO fault_state (flag_name, flag_value, updated_at)
                    VALUES (%s, %s, NOW())
                    ON CONFLICT (flag_name) DO UPDATE
                    SET flag_value = EXCLUDED.flag_value,
                        updated_at = NOW()
                    """,
                    (flag_name, flag_value),
                )
                self._append_audit_in_tx(
                    cur,
                    event_type="FAULT_FLAG_UPDATE",
                    actor="operator-ui",
                    message_id="",
                    outcome="WARN" if flag_value not in ("", "false") else "OK",
                    detail=f"Störungs-Simulation {flag_name}={flag_value or 'cleared'}",
                )
            conn.commit()

    def pg_stats(self) -> dict[str, Any]:
        """Collect PostgreSQL metrics inspired by Checkmk `postgres_stat_database`."""
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT datname,
                           numbackends,
                           xact_commit,
                           xact_rollback,
                           blks_read,
                           blks_hit,
                           tup_inserted,
                           tup_updated,
                           tup_deleted,
                           pg_database_size(current_database()) AS db_size_bytes
                    FROM pg_stat_database
                    WHERE datname = current_database()
                    """
                )
                row = cur.fetchone() or {}
        blks_hit = int(row.get("blks_hit") or 0)
        blks_read = int(row.get("blks_read") or 0)
        total_blks = blks_hit + blks_read
        cache_hit_pct = round((blks_hit / total_blks) * 100.0, 2) if total_blks > 0 else 100.0

        commits = int(row.get("xact_commit") or 0)
        rollbacks = int(row.get("xact_rollback") or 0)
        total_xact = commits + rollbacks
        rollback_pct = round((rollbacks / total_xact) * 100.0, 2) if total_xact > 0 else 0.0

        return {
            "database": row.get("datname", self.settings.intermediary_id),
            "connections": int(row.get("numbackends") or 0),
            "xact_commit": commits,
            "xact_rollback": rollbacks,
            "rollback_ratio_pct": rollback_pct,
            "cache_hit_ratio_pct": cache_hit_pct,
            "tup_inserted": int(row.get("tup_inserted") or 0),
            "tup_updated": int(row.get("tup_updated") or 0),
            "tup_deleted": int(row.get("tup_deleted") or 0),
            "db_size_bytes": int(row.get("db_size_bytes") or 0),
            "db_size_mb": round(int(row.get("db_size_bytes") or 0) / (1024 * 1024), 2),
        }
