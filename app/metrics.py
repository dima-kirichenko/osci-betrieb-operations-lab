"""Prometheus metrics and official-format Checkmk Local Check generator."""

from __future__ import annotations

from typing import Any

from prometheus_client import CollectorRegistry, Counter, Gauge, generate_latest

from app.config import Settings

REGISTRY = CollectorRegistry()

MESSAGES_TOTAL = Counter(
    "osci_messages_total",
    "Total OSCI demo messages processed by state transition",
    ["operation", "outcome"],
    registry=REGISTRY,
)

QUEUE_DEPTH = Gauge(
    "osci_mailbox_queue_depth",
    "Current number of ACCEPTED (unfetched) messages in mailboxes",
    registry=REGISTRY,
)

CERT_DAYS_REMAINING = Gauge(
    "osci_certificate_days_remaining",
    "Days remaining until certificate expiration",
    ["role"],
    registry=REGISTRY,
)

AUDIT_CHAIN_VALID = Gauge(
    "osci_audit_chain_valid",
    "1 if SHA-256 audit hash-chain verification passed, 0 otherwise",
    registry=REGISTRY,
)

PG_CACHE_HIT_RATIO = Gauge(
    "osci_postgres_cache_hit_ratio_pct",
    "PostgreSQL buffer cache hit ratio percentage from pg_stat_database",
    registry=REGISTRY,
)

PG_CONNECTIONS = Gauge(
    "osci_postgres_connections",
    "Active PostgreSQL backend connections for the demo database",
    registry=REGISTRY,
)

READINESS_STATUS = Gauge(
    "osci_readiness_ok",
    "1 if the OSCI Intermediär readiness probe is healthy, 0 if degraded",
    registry=REGISTRY,
)


def refresh_prometheus_gauges(
    *,
    counts: dict[str, int],
    certs: list[dict[str, Any]],
    audit_valid: bool,
    pg_stats: dict[str, Any],
    ready: bool,
) -> bytes:
    QUEUE_DEPTH.set(counts.get("ACCEPTED", 0))
    for cert in certs:
        CERT_DAYS_REMAINING.labels(role=cert["role"]).set(cert["days_remaining"])
    AUDIT_CHAIN_VALID.set(1 if audit_valid else 0)
    PG_CACHE_HIT_RATIO.set(pg_stats.get("cache_hit_ratio_pct", 0.0))
    PG_CONNECTIONS.set(pg_stats.get("connections", 0))
    READINESS_STATUS.set(1 if ready else 0)
    return generate_latest(REGISTRY)


def build_checkmk_local_checks(
    *,
    settings: Settings,
    counts: dict[str, int],
    certs: list[dict[str, Any]],
    audit_result: dict[str, Any],
    pg_stats: dict[str, Any],
    db_ok: bool,
    readiness_degraded: bool,
) -> list[dict[str, Any]]:
    """Build Checkmk Local Check lines strictly matching official Checkmk format:

        STATE "SERVICE NAME" METRICS TEXT
    """
    checks: list[dict[str, Any]] = []

    def add(state: int, service: str, metrics: str, text: str) -> None:
        label = {0: "OK", 1: "WARN", 2: "CRIT"}.get(state, "UNKNOWN")
        line = f'{state} "{service}" {metrics} {text}'
        checks.append(
            {
                "state": state,
                "label": label,
                "service": service,
                "metrics": metrics,
                "text": text,
                "line": line,
            }
        )

    # 1. Intermediär Readiness
    if not db_ok:
        add(2, "OSCI Intermediary Readiness", "ready=0;1;0", "PostgreSQL connection failed")
    elif readiness_degraded:
        add(
            2,
            "OSCI Intermediary Readiness",
            "ready=0;1;0",
            "Readiness probe degraded (simulated fault active)",
        )
    else:
        add(0, "OSCI Intermediary Readiness", "ready=1;1;0", "Service ready, PostgreSQL reachable")

    # 2. Mailbox Queue Backlog
    queue_len = counts.get("ACCEPTED", 0)
    rejected = counts.get("REJECTED", 0)
    if queue_len >= settings.queue_crit:
        q_state = 2
        q_note = f"CRITICAL backlog: {queue_len} unfetched messages (crit >= {settings.queue_crit})"
    elif queue_len >= settings.queue_warn:
        q_state = 1
        q_note = f"Elevated backlog: {queue_len} unfetched messages (warn >= {settings.queue_warn})"
    else:
        q_state = 0
        q_note = f"Queue normal: {queue_len} unfetched, {counts.get('ACKNOWLEDGED', 0)} acknowledged"
    add(
        q_state,
        "OSCI Mailbox Queue",
        f"queue_accepted={queue_len};{settings.queue_warn};{settings.queue_crit};0|rejected_total={rejected}",
        q_note,
    )

    # 3. Certificate Expiry (worst cert)
    worst = min(certs, key=lambda c: c["days_remaining"]) if certs else None
    if worst:
        days = worst["days_remaining"]
        if days <= settings.cert_crit_days:
            c_state = 2
        elif days <= settings.cert_warn_days:
            c_state = 1
        else:
            c_state = 0
        sim_tag = " [SIMULATED]" if worst.get("simulated_expiry") else ""
        add(
            c_state,
            "OSCI Certificate Expiry",
            f"days_remaining={days};{settings.cert_warn_days};{settings.cert_crit_days};0",
            f"Lowest cert ({worst['role']}: {worst['common_name']}) expires in {days} days{sim_tag}",
        )
    else:
        add(3, "OSCI Certificate Expiry", "-", "No certificate metadata found")

    # 4. Audit Hash-Chain Integrity
    if audit_result.get("valid"):
        add(
            0,
            "OSCI Audit Integrity",
            f"audit_entries={audit_result.get('checked_entries', 0)}",
            f"SHA-256 hash chain verified ({audit_result.get('checked_entries', 0)} entries)",
        )
    else:
        add(
            2,
            "OSCI Audit Integrity",
            f"audit_entries={audit_result.get('checked_entries', 0)}",
            f"INTEGRITY FAILURE at seq={audit_result.get('broken_at_seq')}: {audit_result.get('reason')}",
        )

    # 5. PostgreSQL Stats (inspired by Checkmk mk_postgres / postgres_stat_database)
    cache_pct = pg_stats.get("cache_hit_ratio_pct", 0.0)
    conns = pg_stats.get("connections", 0)
    size_mb = pg_stats.get("db_size_mb", 0.0)
    pg_state = 0 if db_ok and cache_pct >= 80.0 else (1 if db_ok else 2)
    add(
        pg_state,
        "OSCI PostgreSQL Stats",
        f"cache_hit_pct={cache_pct}|connections={conns};40;80;0|db_size_mb={size_mb}",
        f"Cache hit {cache_pct}%, {conns} active conns, DB size {size_mb} MB",
    )

    return checks
