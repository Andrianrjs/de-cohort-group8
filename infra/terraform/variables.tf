variable "project_id" {
  description = "The shared course project. We do not own it: see docs/infra.md."
  type        = string
  default     = "data-engineering-i1"
}

variable "region" {
  description = "Everything of ours lives in one region: no cross-region transfer, ever."
  type        = string
  default     = "europe-west1"
}

variable "group" {
  description = "Our prefix in the shared project (bucket and datasets)."
  type        = string
  default     = "g08"
}

variable "engineers" {
  description = "Principals in the Engineer row of the access matrix (docs/governance.md): may read pii-identifier and unclassified columns. Was empty for the first apply of L10, on purpose (the refusal test)."
  type        = list(string)
  default = [
    "user:cmarco@albertschool.com",
    "user:ureboullet@albertschool.com",
    "user:rraveloarimanga@albertschool.com",
  ]
}
