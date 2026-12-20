output "vm_name" {
  description = "Provisioned VM hostname."
  value       = proxmox_virtual_environment_vm.osci_lab.name
}

output "vm_id" {
  description = "Proxmox VM ID."
  value       = proxmox_virtual_environment_vm.osci_lab.vm_id
}

output "ipv4_addresses" {
  description = "Reported IPv4 addresses (requires qemu-guest-agent running inside VM)."
  value       = proxmox_virtual_environment_vm.osci_lab.ipv4_addresses
}
