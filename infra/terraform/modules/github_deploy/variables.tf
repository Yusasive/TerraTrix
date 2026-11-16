variable "name" {
  type = string
}

variable "github_repository" {
  description = "owner/name of the repository whose workflows may deploy."
  type        = string
}

variable "branch" {
  type    = string
  default = "main"
}

variable "ecr_repository_arns" {
  type = list(string)
}

variable "ecs_cluster_name" {
  type = string
}

variable "task_family_prefix" {
  description = "Task definition family prefix the role may register and run, e.g. tt-staging."
  type        = string
}

variable "passable_role_arns" {
  description = "ECS execution and task roles the deploy may hand to tasks."
  type        = list(string)
}

variable "create_oidc_provider" {
  description = "One GitHub OIDC provider per account: set false if it already exists."
  type        = bool
  default     = true
}
