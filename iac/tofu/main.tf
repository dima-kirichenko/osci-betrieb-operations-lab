# Optional Proxmox VM provisioning for GMKtec NucBox G3 Plus (Intel N150, 16GB RAM, 512GB SSD).
# No Packer image template is needed because bpg/proxmox imports the official Debian 12
# cloud image directly and customizes it via cloud-init + Ansible.

resource "proxmox_download_file" "debian12_cloud_image" {
  content_type = "import"
  datastore_id = var.datastore_import
  node_name    = var.node_name
  url          = var.cloud_image_url
  file_name    = "debian-12-genericcloud-amd64.qcow2"
}

resource "proxmox_virtual_environment_vm" "osci_lab" {
  name      = var.vm_name
  node_name = var.node_name
  vm_id     = var.vm_id
  tags      = ["osci-lab", "interview-demo", "managed-by-opentofu"]

  description = "OSCI-Betrieb Operations Lab (Debian 12, Docker Compose, optional k3s/Argo CD)."

  agent {
    enabled = true
  }

  cpu {
    cores = var.cpu_cores
    type  = "x86-64-v2-AES"
  }

  memory {
    dedicated = var.memory_mb
    floating  = 2048
  }

  disk {
    datastore_id = var.datastore_vm
    import_from  = proxmox_download_file.debian12_cloud_image.id
    interface    = "virtio0"
    iothread     = true
    discard      = "on"
    size         = var.disk_gb
  }

  network_device {
    bridge = var.network_bridge
    model  = "virtio"
  }

  operating_system {
    type = "l26"
  }

  stop_on_destroy = true

  initialization {
    datastore_id = var.datastore_vm

    ip_config {
      ipv4 {
        address = var.ipv4_address
        gateway = var.ipv4_address == "dhcp" ? null : var.ipv4_gateway
      }
    }

    user_account {
      username = var.vm_user
      keys     = var.ssh_public_key != "" ? [trimspace(var.ssh_public_key)] : []
    }
  }
}
