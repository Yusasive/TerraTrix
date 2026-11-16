terraform {
  required_version = ">= 1.9"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
  }

  # State lives in S3 with locking once the tt-staging account has its state bucket.
  # Until then run with local state; uncomment and fill in, then `terraform init -migrate-state`.
  # backend "s3" {
  #   bucket       = "tt-staging-terraform-state-<account-id>"
  #   key          = "serving/staging.tfstate"
  #   region       = "af-south-1"
  #   use_lockfile = true
  #   encrypt      = true
  # }
}

provider "aws" {
  region = var.region

  # Refuse to run against the wrong account: set this to the tt-staging account id.
  allowed_account_ids = [var.account_id]

  default_tags {
    tags = {
      Project     = "terratrix"
      Environment = "staging"
      ManagedBy   = "terraform"
    }
  }
}
