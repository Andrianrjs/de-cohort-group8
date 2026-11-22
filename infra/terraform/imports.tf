# Adoption: each block tells Terraform "this already exists, take it over".
# Kept after the import on purpose: it documents that these resources were made
# by hand first, and a fresh clone with the same state re-plans to no changes.

import {
  to = google_storage_bucket.bronze
  id = "data-engineering-i1-g08"
}

import {
  to = google_bigquery_dataset.bronze
  id = "projects/data-engineering-i1/datasets/g08_bronze"
}

import {
  to = google_bigquery_dataset.warehouse
  id = "projects/data-engineering-i1/datasets/g08_warehouse"
}

import {
  to = google_bigquery_dataset.silver
  id = "projects/data-engineering-i1/datasets/g08_silver"
}

import {
  to = google_bigquery_dataset.gold
  id = "projects/data-engineering-i1/datasets/g08_gold"
}
