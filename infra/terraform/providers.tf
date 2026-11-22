# Settings every google_* resource inherits, so project and region are not
# repeated on each one. Credentials: the gcloud application-default login of
# whoever runs plan or apply. No key file exists, and none is wanted.
provider "google" {
  project = var.project_id
  region  = var.region

  # L09: the two labels that are the same on every resource we own. The other
  # two (component, owner) are per resource, in main.tf. Convention and why
  # each key exists: docs/costs.md, section 1.
  default_labels = {
    team       = "g08"
    managed-by = "terraform"
  }
}
