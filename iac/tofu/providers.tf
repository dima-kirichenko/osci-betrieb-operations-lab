# Credentials are supplied strictly at runtime via environment variables:
#   export PROXMOX_VE_ENDPOINT="https://<proxmox-ip>:8006/"
#   export PROXMOX_VE_API_TOKEN="tofu@pve!lab=<token-secret>"
#   export PROXMOX_VE_INSECURE="true"   # only for self-signed homelab TLS certs
# Never commit tokens, passwords, or private keys to this repository.

provider "proxmox" {
  # Intentionally empty so bpg/proxmox reads PROXMOX_VE_* env vars at runtime.
  # Allows `tofu init -backend=false && tofu validate` with zero credentials.
  ssh {
    agent = true
  }
}
