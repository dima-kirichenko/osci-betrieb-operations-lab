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

variable "template_vm_id" {
  description = "Proxmox VM ID of the Debian 13 cloud-init template to clone (debian13-cloud)."
  type        = number
  default     = 9000
}

variable "vm_name" {
  description = "Hostname of the provisioned OSCI lab VM."
  type        = string
  default     = "osci-lab-01"
}

variable "k3s_vm_id" {
  description = "Numeric VM ID for the optional k3s/Argo CD bonus VM."
  type        = number
  default     = 211
}

variable "k3s_vm_name" {
  description = "Hostname of the optional k3s/Argo CD bonus VM."
  type        = string
  default     = "osci-lab-k3s"
}

variable "k3s_ipv4_address" {
  description = "Static IPv4 CIDR for the k3s VM."
  type        = string
  default     = "192.168.178.30/24"
}

variable "datastore_vm" {
  description = "Proxmox storage pool for VM disks."
  type        = string
  default     = "local-lvm"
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
  description = "Single SSH public key injected via cloud-init (supply via TF_VAR_ssh_public_key)."
  type        = string
  default     = ""
}

variable "ssh_public_keys" {
  description = "List of SSH public keys injected via cloud-init (preferred over ssh_public_key)."
  type        = list(string)
  default     = []
}

variable "ipv4_address" {
  description = "Static IPv4 CIDR (e.g. 192.168.178.29/24) or 'dhcp'."
  type        = string
  default     = "dhcp"
}

variable "ipv4_gateway" {
  description = "IPv4 gateway (required only when ipv4_address is static)."
  type        = string
  default     = ""
}

variable "dns_servers" {
  description = "DNS servers configured via cloud-init."
  type        = list(string)
  default     = ["192.168.178.1"]
}
