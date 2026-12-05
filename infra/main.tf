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
  # The home region of the AWS free plan project: the account's service control
  # policies (SCPs) block creating S3 buckets and Lambda functions elsewhere.
  region = "eu-north-1"

  # One entry per role: the demo user who may assume it.
  roles = {
    developer = "ayse"
    analyst   = "mehmet"
    admin     = "admin-user"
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
