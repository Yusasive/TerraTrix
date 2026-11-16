output "alb_dns_name" {
  description = "Point the staging hostnames (CNAME or alias) here."
  value       = module.app.alb_dns_name
}

output "api_repository_url" { value = module.app.api_repository_url }
output "dashboard_repository_url" { value = module.app.dashboard_repository_url }
output "cog_bucket" {
  description = "Upload data/derived/cog/flood_stack_30m.tif here."
  value       = module.data.cog_bucket
}
output "db_endpoint" { value = module.data.db_endpoint }
output "db_master_secret_arn" { value = module.data.db_master_secret_arn }
output "database_url_secret_arn" { value = module.data.database_url_secret_arn }
output "jwt_secret_arn" { value = module.data.jwt_secret_arn }
output "coordinates_key_arn" { value = module.data.coordinates_key_arn }

output "ses_dkim_tokens" {
  description = "Create three CNAME records <token>._domainkey.<domain> -> <token>.dkim.amazonses.com."
  value       = module.app.ses_dkim_tokens
}

output "github_deploy_role_arn" {
  description = "Set as the AWS_ROLE_ARN variable of the GitHub repository."
  value       = module.github_deploy.role_arn
}

output "cluster_name" { value = module.app.cluster_name }
output "app_subnet_ids" { value = module.network.app_subnet_ids }
output "app_security_group_id" { value = module.network.app_security_group_id }
output "migrate_task_family" { value = module.app.migrate_task_family }
output "api_task_family" { value = module.app.api_task_family }
output "dashboard_task_family" { value = module.app.dashboard_task_family }
