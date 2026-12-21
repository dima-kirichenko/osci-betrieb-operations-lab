# Optional Proxmox VM provisioning for GMKtec NucBox G3 Plus (Intel N150, 16GB RAM, 512GB SSD).
# Clones the existing Debian 13 cloud-init template (VM 9000, debian13-cloud) and customizes it
# via cloud-init + Ansible. No download or Packer template step is needed.

resource "proxmox_virtual_environment_vm" "osci_lab" {
  name      = var.vm_name
  node_name = var.node_name
  vm_id     = var.vm_id
  tags      = ["osci-lab", "interview-demo", "managed-by-opentofu"]

  description = "OSCI-Betrieb Operations Lab (Debian 13, Docker Compose, optional k3s/Argo CD)."

  clone {
    vm_id = var.template_vm_id
    full  = true
  }

  agent {
    enabled = true
  }

  cpu {
    cores = var.cpu_cores
    type  = "host"
  }

  memory {
    dedicated = var.memory_mb
  }

  disk {
    datastore_id = var.datastore_vm
    interface    = "scsi0"
    size         = var.disk_gb
  }

  network_device {
    bridge = var.network_bridge
    model  = "virtio"
  }

  stop_on_destroy = true

  initialization {
    ip_config {
      ipv4 {
        address = var.ipv4_address
        gateway = var.ipv4_address == "dhcp" ? null : var.ipv4_gateway
      }
    }

    dns {
      servers = var.dns_servers
    }

    user_account {
      username = var.vm_user
      keys     = length(var.ssh_public_keys) > 0 ? var.ssh_public_keys : (var.ssh_public_key != "" ? [trimspace(var.ssh_public_key)] : [])
    }
  }
}

resource "proxmox_virtual_environment_vm" "osci_k3s" {
  name      = var.k3s_vm_name
  node_name = var.node_name
  vm_id     = var.k3s_vm_id
  tags      = ["osci-lab", "interview-demo", "k3s", "managed-by-opentofu"]

  description = "OSCI-Betrieb Operations Lab - optional single-node k3s + Argo CD bonus VM (Debian 13)."

  clone {
    vm_id = var.template_vm_id
    full  = true
  }

  agent {
    enabled = true
  }

  cpu {
    cores = var.cpu_cores
    type  = "host"
  }

  memory {
    dedicated = var.memory_mb
  }

  disk {
    datastore_id = var.datastore_vm
    interface    = "scsi0"
    size         = var.disk_gb
  }

  network_device {
    bridge = var.network_bridge
    model  = "virtio"
  }

  stop_on_destroy = true

  initialization {
    ip_config {
      ipv4 {
        address = var.k3s_ipv4_address
        gateway = var.ipv4_gateway
      }
    }

    dns {
      servers = var.dns_servers
    }

    user_account {
      username = var.vm_user
      keys     = length(var.ssh_public_keys) > 0 ? var.ssh_public_keys : (var.ssh_public_key != "" ? [trimspace(var.ssh_public_key)] : [])
    }
  }
}
