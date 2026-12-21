# OSCI-Betrieb Operations Lab

A self-contained, runnable operations demo built for the job interview:
**Systemadministrator\*in im OSCI-Betrieb** — *Deutsche Rentenversicherung Bund, Dezernat „IT-Betrieb“, Standort Würzburg (DSRV), Team OSCI und Statistics*.

It models the operational realities of an **OSCI-Intermediär** for public-administration data exchange (**XÖV**) on modern container infrastructure: double-envelope cryptography, PostgreSQL mailbox persistence & hash-chained audit logging, Checkmk Local Checks + Prometheus metrics, controlled fault injection for troubleshooting demos, hardened Kubernetes/Argo CD GitOps manifests, and optional Proxmox/OpenTofu + Ansible IaC.

> **Disclaimer (no invented employer internals, no real data, no secrets):**
> All messages, authority keys (`DE-TEST-*`), mailboxes, and certificates are **synthetic demo data**. No internal systems, procedures, or architecture details of Deutsche Rentenversicherung Bund / DSRV are claimed or reproduced. This demo uses standard Python `cryptography` primitives to illustrate the *Prinzip des doppelten Umschlags* — it is **not** a KoSIT-certified OSCI-Transport 1.2 library.

---

## Quick Start (One Command)

### On Linux / NixOS (with Docker running)
```bash
./scripts/start.sh
```
That single command builds the hardened non-root container image, starts **PostgreSQL 16** + the **OSCI-Intermediär** + Web Ops Console, waits for `/readyz`, seeds two synthetic demo messages, and prints live Checkmk Local Check output.

Open the live dashboard: **`http://127.0.0.1:8080`**

Stop cleanly:
```bash
./scripts/stop.sh          # keeps PostgreSQL volume
./scripts/stop.sh --clean  # removes volumes and resets DB
```

### NixOS devShell (no system-wide installs)
For optional tooling (`opentofu`, `ansible`, `kubectl`, `kustomize`, `helm`, `pytest`, `ruff`, `shellcheck`, `postgresql_16`):
```bash
nix develop
```

---

## Mapping to the Job Posting

| Requirement in Posting | Demonstrated Here |
| --- | --- |
| **OSCI-Intermediär / XÖV** | Double-envelope encryption (inner `ContentPackage` unreadable by Intermediär; outer `ControlBlock` + signature verified), SOAP/XML endpoint (`/osci/soap` with `AcceptDelivery`, `FetchDelivery`, `ProcessDelivery`), XXE guard, DVDV-style service lookup |
| **Container-Plattformen / Kubernetes** | Hardened non-root Dockerfile (`UID 10001`, `read_only: true`, `cap_drop: ALL`, `no-new-privileges`), Kustomize base + `dev` / `prod-ref` overlays, `pod-security.kubernetes.io/enforce: restricted`, `NetworkPolicy` default-deny, `PodDisruptionBudget`, probes |
| **Automatisierte Bereitstellung / Argo CD** | App-of-Apps GitOps manifests (`gitops/argocd/`) with `sync-wave` ordering (`0` platform, `1` monitoring ref) and the official Argo CD `Application` Lua health check |
| **Linux-Betriebssysteme** | Ansible `baseline` & `firewall` roles (SSH key-only hardening with `AllowTcpForwarding local`, `chrony` NTP for timestamp/signature integrity, `nftables` least-privilege firewall, `qemu-guest-agent`, `unattended-upgrades`) |
| **PostgreSQL** | Persistent mailbox state machine (`ACCEPTED → FETCHED → ACKNOWLEDGED` / `REJECTED`), advisory-locked SHA-256 hash-chained `audit_log`, live `pg_stat_database` cache hit ratio / connections / size monitoring, `scripts/backup-db.sh` (`pg_dump` + gzip + SHA-256 checksum) |
| **Monitoring (Checkmk)** | Official-format Checkmk Local Check script (`monitoring/checkmk/local/osci_intermediary.py` and `/api/checkmk`), Prometheus `/metrics` endpoint, production reference notes for `mk_postgres.py` + Checkmk Kubernetes Cluster Collector |
| **Fehleranalyse und -behebung** | Live fault injection (expired cert WARN/CRIT, mailbox backlog, invalid outer signature `OSCI-ERR-4012`, `/readyz` HTTP 503 degradation) + step-by-step triage & remediation |
| **IaC (Proxmox homelab)** | Credential-free dry-run-ready **OpenTofu** (`iac/tofu/`, `bpg/proxmox`) sized for **GMKtec NucBox G3 Plus (Intel N150, 16 GB RAM, 512 GB SSD)** + **Ansible** (`iac/ansible/`). No Packer needed (official Debian 12 cloud image + cloud-init). |

---

## Architecture

```mermaid
flowchart LR
  subgraph Presenter["Windows Presenter PC (LAN)"]
    BR["Browser<br/>http://localhost:8080"]
    SSH["OpenSSH Tunnel<br/>-L 8080:127.0.0.1:8080"]
    BR --> SSH
  end

  subgraph VM["Proxmox VM: osci-lab-01 (Debian 12, 4 vCPU, 8 GB RAM)"]
    APP["OSCI-Intermediär Demo<br/>FastAPI / Python 3.12 (UID 10001)<br/>127.0.0.1:8080"]
    PG["PostgreSQL 16<br/>mailboxes · messages · audit_log<br/>dvdv_entries · certificates"]
    CMK["Checkmk Local Check<br/>/usr/lib/check_mk_agent/local/"]
    SSH --> APP
    APP --> PG
    CMK --> APP
  end

  subgraph GitOps["Production Reference (k8s/ & gitops/)"]
    ARGO["Argo CD App-of-Apps<br/>sync-waves + Lua health check"]
    K8S["Kustomize dev / prod-ref<br/>PSA restricted · NetworkPolicy"]
    ARGO --> K8S
  end
```

### Primary / Official Sources & Explicit Assumptions

- **OSCI-Transport 1.2 & XÖV**: Coordinated by **KoSIT** (Koordinierungsstelle für IT-Standards) on behalf of IT-Planungsrat (`xoev.de/osci`, XRepository). Uses the *Prinzip des doppelten Umschlags* (inner end-to-end envelope + outer transport envelope) and asynchronous mailboxes (*Postfächer*). Real OSCI message types include e.g. `StoreDelivery`, `MediateDelivery`, and `FetchDelivery`; this demo simplifies the flow and uses its own demo labels `AcceptDelivery` / `ProcessDelivery` and the demo-internal error code `OSCI-ERR-4012`, which are **not** KoSIT operation names or error codes.
- **DVDV**: *Deutsches Verwaltungsdiensteverzeichnis* (operated by ITZBund for IT-Planungsrat) resolves authority keys and service descriptions to endpoints and certificates.
- **DSRV (public info)**: Datenstelle der Rentenversicherung, Berner Straße 1, 97084 Würzburg (`dsrv.info`) — central data acceptance/distribution hub for German statutory pension insurance.
- **Checkmk**: Official Local Check format `STATE "SERVICE NAME" METRICS TEXT` (`docs.checkmk.com`), `mk_postgres.py` (`postgres_stat_database`), and Kubernetes Cluster Collector + Special Agent.
- **Argo CD**: Official App-of-Apps health check Lua customization (`argo-cd.readthedocs.io`).
- **OpenTofu `bpg/proxmox`**: Native `initialization` block cloud-init + `proxmox_download_file` (`content_type = "import"`).

**Explicit Assumptions (not verified employer facts):**
1. The target VM OS in `iac/tofu` and `iac/ansible` assumes **Debian 12 (Bookworm)**; adapt package names if you use Ubuntu 24.04 or RHEL/Rocky.
2. In production, the DSRV likely operates in hardened, segmented network zones (DMZ/internal) behind corporate PKI/HSM and possibly commercial/certified OSCI intermediary software (e.g., Governikus-based stacks) — none of that is assumed as confirmed fact.
3. The GMKtec Proxmox host node name defaults to `pve` and bridge to `vmbr0` (`iac/tofu/variables.tf`). Adjust via `TF_VAR_*` at runtime if yours differ.

---

## Presenting from a Windows Machine on the Same LAN

The demo intentionally binds to `127.0.0.1:8080` inside the VM for security (zero unauthenticated exposure on the LAN). Reach it from your Windows presenter PC using Windows' built-in OpenSSH client in **PowerShell**:

### 1. Verify SSH Access & Open the Tunnel
Replace `<VM_IP>` with the IP address of your Proxmox VM (check Proxmox UI → Summary or `ip a` inside the VM):

```powershell
# Quick one-time SSH login check
ssh osciadmin@<VM_IP>

# Open SSH local port forward for the live browser dashboard (keep this terminal open!)
ssh -N -L 8080:127.0.0.1:8080 osciadmin@<VM_IP>
```
*(If you optionally also expose Argo CD on the VM later, append `-L 8443:127.0.0.1:8443`.)*

### 2. Open in Your Windows Browser
- **Web Ops Console:** `http://localhost:8080`
- **Raw Checkmk Local Checks:** `http://localhost:8080/api/checkmk`
- **Prometheus Metrics:** `http://localhost:8080/metrics`
- **Readiness Probe:** `http://localhost:8080/readyz`

### 3. Operate the Demo via a Second SSH Session (PowerShell)
```powershell
ssh osciadmin@<VM_IP>
cd /opt/osci-ops-lab   # or wherever you cloned the repo

# Start / check status / logs
./scripts/start.sh
docker compose ps
docker compose logs --tail=50 osci-intermediary

# Run the scripted CLI walkthrough (send, fetch/decrypt, bad sig, cert CRIT, reset, audit verify)
./scripts/demo-cli.sh

# Create and verify a compressed PostgreSQL backup + SHA-256 checksum
./scripts/backup-db.sh
```

### 4. Quick PowerShell API Smoke Checks (through the active SSH tunnel)
```powershell
Invoke-RestMethod http://localhost:8080/readyz
Invoke-RestMethod -Method Post http://localhost:8080/api/demo/send -ContentType "application/json" -Body '{"note":"Windows PowerShell Live Check"}'
Invoke-RestMethod http://localhost:8080/api/checkmk
```

### Troubleshooting Windows → VM Connectivity
- `Connection refused` on `localhost:8080`: confirm the `ssh -N -L 8080:127.0.0.1:8080 ...` window is still open and `./scripts/start.sh` succeeded on the VM.
- `ssh: Permission denied (publickey)`: pass your key explicitly: `ssh -i $env:USERPROFILE\.ssh\id_ed25519 osciadmin@<VM_IP>`.
- Tunnel works locally but hangs after sleep: close and re-run the `ssh -N -L ...` command (add `-o ServerAliveInterval=30 -o ServerAliveCountMax=3` to prevent idle drops during the 60–90 min interview!).

---

## Interview Presentation Playbook (60–90 min Video Call)

Suggested **12-minute live demo slot** (only share the demo when invited, keep the browser at 110–125% zoom):

1. **Context & Honesty (1 min):** State clearly that it's synthetic data on your own Proxmox homelab, highlighting the *Prinzip des doppelten Umschlags* and that you didn't assume internal DSRV details.
2. **Normal OSCI Flow (2.5 min):**
   - Click **XÖV-Testnachricht senden** → show `AcceptDelivery` SOAP/XML receipt.
   - Click the new message in the PostgreSQL table → show **encrypted `CipherValue` only** (*Intermediär is blind!*).
   - Click **Abholen & Entschlüsseln (Empfänger)** → show decrypted payload + `ACKNOWLEDGED` + SHA-256 audit entry.
3. **Security & Integrity (2 min):**
   - Click **Signaturfehler senden** → rejected with `OSCI-ERR-4012`, logged in hash-chained audit log.
   - Click **Audit-Kette prüfen** → verifies every row from genesis hash.
4. **Incident Simulation / Checkmk & Probes (3 min):**
   - Click **Postfach-Stau (+6)** + **Zertifikat 3d (CRIT)** → watch Checkmk Local Checks turn `WARN` / `CRIT` in real time.
   - Click **`/readyz → 503`** → explain how Kubernetes removes the Pod from Service endpoints while keeping `livenessProbe` (`/healthz`) alive so it doesn't crash-loop a dependency outage!
   - Click **Störungen zurücksetzen** → watch recovery to `HEALTHY / READY`.
5. **Automation, IaC & GitOps (2 min):**
   - Briefly show `k8s/base/osci-deployment.yaml` (PSA restricted, non-root, readOnlyRootFilesystem), `k8s/base/networkpolicy.yaml`, and `gitops/argocd/` (`sync-wave` + Lua health check).
   - Mention **OpenTofu** (`iac/tofu/`, N150 sizing, no Packer needed) + **Ansible** (`baseline` / `firewall` / `checkmk_agent`).
6. **Production Limits & Q&A (1.5 min):** Mention HSM/PKI, certified OSCI library, HA PostgreSQL (`pg_stat_replication` + `pg_stat_archiver`), BSI IT-Grundschutz, and Checkmk Enterprise/Cluster Collector.

---

## Optional IaC: Proxmox (GMKtec NucBox G3 Plus N150)

### 1. OpenTofu Dry-Run / Validation (Zero Credentials Required)
```bash
./scripts/tofu-dryrun.sh
```

### 2. Optional Provisioning (Credentials Supplied at Runtime Only!)
VM sizing is tuned for your **Intel N150 (4C/4T, 16 GB RAM, 512 GB SSD)**: `4 vCPU`, `8192 MiB RAM` (leaving ~8 GiB for Proxmox host / other lab VMs), `64 GiB virtio0` disk.

```bash
export PROXMOX_VE_ENDPOINT="https://<PROXMOX_IP>:8006/"
export PROXMOX_VE_API_TOKEN="tofu@pve!lab=<SECRET_TOKEN>"
export PROXMOX_VE_INSECURE="true"   # only for self-signed homelab TLS
export TF_VAR_ssh_public_key="$(cat ~/.ssh/id_ed25519.pub)"

cd iac/tofu
tofu init
tofu plan
# Review plan carefully before applying:
# tofu apply
```
*Why no Packer?* `bpg/proxmox` downloads the official Debian 12 cloud image directly (`content_type = "import"`), and cloud-init + Ansible handle configuration. Adding Packer would duplicate work with no benefit for a single VM.

### 3. Ansible Configuration (Baseline, Firewall, Docker, Checkmk Local Check)
```bash
cd iac/ansible
cp inventory/hosts.example.yml inventory/hosts.yml   # edit VM IP & user (gitignored)
ansible-playbook -i inventory/hosts.yml playbooks/site.yml --check --diff
# When happy:
ansible-playbook -i inventory/hosts.yml playbooks/site.yml
```

### 4. Optional k3s + Argo CD on the Proxmox VM
If you want to demo live Argo CD on the VM (8 GB RAM is enough for single-node k3s + Argo CD):
1. Install single-node k3s (with Traefik disabled if not needed) and build/import `osci-ops-lab:local`.
2. Apply `k8s/overlays/dev` via `kubectl apply -k k8s/overlays/dev` (after creating your own runtime Secret).
3. To demonstrate Argo CD App-of-Apps, apply `gitops/argocd/argocd-cm-healthcheck.yaml` and replace the placeholder `repoURL` in `gitops/argocd/root-app.yaml` and `apps/*.yaml` with your own Git mirror URL.

---

## Testing & Validation

```bash
# 1. Config, Kustomize, OpenTofu (no creds), Python syntax, Ansible syntax, secret scan
./scripts/validate.sh

# 2. Unit tests (crypto double-envelope, SOAP/XXE guard, audit chain, Checkmk format)
pytest tests/test_crypto_and_soap.py

# 3. Live end-to-end integration test (against running ./scripts/start.sh stack)
OSCI_RUN_LIVE_TESTS=1 pytest tests/test_live_integration.py
```

---

## Known Limits & Production Gaps

| Area | This Demo | Real Production OSCI-Intermediär |
| --- | --- | --- |
| **Protocol / Crypto** | Simplified SOAP/XML + JSON double-envelope (`AES-256-GCM`, `RSA-OAEP`, `RSA-PSS`) | KoSIT-certified OSCI-Transport 1.2 / 2.0 library, XML-Enc, XML-DSig, qualified/advanced signatures |
| **PKI & Keys** | Ephemeral self-signed CA on disk (`runtime/pki/`, mode `0600`); sender, intermediary, and receiver roles are simulated in one process, so key separation is **not** enforced — the intermediary logic stores ciphertext only, but the receiver key exists in the same runtime for the demo fetch | Central PKI / HSM / smartcard integration, CRL/OCSP checks, automated renewal |
| **DVDV** | Local PostgreSQL lookup table with 2 synthetic entries | Live DVDV integration with caching, failover, and signed service descriptions |
| **Database HA** | Single PostgreSQL 16 container + `pg_dump` script | HA cluster (e.g. Patroni/CNPG), streaming replication, WAL archiving (PITR), tested restores |
| **Security / Compliance** | Hardened containers, loopback binding, XXE guard, `nftables` | BSI IT-Grundschutz, strict DMZ/zone separation, mTLS, WAF, SIEM, external secret management |
| **Observability** | Checkmk Local Checks + Prometheus `/metrics` | Checkmk Enterprise/RAW with Agent Bakery, `mk_postgres.py`, Cluster Collector, alerting/on-call |
| **Auth / RBAC** | No login on loopback-only demo UI | Strict IAM/OIDC/mTLS + RBAC and audit attribution per operator |
