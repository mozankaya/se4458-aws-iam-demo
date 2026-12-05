terraform {
  required_version = ">= 1.6"

  required_providers {
    aws     = { source = "hashicorp/aws", version = "~> 6.0" }
    random  = { source = "hashicorp/random", version = "~> 3.6" }
    archive = { source = "hashicorp/archive", version = "~> 2.4" }
    local   = { source = "hashicorp/local", version = "~> 2.5" }
  }
}

locals {
  region = "eu-central-1"

  # One entry per role: the group that may assume it and the demo user in that group.
  roles = {
    developer = { group = "Developers", user = "ayse" }
    analyst   = { group = "Analysts", user = "mehmet" }
    admin     = { group = "Admins", user = "admin-user" }
  }
}

provider "aws" {
  region = local.region

  default_tags {
    tags = { Project = "iamdemo" }
  }
}

# The account we deploy into: used in trust policies and the MFA serial.
data "aws_caller_identity" "current" {}
