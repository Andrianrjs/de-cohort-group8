# L10: column-level access by data class (docs/governance.md, ADR-0010).
#
# One taxonomy, two policy tags we enforce today. A column carrying a tag can
# only be read by principals holding Fine-Grained Reader on that tag: everyone
# else, project Owners included, gets "Access Denied" on that column, while the
# other columns of the table stay readable.
#
# Terraform owns the taxonomy, the tags and who may read them. Which COLUMN
# carries which tag is set on the tables by infra/policy_tags/apply_policy_tags.py:
# the tables belong to their writers (L04 SQL), not to Terraform (docs/infra.md).

resource "google_data_catalog_taxonomy" "classes" {
  region                 = var.region # must be the datasets' location
  display_name           = "${var.group}-data-classes"
  description            = "Data classes of group 8 (docs/governance.md). Enforced: pii-identifier, unclassified-free-text."
  activated_policy_types = ["FINE_GRAINED_ACCESS_CONTROL"]
}

resource "google_data_catalog_policy_tag" "pii_identifier" {
  taxonomy     = google_data_catalog_taxonomy.classes.id
  display_name = "pii-identifier"
  description  = "Identifies a person on its own or with one join: buyer_id, c_id, address_id."
}

resource "google_data_catalog_policy_tag" "unclassified" {
  taxonomy     = google_data_catalog_taxonomy.classes.id
  display_name = "unclassified-free-text"
  description  = "Free text written by customers (review text and title). May contain anything, names and phone numbers included."
}

# Engineers read both classes (access matrix). Applied in a SECOND apply, after
# the refusal was seen (docs/governance.md, section 3): with no reader at all,
# even the person who tagged the column is refused, which is the proof that the
# tag is enforced and not decorative.
resource "google_data_catalog_policy_tag_iam_member" "engineers_read_pii" {
  for_each   = toset(var.engineers)
  policy_tag = google_data_catalog_policy_tag.pii_identifier.id
  role       = "roles/datacatalog.categoryFineGrainedReader"
  member     = each.value
}

resource "google_data_catalog_policy_tag_iam_member" "engineers_read_free_text" {
  for_each   = toset(var.engineers)
  policy_tag = google_data_catalog_policy_tag.unclassified.id
  role       = "roles/datacatalog.categoryFineGrainedReader"
  member     = each.value
}

output "policy_tag_pii_identifier" {
  value = google_data_catalog_policy_tag.pii_identifier.id
}

output "policy_tag_unclassified" {
  value = google_data_catalog_policy_tag.unclassified.id
}
