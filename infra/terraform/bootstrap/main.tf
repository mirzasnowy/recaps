terraform {
  required_version = ">= 1.14, < 2"
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = "~> 7.0"
    }
  }
}

provider "oci" {
  region              = "ap-singapore-1"
  config_file_profile = "DEFAULT"
}
variable "tenancy_id" {
  type      = string
  sensitive = true
}
data "oci_objectstorage_namespace" "home" {
  compartment_id = var.tenancy_id
}
resource "oci_objectstorage_bucket" "state" {
  compartment_id = var.tenancy_id
  namespace      = data.oci_objectstorage_namespace.home.namespace
  name           = "recaps-beta-state"
  access_type    = "NoPublicAccess"
  versioning     = "Enabled"
  lifecycle { prevent_destroy = true }
}
