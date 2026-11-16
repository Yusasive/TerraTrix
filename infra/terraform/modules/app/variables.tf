variable "name" {
  type = string
}

variable "region" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "public_subnet_ids" {
  type = list(string)
}

variable "app_subnet_ids" {
  type = list(string)
}

variable "alb_security_group_id" {
  type = string
}

variable "app_security_group_id" {
  type = string
}

variable "certificate_arn" {
  description = "ACM certificate in the same region, covering the API and app hostnames."
  type        = string
}

variable "api_image_tag" {
  description = "Tag of the risk-api image in ECR. Built and pushed by CI (M1-E2)."
  type        = string
  default     = "latest"
}

variable "dashboard_image_tag" {
  type    = string
  default = "latest"
}

variable "api_hostnames" {
  description = "Host headers routed to the API (live and sandbox share a target group, ADR-007)."
  type        = list(string)
}

variable "dashboard_hostnames" {
  type = list(string)
}

variable "api_desired_count" {
  type    = number
  default = 2
}

variable "dashboard_desired_count" {
  type    = number
  default = 2
}

variable "api_cpu" {
  type    = number
  default = 1024
}

variable "api_memory" {
  type    = number
  default = 2048
}

variable "environment" {
  description = "staging or production; sets TT_ENV."
  type        = string
}

variable "app_base_url" {
  description = "Public dashboard origin, used in emailed links."
  type        = string
}

variable "live_api_hosts" {
  type = list(string)
}

variable "sandbox_api_hosts" {
  type = list(string)
}

variable "redis_endpoint" {
  type = string
}

variable "queue_urls" {
  type = map(string)
}

variable "queue_arns" {
  type = list(string)
}

variable "cog_bucket" {
  type = string
}

variable "cog_bucket_arn" {
  type = string
}

variable "coordinates_key_arn" {
  type = string
}

variable "storage_key_arn" {
  type = string
}

variable "database_url_secret_arn" {
  type = string
}

variable "jwt_secret_arn" {
  type = string
}

variable "log_retention_days" {
  type    = number
  default = 30
}

variable "deletion_protection" {
  type    = bool
  default = true
}

variable "email_domain" {
  description = "Domain verified in SES for outgoing mail (sign-up and password reset)."
  type        = string
}

variable "migrator_database_url_secret_arn" {
  type = string
}
