# Checkmk Monitoring Integration

This directory bridges the demo with the official Checkmk mechanisms named in the job posting:

1. **Local Check (`local/osci_intermediary.py`)**
   - Strictly implements Checkmk's official Local Check syntax:
     `STATE "SERVICE NAME" METRICS TEXT`
   - Installed on a Linux VM by Ansible at `/usr/lib/check_mk_agent/local/osci_intermediary.py`.
   - Reports 5 services:
     - `OSCI Intermediary Readiness`
     - `OSCI Mailbox Queue` (with WARN/CRIT thresholds)
     - `OSCI Certificate Expiry` (with WARN/CRIT thresholds)
     - `OSCI Audit Integrity` (SHA-256 hash-chain verification)
     - `OSCI PostgreSQL Stats` (cache hit ratio, active connections, DB size)

2. **Native PostgreSQL monitoring (production reference)**
   - In production, deploy Checkmk's official `mk_postgres.py` agent plugin (`/usr/lib/check_mk_agent/plugins/mk_postgres.py`) with `.pgpass` credentials outside Git (managed via secret store / Agent Bakery).
   - Monitor `pg_stat_database` (commits/rollbacks, cache hit ratio, DB size), `pg_stat_archiver` (failed WAL archives), and `pg_stat_replication` (streaming replication lag for HA clusters).

3. **Native Kubernetes monitoring (production reference)**
   - Per Checkmk official docs (`monitoring_kubernetes.html`), deploy the **Checkmk Cluster Collector** via Helm chart and configure the **Kubernetes Special Agent** against the API server for auto-discovery of nodes, deployments, pods, StatefulSets, and resource quotas.
