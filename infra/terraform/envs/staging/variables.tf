variable "region" {
  type    = string
  default = "af-south-1"
}

variable "account_id" {
  description = "AWS account id of tt-staging. A guard against applying to the wrong account."
  type        = string
}

variable "certificate_arn" {
  description = "ACM certificate (same region) for the staging hostnames."
  type        = string
}

variable "domain" {
  description = "Staging domain; hostnames are api.<domain>, sandbox.api.<domain>, app.<domain>."
  type        = string
  default     = "staging.terratrix.io"
}

variable "api_image_tag" {
  type    = string
  default = "latest"
}

variable "dashboard_image_tag" {
  type    = string
  default = "latest"
}

variable "github_repository" {
  description = "owner/name of the repository allowed to deploy to this account."
  type        = string
  default     = "Yusasive/TerraTrix"
}

variable "create_github_oidc_provider" {
  description = "Set false if the account already has the GitHub OIDC provider."
  type        = bool
  default     = true
}
