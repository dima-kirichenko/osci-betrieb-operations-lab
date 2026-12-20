variable "node_name" {
  description = "Proxmox VE node name (GMKtec NucBox G3 Plus)."
  type        = string
  default     = "pve"
}

variable "vm_id" {
  description = "Numeric VM ID on Proxmox."
  type        = number
  default     = 210
}

variable "vm_name" {
  description = "Hostname of the provisioned OSCI lab VM."
  type        = string
  default     = "osci-lab-01"
}

variable "datastore_vm" {
  description = "Proxmox storage pool for VM disks."
  type        = string
  default     = "local-lvm"
}

variable "datastore_import" {
  description = "Proxmox storage pool for downloaded cloud images (content type: import)."
  type        = string
  default     = "local"
}

variable "network_bridge" {
  description = "Proxmox bridge attached to the LAN."
  type        = string
  default     = "vmbr0"
}

variable "cpu_cores" {
  description = "vCPU cores (GMKtec N150 has 4 cores / 4 threads)."
  type        = number
  default     = 4
}

variable "memory_mb" {
  description = "VM RAM in MiB (leaves ~8 GiB for Proxmox host / optional extra VMs on 16 GiB N150)."
  type        = number
  default     = 8192
}

variable "disk_gb" {
  description = "Root disk size in GiB (512 GiB SSD on host)."
  type        = number
  default     = 64
}

variable "vm_user" {
  description = "Cloud-init admin user."
  type        = string
  default     = "osciadmin"
}

variable "ssh_public_key" {
  description = "SSH public key injected via cloud-init (supply via TF_VAR_ssh_public_key)."
  type        = string
  default     = ""
}

variable "ipv4_address" {
  description = "Static IPv4 CIDR (e.g. 192.168.1.50/24) or 'dhcp'."
  type        = string
  default     = "dhcp"
}

variable "ipv4_gateway" {
  description = "IPv4 gateway (required only when ipv4_address is static)."
  type        = string
  default     = ""
}

variable "cloud_image_url" {
  description = "Official Debian 12 generic cloud image URL (no Packer template needed)."
  type        = string
  default     = "https://cloud.debian.org/images/cloud/bookworm/latest/debian-12-genericcloud-amd64.qcow2"
}
