# Separate OCI backend key, never use the A1 workspace for this root.
variable "compartment_id" {
  type      = string
  sensitive = true
}
variable "subnet_id" {
  type      = string
  sensitive = true
}
variable "vcn_id" {
  type      = string
  sensitive = true
}
variable "operator_cidr" {
  type      = string
  sensitive = true
  validation {
    condition     = can(cidrnetmask(var.operator_cidr)) && endswith(var.operator_cidr, "/32")
    error_message = "Use the operator's single IPv4 address with /32."
  }
}
variable "ssh_public_key" {
  type      = string
  sensitive = true
  validation {
    condition     = can(regex("^ssh-(ed25519|rsa) [A-Za-z0-9+/=]+$", var.ssh_public_key))
    error_message = "Supply one public SSH key without its comment."
  }
}

variable "availability_domain" {
  type = string
  validation {
    condition     = endswith(var.availability_domain, "AP-SINGAPORE-1-AD-1")
    error_message = "Only Singapore AD-1 is approved."
  }
}

locals {
  expires = "2027-01-20T05:00:00Z"
  tags = {
    project       = "recaps"
    purpose       = "staging-trial"
    delete_before = local.expires
  }
}

data "oci_core_images" "ubuntu" {
  compartment_id           = var.compartment_id
  shape                    = "VM.Standard.E5.Flex"
  operating_system         = "Canonical Ubuntu"
  operating_system_version = "24.04"
  filter {
    name   = "display_name"
    values = ["Canonical-Ubuntu-24.04-2026.11.05-0"]
  }
}

resource "oci_core_network_security_group" "trial" {
  compartment_id = var.compartment_id
  vcn_id         = var.vcn_id
  display_name   = "recaps-trial"
  freeform_tags  = local.tags
}
resource "oci_core_network_security_group_security_rule" "ssh" {
  network_security_group_id = oci_core_network_security_group.trial.id
  direction                 = "INGRESS"
  protocol                  = "6"
  source                    = var.operator_cidr
  tcp_options {
    destination_port_range {
      min = 22
      max = 22
    }
  }
}
resource "oci_core_network_security_group_security_rule" "outbound" {
  network_security_group_id = oci_core_network_security_group.trial.id
  direction                 = "EGRESS"
  protocol                  = "all"
  destination               = "0.0.0.0/0"
}

resource "oci_core_instance" "trial" {
  compartment_id       = var.compartment_id
  availability_domain  = var.availability_domain
  display_name         = "recaps-staging-trial"
  shape                = "VM.Standard.E5.Flex"
  freeform_tags        = local.tags
  preserve_boot_volume = false
  shape_config {
    ocpus         = 2
    memory_in_gbs = 12
  }
  source_details {
    source_type             = "image"
    source_id               = one(data.oci_core_images.ubuntu.images).id
    boot_volume_size_in_gbs = 80
    boot_volume_vpus_per_gb = 10
  }
  create_vnic_details {
    subnet_id                 = var.subnet_id
    assign_public_ip          = true
    assign_private_dns_record = false
    nsg_ids                   = [oci_core_network_security_group.trial.id]
  }
  instance_options {
    are_legacy_imds_endpoints_disabled = true
  }
  metadata = { ssh_authorized_keys = var.ssh_public_key }
  lifecycle {
    precondition {
      condition     = timecmp(plantimestamp(), local.expires) < 0
      error_message = "Trial experiment has expired."
    }
  }
}
