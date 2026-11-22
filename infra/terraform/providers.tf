# Settings every google_* resource inherits, so project and region are not
# repeated on each one. Credentials: the gcloud application-default login of
# whoever runs plan or apply. No key file exists, and none is wanted.
provider "google" {
  project = var.project_id
  region  = var.region
}
