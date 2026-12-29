terraform {
  required_version = ">= 1.14, < 2"
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = "~> 7.0"
    }
  }
  backend "oci" {}
}

provider "oci" {
  region              = "ap-singapore-1"
  config_file_profile = "DEFAULT"
}
