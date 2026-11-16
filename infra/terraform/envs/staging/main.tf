# Staging serving stack in the tt-staging account (ARCHITECTURE sections 17.3 and 19):
# the production shape, smaller: two AZs, one NAT gateway, single-AZ database, one Redis node.

data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  name = "tt-staging"
  azs  = slice(data.aws_availability_zones.available.names, 0, 2)
}

module "network" {
  source = "../../modules/network"

  name         = local.name
  region       = var.region
  vpc_cidr     = "10.21.0.0/16" # production uses 10.20.0.0/16
  azs          = local.azs
  nat_gateways = 1
}

module "data" {
  source = "../../modules/data"

  name                       = local.name
  data_subnet_ids            = module.network.data_subnet_ids
  database_security_group_id = module.network.database_security_group_id
  redis_security_group_id    = module.network.redis_security_group_id

  db_instance_class        = "db.t4g.medium"
  db_allocated_storage_gb  = 50
  db_multi_az              = false
  db_backup_retention_days = 7
  deletion_protection      = false
  redis_node_type          = "cache.t4g.micro"
  redis_nodes              = 1
}

module "app" {
  source = "../../modules/app"

  name        = local.name
  region      = var.region
  environment = "staging"

  vpc_id                = module.network.vpc_id
  public_subnet_ids     = module.network.public_subnet_ids
  app_subnet_ids        = module.network.app_subnet_ids
  alb_security_group_id = module.network.alb_security_group_id
  app_security_group_id = module.network.app_security_group_id
  certificate_arn       = var.certificate_arn

  api_image_tag       = var.api_image_tag
  dashboard_image_tag = var.dashboard_image_tag

  api_hostnames       = ["api.${var.domain}", "sandbox.api.${var.domain}"]
  dashboard_hostnames = ["app.${var.domain}"]
  live_api_hosts      = ["api.${var.domain}"]
  sandbox_api_hosts   = ["sandbox.api.${var.domain}"]
  app_base_url        = "https://app.${var.domain}"
  email_domain        = var.domain

  api_desired_count       = 1
  dashboard_desired_count = 1
  api_cpu                 = 512
  api_memory              = 1024
  log_retention_days      = 14
  deletion_protection     = false

  redis_endpoint                   = module.data.redis_endpoint
  queue_urls                       = module.data.queue_urls
  queue_arns                       = module.data.queue_arns
  cog_bucket                       = module.data.cog_bucket
  cog_bucket_arn                   = module.data.cog_bucket_arn
  coordinates_key_arn              = module.data.coordinates_key_arn
  storage_key_arn                  = module.data.storage_key_arn
  database_url_secret_arn          = module.data.database_url_secret_arn
  migrator_database_url_secret_arn = module.data.migrator_database_url_secret_arn
  jwt_secret_arn                   = module.data.jwt_secret_arn
}

module "github_deploy" {
  source = "../../modules/github_deploy"

  name                 = local.name
  github_repository    = var.github_repository
  ecr_repository_arns  = module.app.ecr_repository_arns
  ecs_cluster_name     = module.app.cluster_name
  task_family_prefix   = local.name
  passable_role_arns   = concat([module.app.execution_role_arn], module.app.task_role_arns)
  create_oidc_provider = var.create_github_oidc_provider
}
