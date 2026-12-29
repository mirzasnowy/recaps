variable "tenancy_id" {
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
variable "budget_recipient" {
  type      = string
  sensitive = true
}
variable "open_web" {
  type        = bool
  default     = false
  description = "Require explicit approval before enabling HTTP and HTTPS ingress."
}

data "oci_identity_availability_domains" "home" {
  compartment_id = var.tenancy_id
}
data "oci_objectstorage_namespace" "home" {
  compartment_id = var.tenancy_id
}
data "oci_core_images" "ubuntu" {
  compartment_id = var.tenancy_id
  shape          = "VM.Standard.A1.Flex"
  sort_by        = "TIMECREATED"
  sort_order     = "DESC"
  filter {
    name   = "display_name"
    values = ["^Canonical-Ubuntu-24\\.04-aarch64-.*"]
    regex  = true
  }
}
resource "oci_identity_compartment" "beta" {
  compartment_id = var.tenancy_id
  name           = "recaps-beta"
  description    = "Recaps isolated beta"
  enable_delete  = false
}

locals {
  compartment = oci_identity_compartment.beta.id
  cidr        = "10.81.0.0/24"
}

resource "oci_core_vcn" "beta" {
  compartment_id = local.compartment
  cidr_blocks    = [local.cidr]
  display_name   = "recaps-beta"
}
resource "oci_core_internet_gateway" "gateway" {
  compartment_id = local.compartment
  vcn_id         = oci_core_vcn.beta.id
  enabled        = true
}
resource "oci_core_route_table" "routes" {
  compartment_id = local.compartment
  vcn_id         = oci_core_vcn.beta.id
  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.gateway.id
  }
}
# The VCN's default security list would otherwise allow broader ingress.
resource "oci_core_security_list" "empty" {
  compartment_id = local.compartment
  vcn_id         = oci_core_vcn.beta.id
  display_name   = "use-nsg-only"
}
resource "oci_core_subnet" "origin" {
  compartment_id    = local.compartment
  vcn_id            = oci_core_vcn.beta.id
  cidr_block        = local.cidr
  route_table_id    = oci_core_route_table.routes.id
  security_list_ids = [oci_core_security_list.empty.id]
}
resource "oci_core_network_security_group" "origin" {
  compartment_id = local.compartment
  vcn_id         = oci_core_vcn.beta.id
}
resource "oci_core_network_security_group_security_rule" "ingress" {
  for_each                  = var.open_web ? toset(["22", "80", "443"]) : toset(["22"])
  network_security_group_id = oci_core_network_security_group.origin.id
  direction                 = "INGRESS"
  protocol                  = "6"
  source                    = each.key == "22" ? var.operator_cidr : "0.0.0.0/0"
  tcp_options {
    destination_port_range {
      min = tonumber(each.key)
      max = tonumber(each.key)
    }
  }
}
resource "oci_core_network_security_group_security_rule" "egress" {
  network_security_group_id = oci_core_network_security_group.origin.id
  direction                 = "EGRESS"
  protocol                  = "all"
  destination               = "0.0.0.0/0"
}
resource "oci_core_instance" "origin" {
  compartment_id      = local.compartment
  availability_domain = data.oci_identity_availability_domains.home.availability_domains[0].name
  display_name        = "recaps-beta"
  shape               = "VM.Standard.A1.Flex"
  shape_config {
    ocpus         = 2
    memory_in_gbs = 12
  }
  source_details {
    source_type             = "image"
    source_id               = data.oci_core_images.ubuntu.images[0].id
    boot_volume_size_in_gbs = 100
    boot_volume_vpus_per_gb = 10
  }
  create_vnic_details {
    subnet_id                 = oci_core_subnet.origin.id
    assign_public_ip          = true
    assign_private_dns_record = false
    nsg_ids                   = [oci_core_network_security_group.origin.id]
  }
  instance_options {
    are_legacy_imds_endpoints_disabled = true
  }
  metadata = { ssh_authorized_keys = var.ssh_public_key }
  lifecycle {
    prevent_destroy = true
    ignore_changes  = [source_details[0].source_id]
  }
}
resource "oci_objectstorage_bucket" "backup" {
  compartment_id = local.compartment
  namespace      = data.oci_objectstorage_namespace.home.namespace
  name           = "recaps-beta-backup"
  access_type    = "NoPublicAccess"
  versioning     = "Enabled"
  lifecycle { prevent_destroy = true }
}
resource "oci_budget_budget" "guard" {
  compartment_id = var.tenancy_id
  display_name   = "recaps-beta-spend-warning"
  amount         = 1
  reset_period   = "MONTHLY"
  target_type    = "COMPARTMENT"
  targets        = [local.compartment]
}
resource "oci_budget_alert_rule" "actual" {
  budget_id      = oci_budget_budget.guard.id
  type           = "ACTUAL"
  threshold      = 1
  threshold_type = "PERCENTAGE"
  recipients     = var.budget_recipient
  display_name   = "recaps-beta-actual-spend"
}
