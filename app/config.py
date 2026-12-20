"""Runtime configuration loaded exclusively from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    runtime_dir: Path
    log_level: str
    queue_warn: int
    queue_crit: int
    cert_warn_days: int
    cert_crit_days: int
    seed_demo_messages: bool
    intermediary_id: str
    default_sender_key: str
    default_recipient_key: str
    default_recipient_mailbox: str
    default_service_key: str
    default_xoev_standard: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ.get(
                "DATABASE_URL",
                "postgresql://osci_app:demo_local_only_change_me@127.0.0.1:5432/osci_demo",
            ),
            runtime_dir=Path(os.environ.get("OSCI_RUNTIME_DIR", "./runtime")),
            log_level=os.environ.get("OSCI_LOG_LEVEL", "INFO").upper(),
            queue_warn=int(os.environ.get("OSCI_QUEUE_WARN", "5")),
            queue_crit=int(os.environ.get("OSCI_QUEUE_CRIT", "10")),
            cert_warn_days=int(os.environ.get("OSCI_CERT_WARN_DAYS", "30")),
            cert_crit_days=int(os.environ.get("OSCI_CERT_CRIT_DAYS", "7")),
            seed_demo_messages=os.environ.get("OSCI_SEED_DEMO_MESSAGES", "true").lower()
            in {"1", "true", "yes"},
            intermediary_id="DE-TEST-INTERMEDIAER-LAB-01",
            default_sender_key="DE-TEST-ABSENDER-001",
            default_recipient_key="DE-TEST-EMPFAENGER-DSRV-DEMO",
            default_recipient_mailbox="postfach-dsrv-demo-01",
            default_service_key="urn:xoev-de:demo:service:sozial-testmeldung",
            default_xoev_standard="XÖV-Testnachricht 1.0 (synthetisch)",
        )
