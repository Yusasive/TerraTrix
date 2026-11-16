output "alb_dns_name" { value = aws_lb.this.dns_name }
output "alb_zone_id" { value = aws_lb.this.zone_id }
output "api_repository_url" { value = aws_ecr_repository.api.repository_url }
output "dashboard_repository_url" { value = aws_ecr_repository.dashboard.repository_url }
output "cluster_name" { value = aws_ecs_cluster.this.name }
output "web_acl_arn" { value = aws_wafv2_web_acl.this.arn }
