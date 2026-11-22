# Terraform itself: which version, which provider, and where the state lives.
terraform {
  # import blocks and -generate-config-out need 1.5; the course pins 1.9.
  required_version = ">= 1.9"

  required_providers {
    google = {
      source = "hashicorp/google"
      # 8.4 and later 8.x, never 9.x by surprise. The exact build is pinned by
      # .terraform.lock.hcl, which is committed.
      version = "~> 8.4"
    }
  }

  # Shared, versioned, locked state (ADR-0008). The bucket was made by hand,
  # once: Terraform cannot store its state in a bucket it has yet to create.
  backend "gcs" {
    bucket = "data-engineering-i1-g08-tfstate"
    prefix = "platform"
  }
}
