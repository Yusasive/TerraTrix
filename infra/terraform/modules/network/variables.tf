variable "name" {
  description = "Prefix for resource names, e.g. tt-staging."
  type        = string
}

variable "vpc_cidr" {
  type = string
}

variable "azs" {
  description = "Availability zones to use (2 for staging, 3 for production)."
  type        = list(string)
}

variable "nat_gateways" {
  description = "1 in the MVP, one per AZ later (ARCHITECTURE section 19.1)."
  type        = number
  default     = 1

  validation {
    condition     = var.nat_gateways >= 1
    error_message = "At least one NAT gateway is needed for webhook delivery and image pulls."
  }
}

variable "interface_endpoints" {
  description = "AWS services reached through interface VPC endpoints instead of the NAT gateway."
  type        = list(string)
  default     = ["sqs", "kms", "secretsmanager", "ecr.api", "ecr.dkr", "logs"]
}

variable "region" {
  type = string
}
