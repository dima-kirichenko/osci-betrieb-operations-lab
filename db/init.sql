-- OSCI-Betrieb Operations Lab — PostgreSQL 16 Schema
-- All data in this schema is synthetic demo data. No real personal data is stored.

CREATE TABLE IF NOT EXISTS mailboxes (
    mailbox_id      TEXT PRIMARY KEY,
    owner_key       TEXT NOT NULL,
    display_name    TEXT NOT NULL,
    quota_messages  INTEGER NOT NULL DEFAULT 1000,
    active          BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS dvdv_entries (
    service_key         TEXT PRIMARY KEY,
    authority_key       TEXT NOT NULL,
    xoev_standard       TEXT NOT NULL,
    mailbox_id          TEXT NOT NULL REFERENCES mailboxes(mailbox_id),
    cert_fingerprint    TEXT NOT NULL,
    description         TEXT NOT NULL,
    active              BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS certificates (
    role            TEXT PRIMARY KEY,
    common_name     TEXT NOT NULL,
    fingerprint     TEXT NOT NULL,
    not_before      TIMESTAMPTZ NOT NULL,
    not_after       TIMESTAMPTZ NOT NULL,
    notes           TEXT NOT NULL DEFAULT '',
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS messages (
    message_id          TEXT PRIMARY KEY,
    dialog_id           TEXT NOT NULL,
    originator_key      TEXT NOT NULL,
    recipient_mailbox   TEXT NOT NULL REFERENCES mailboxes(mailbox_id),
    service_key         TEXT NOT NULL,
    xoev_standard       TEXT NOT NULL,
    state               TEXT NOT NULL CHECK (state IN ('ACCEPTED', 'FETCHED', 'ACKNOWLEDGED', 'REJECTED', 'QUARANTINED')),
    inner_sha256        TEXT NOT NULL,
    outer_envelope_xml  TEXT NOT NULL,
    inner_envelope_json TEXT NOT NULL,
    receipt_xml         TEXT NOT NULL DEFAULT '',
    receipt_sha256      TEXT NOT NULL DEFAULT '',
    error_code          TEXT NOT NULL DEFAULT '',
    error_detail        TEXT NOT NULL DEFAULT '',
    payload_size_bytes  INTEGER NOT NULL DEFAULT 0,
    accepted_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    fetched_at          TIMESTAMPTZ,
    acked_at            TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_messages_mailbox_state ON messages(recipient_mailbox, state);
CREATE INDEX IF NOT EXISTS idx_messages_accepted_at ON messages(accepted_at DESC);

-- Append-only hash-chained audit log for integrity demonstration.
-- Each row links to the previous row's entry_hash via SHA-256.
CREATE TABLE IF NOT EXISTS audit_log (
    seq         BIGSERIAL PRIMARY KEY,
    event_time  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    event_type  TEXT NOT NULL,
    actor       TEXT NOT NULL,
    message_id  TEXT NOT NULL DEFAULT '',
    outcome     TEXT NOT NULL,
    detail      TEXT NOT NULL,
    prev_hash   TEXT NOT NULL,
    entry_hash  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_log_seq_desc ON audit_log(seq DESC);

CREATE TABLE IF NOT EXISTS fault_state (
    flag_name   TEXT PRIMARY KEY,
    flag_value  TEXT NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO fault_state (flag_name, flag_value)
VALUES
    ('cert_expiry_override_days', ''),
    ('readiness_degraded', 'false')
ON CONFLICT (flag_name) DO NOTHING;
