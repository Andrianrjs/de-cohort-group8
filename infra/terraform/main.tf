# What lessons 2 to 6 created by hand, declared. From L09 every resource
# carries the label convention of docs/costs.md: team and managed-by come from
# the provider (providers.tf), component and owner are set here. Every resource below was
# ADOPTED (imports.tf), not created: the goal is `terraform plan` printing
# "No changes", not a file that would work on an empty project.
# Why each one exists: docs/infra.md, section 3.

# ---------------------------------------------------------------------------
# Cloud Storage: the bronze bucket (L02), lifecycle as in infra/lifecycle.json.
# ---------------------------------------------------------------------------
resource "google_storage_bucket" "bronze" {
  name     = "data-engineering-i1-${var.group}"
  location = "EUROPE-WEST1" # changing it would DESTROY and recreate the bucket
  # Not managed here, on purpose: anything the plan shows as "(known after
  # apply)" or that Google sets by default is left out, so the plan compares
  # only what we decided. Values read with
  # `gcloud storage buckets describe gs://data-engineering-i1-g08`: docs/infra.md.

  # A `terraform destroy` must never empty bronze.
  force_destroy = false

  # Read from the bucket on import (docs/infra.md, section 1): Google-managed
  # encryption only; customer-supplied keys refused. Set by Google, not by us,
  # but declared so that the plan does not try to remove it.
  encryption {
    google_managed_encryption_enforcement_config {
      restriction_mode = "NotRestricted"
    }
    customer_managed_encryption_enforcement_config {
      restriction_mode = "NotRestricted"
    }
    customer_supplied_encryption_enforcement_config {
      restriction_mode = "FullyRestricted"
    }
  }

  labels = {
    component = "bronze"
    owner     = "rajesy"
  }

  # infra/lifecycle.json, as code: colder classes as bronze ages, never deleted.
  lifecycle_rule {
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
    condition {
      age            = 30
      matches_prefix = ["bronze/"]
    }
  }

  lifecycle_rule {
    action {
      type          = "SetStorageClass"
      storage_class = "COLDLINE"
    }
    condition {
      age            = 90
      matches_prefix = ["bronze/"]
    }
  }

  lifecycle_rule {
    action {
      type          = "SetStorageClass"
      storage_class = "ARCHIVE"
    }
    condition {
      age            = 365
      matches_prefix = ["bronze/"]
    }
  }

  lifecycle {
    # The bucket holds the only raw copy of everything: Terraform refuses any
    # plan that would delete it, whatever the configuration says.
    prevent_destroy = true
  }
}

# ---------------------------------------------------------------------------
# BigQuery: one dataset per layer (L04, L05). dbt writes silver and gold;
# Terraform owns the datasets, never the tables inside them.
# ---------------------------------------------------------------------------
resource "google_bigquery_dataset" "bronze" {
  dataset_id  = "${var.group}_bronze"
  location    = var.region
  description = "Groupe 08 - L04" # as set in L04, kept on import

  labels = {
    component = "bronze"
    owner     = "ugo"
  }
  # External tables over the bucket (warehouse/01_external_tables.sql).

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_bigquery_dataset" "warehouse" {
  dataset_id  = "${var.group}_warehouse"
  location    = var.region
  description = "Groupe 08 - L04" # as set in L04, kept on import

  labels = {
    component = "warehouse"
    owner     = "ugo"
  }
  # L04 working set and its evidence tables; read by nothing since L05.
}

resource "google_bigquery_dataset" "silver" {
  dataset_id = "${var.group}_silver"
  location   = var.region

  labels = {
    component = "silver"
    owner     = "ugo"
  }
  # dbt views (ADR-0005).
}

resource "google_bigquery_dataset" "gold" {
  dataset_id = "${var.group}_gold"
  location   = var.region

  labels = {
    component = "gold"
    owner     = "ugo"
  }
  # dbt tables: what the ML team and the analysts read.

  lifecycle {
    prevent_destroy = true
  }
}
