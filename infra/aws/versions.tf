terraform {
  required_version = "~> 1.17"

  # Terraform's memory of what it made. aws.sh fills in the bucket name, which contains the account number.
  backend "s3" {
    key          = "mounttrave.tfstate"
    use_lockfile = true
    encrypt      = true
  }

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.9"
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project   = "mounttrave"
      ManagedBy = "terraform"
    }
  }
}
