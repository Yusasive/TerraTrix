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
