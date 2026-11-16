output "alb_dns_name" { value = aws_lb.this.dns_name }
output "alb_zone_id" { value = aws_lb.this.zone_id }
output "api_repository_url" { value = aws_ecr_repository.api.repository_url }
output "dashboard_repository_url" { value = aws_ecr_repository.dashboard.repository_url }
output "cluster_name" { value = aws_ecs_cluster.this.name }
output "web_acl_arn" { value = aws_wafv2_web_acl.this.arn }
output "ses_dkim_tokens" { value = aws_sesv2_email_identity.domain.dkim_signing_attributes[0].tokens }
output "migrate_task_family" { value = aws_ecs_task_definition.migrate.family }
output "api_task_family" { value = aws_ecs_task_definition.api.family }
output "dashboard_task_family" { value = aws_ecs_task_definition.dashboard.family }
output "execution_role_arn" { value = aws_iam_role.execution.arn }
output "task_role_arns" {
  value = [
    aws_iam_role.api_task.arn,
    aws_iam_role.dashboard_task.arn,
    aws_iam_role.migrate_task.arn,
  ]
}
output "ecr_repository_arns" {
  value = [aws_ecr_repository.api.arn, aws_ecr_repository.dashboard.arn]
}
