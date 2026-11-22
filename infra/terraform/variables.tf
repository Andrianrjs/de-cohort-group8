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
