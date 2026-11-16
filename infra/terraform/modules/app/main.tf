# Container registry, ECS on Fargate, load balancer and WAF (ARCHITECTURE sections 9, 19).

locals {
  api_container_port       = 8000
  dashboard_container_port = 3000
}

# --- Images ----------------------------------------------------------------------------------

resource "aws_ecr_repository" "api" {
  name                 = "${var.name}/risk-api"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration {
    scan_on_push = true
  }
  encryption_configuration {
    encryption_type = "KMS"
    kms_key         = var.storage_key_arn
  }
}

resource "aws_ecr_repository" "dashboard" {
  name                 = "${var.name}/dashboard"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration {
    scan_on_push = true
  }
  encryption_configuration {
    encryption_type = "KMS"
    kms_key         = var.storage_key_arn
  }
}

resource "aws_ecr_lifecycle_policy" "keep_recent" {
  for_each   = { api = aws_ecr_repository.api.name, dashboard = aws_ecr_repository.dashboard.name }
  repository = each.value
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the last 30 images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 30 }
      action       = { type = "expire" }
    }]
  })
}

# --- Logs and cluster -------------------------------------------------------------------------

resource "aws_cloudwatch_log_group" "api" {
  name              = "/${var.name}/risk-api"
  retention_in_days = var.log_retention_days
  kms_key_id        = null
}

resource "aws_cloudwatch_log_group" "migrate" {
  name              = "/${var.name}/migrate"
  retention_in_days = var.log_retention_days
}

resource "aws_cloudwatch_log_group" "dashboard" {
  name              = "/${var.name}/dashboard"
  retention_in_days = var.log_retention_days
}

resource "aws_ecs_cluster" "this" {
  name = var.name
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

# --- IAM ---------------------------------------------------------------------------------------

data "aws_iam_policy_document" "ecs_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

# Used by ECS itself: pull images, write logs, read the secrets injected into containers.
resource "aws_iam_role" "execution" {
  name               = "${var.name}-ecs-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

resource "aws_iam_role_policy_attachment" "execution_managed" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

data "aws_iam_policy_document" "execution_secrets" {
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [var.database_url_secret_arn, var.jwt_secret_arn, var.migrator_database_url_secret_arn]
  }
  statement {
    actions   = ["kms:Decrypt"]
    resources = [var.storage_key_arn]
  }
}

resource "aws_iam_role_policy" "execution_secrets" {
  name   = "read-injected-secrets"
  role   = aws_iam_role.execution.id
  policy = data.aws_iam_policy_document.execution_secrets.json
}

# Used by the application code. Least privilege: read the flood stack, wrap and unwrap
# coordinate keys, use its own queues. No access to other S3 data, no IAM, no RDS admin.
resource "aws_iam_role" "api_task" {
  name               = "${var.name}-risk-api-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

data "aws_iam_policy_document" "api_task" {
  statement {
    sid       = "ReadFloodStack"
    actions   = ["s3:GetObject"]
    resources = ["${var.cog_bucket_arn}/*"]
  }
  statement {
    sid       = "ListFloodStackBucket"
    actions   = ["s3:ListBucket"]
    resources = [var.cog_bucket_arn]
  }
  statement {
    sid       = "CoordinateKeys"
    actions   = ["kms:Encrypt", "kms:Decrypt"]
    resources = [var.coordinates_key_arn]
  }
  statement {
    sid       = "StorageKey"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey"]
    resources = [var.storage_key_arn]
  }
  statement {
    sid       = "Queues"
    actions   = ["sqs:SendMessage", "sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"]
    resources = var.queue_arns
  }
}

resource "aws_iam_role_policy" "api_task" {
  name   = "risk-api"
  role   = aws_iam_role.api_task.id
  policy = data.aws_iam_policy_document.api_task.json
}

resource "aws_iam_role" "dashboard_task" {
  name               = "${var.name}-dashboard-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

# --- Outgoing email (SES) ----------------------------------------------------------------------
# The domain still has to be verified in DNS (the DKIM records in the outputs), and a new SES
# account starts in the sandbox: request production access before sending to real users.

resource "aws_sesv2_email_identity" "domain" {
  email_identity = var.email_domain
}

data "aws_iam_policy_document" "api_mail" {
  statement {
    sid       = "SendFromTheVerifiedDomain"
    actions   = ["ses:SendEmail"]
    resources = [aws_sesv2_email_identity.domain.arn]
  }
}

resource "aws_iam_role_policy" "api_mail" {
  name   = "send-mail"
  role   = aws_iam_role.api_task.id
  policy = data.aws_iam_policy_document.api_mail.json
}

# --- Load balancer and WAF -----------------------------------------------------------------------

resource "aws_lb" "this" {
  name                       = var.name
  load_balancer_type         = "application"
  subnets                    = var.public_subnet_ids
  security_groups            = [var.alb_security_group_id]
  drop_invalid_header_fields = true
  enable_deletion_protection = var.deletion_protection
  idle_timeout               = 60
}

resource "aws_lb_target_group" "api" {
  name        = "${var.name}-api"
  port        = local.api_container_port
  protocol    = "HTTP"
  target_type = "ip"
  vpc_id      = var.vpc_id

  health_check {
    path                = "/api/v1/health"
    matcher             = "200"
    interval            = 15
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
  deregistration_delay = 30
}

resource "aws_lb_target_group" "dashboard" {
  name        = "${var.name}-dashboard"
  port        = local.dashboard_container_port
  protocol    = "HTTP"
  target_type = "ip"
  vpc_id      = var.vpc_id

  health_check {
    path    = "/"
    matcher = "200-399"
  }
  deregistration_delay = 30
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.this.arn
  port              = 80
  protocol          = "HTTP"
  default_action {
    type = "redirect"
    redirect {
      port        = "443"
      protocol    = "HTTPS"
      status_code = "HTTP_301"
    }
  }
}

resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.this.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = var.certificate_arn

  # Anything not matched below is refused rather than sent to a default backend.
  default_action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      message_body = "Not found"
      status_code  = "404"
    }
  }
}

resource "aws_lb_listener_rule" "api" {
  listener_arn = aws_lb_listener.https.arn
  priority     = 10
  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.api.arn
  }
  condition {
    host_header {
      values = var.api_hostnames
    }
  }
}

resource "aws_lb_listener_rule" "dashboard" {
  listener_arn = aws_lb_listener.https.arn
  priority     = 20
  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.dashboard.arn
  }
  condition {
    host_header {
      values = var.dashboard_hostnames
    }
  }
}

resource "aws_wafv2_web_acl" "this" {
  name  = var.name
  scope = "REGIONAL"

  default_action {
    allow {}
  }

  rule {
    name     = "aws-common"
    priority = 10
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesCommonRuleSet"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${var.name}-aws-common"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "aws-known-bad-inputs"
    priority = 20
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesKnownBadInputsRuleSet"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${var.name}-known-bad-inputs"
      sampled_requests_enabled   = true
    }
  }

  # A coarse per-IP ceiling above the API's own per-key rate limits.
  rule {
    name     = "per-ip-rate"
    priority = 30
    action {
      block {}
    }
    statement {
      rate_based_statement {
        limit              = 2000
        aggregate_key_type = "IP"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${var.name}-per-ip-rate"
      sampled_requests_enabled   = true
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = var.name
    sampled_requests_enabled   = true
  }
}

resource "aws_wafv2_web_acl_association" "this" {
  resource_arn = aws_lb.this.arn
  web_acl_arn  = aws_wafv2_web_acl.this.arn
}

# --- risk-api ------------------------------------------------------------------------------------

resource "aws_ecs_task_definition" "api" {
  family                   = "${var.name}-risk-api"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = var.api_cpu
  memory                   = var.api_memory
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.api_task.arn

  runtime_platform {
    cpu_architecture        = "ARM64"
    operating_system_family = "LINUX"
  }

  container_definitions = jsonencode([{
    name         = "risk-api"
    image        = "${aws_ecr_repository.api.repository_url}:${var.api_image_tag}"
    essential    = true
    portMappings = [{ containerPort = local.api_container_port, protocol = "tcp" }]
    environment = [
      { name = "TT_ENV", value = var.environment },
      { name = "TT_SERVICE_NAME", value = "risk-api" },
      { name = "TT_APP_BASE_URL", value = var.app_base_url },
      { name = "TT_COORDS_KMS_KEY_ID", value = var.coordinates_key_arn },
      { name = "TT_EMAIL_FROM", value = "no-reply@${var.email_domain}" },
      { name = "TT_REDIS_URL", value = "rediss://${var.redis_endpoint}:6379/0" },
      { name = "TT_LIVE_API_HOSTS", value = jsonencode(var.live_api_hosts) },
      { name = "TT_SANDBOX_API_HOSTS", value = jsonencode(var.sandbox_api_hosts) },
      { name = "TT_FLOOD_STACK_PATH", value = "/vsis3/${var.cog_bucket}/flood_stack_30m.tif" },
      # boto3 reads AWS_DEFAULT_REGION, GDAL's /vsis3/ reads AWS_REGION.
      { name = "AWS_DEFAULT_REGION", value = var.region },
      { name = "AWS_REGION", value = var.region },
      # GDAL reads the flood stack from S3 with the task role's credentials. Without these it
      # lists the bucket on open and probes every extension, which costs requests and latency.
      { name = "GDAL_DISABLE_READDIR_ON_OPEN", value = "EMPTY_DIR" },
      { name = "CPL_VSIL_CURL_ALLOWED_EXTENSIONS", value = ".tif" },
      { name = "VSI_CACHE", value = "TRUE" },
      { name = "VSI_CACHE_SIZE", value = "67108864" },
    ]
    secrets = [
      { name = "TT_DATABASE_URL", valueFrom = var.database_url_secret_arn },
      { name = "TT_JWT_PRIVATE_KEY", valueFrom = var.jwt_secret_arn },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.api.name
        awslogs-region        = var.region
        awslogs-stream-prefix = "api"
      }
    }
    healthCheck = {
      command     = ["CMD-SHELL", "python -c \"import urllib.request as u; u.urlopen('http://localhost:8000/api/v1/health')\""]
      interval    = 15
      timeout     = 5
      retries     = 3
      startPeriod = 30
    }
  }])
}

resource "aws_ecs_service" "api" {
  name            = "risk-api"
  cluster         = aws_ecs_cluster.this.id
  task_definition = aws_ecs_task_definition.api.arn
  desired_count   = var.api_desired_count
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = var.app_subnet_ids
    security_groups  = [var.app_security_group_id]
    assign_public_ip = false
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.api.arn
    container_name   = "risk-api"
    container_port   = local.api_container_port
  }
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200
  health_check_grace_period_seconds  = 60

  lifecycle {
    ignore_changes = [desired_count] # autoscaling and CI deploys own the count
  }
  depends_on = [aws_lb_listener_rule.api]
}

# --- dashboard -----------------------------------------------------------------------------------

resource "aws_ecs_task_definition" "dashboard" {
  family                   = "${var.name}-dashboard"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.dashboard_task.arn

  runtime_platform {
    cpu_architecture        = "ARM64"
    operating_system_family = "LINUX"
  }

  container_definitions = jsonencode([{
    name         = "dashboard"
    image        = "${aws_ecr_repository.dashboard.repository_url}:${var.dashboard_image_tag}"
    essential    = true
    portMappings = [{ containerPort = local.dashboard_container_port, protocol = "tcp" }]
    environment = [
      { name = "NODE_ENV", value = "production" },
      { name = "TT_API_URL", value = "https://${var.api_hostnames[0]}" },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.dashboard.name
        awslogs-region        = var.region
        awslogs-stream-prefix = "dashboard"
      }
    }
  }])
}

resource "aws_ecs_service" "dashboard" {
  name            = "dashboard"
  cluster         = aws_ecs_cluster.this.id
  task_definition = aws_ecs_task_definition.dashboard.arn
  desired_count   = var.dashboard_desired_count
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = var.app_subnet_ids
    security_groups  = [var.app_security_group_id]
    assign_public_ip = false
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.dashboard.arn
    container_name   = "dashboard"
    container_port   = local.dashboard_container_port
  }
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  lifecycle {
    ignore_changes = [desired_count]
  }
  depends_on = [aws_lb_listener_rule.dashboard]
}

# --- migrations ------------------------------------------------------------------------------------
# A one-off task, run by the deploy before the services are updated:
#   aws ecs run-task --task-definition <family> ... (see .github/workflows/deploy-staging.yml)
# It uses the schema-owner URL, which no service ever sees.

resource "aws_ecs_task_definition" "migrate" {
  family                   = "${var.name}-migrate"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.migrate_task.arn

  runtime_platform {
    cpu_architecture        = "ARM64"
    operating_system_family = "LINUX"
  }

  container_definitions = jsonencode([{
    name      = "migrate"
    image     = "${aws_ecr_repository.api.repository_url}:${var.api_image_tag}"
    essential = true
    command   = ["alembic", "upgrade", "head"]
    secrets = [
      { name = "TT_MIGRATOR_DATABASE_URL", valueFrom = var.migrator_database_url_secret_arn },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.migrate.name
        awslogs-region        = var.region
        awslogs-stream-prefix = "migrate"
      }
    }
  }])
}

# No permissions of its own: it talks to the database with the URL it is given.
resource "aws_iam_role" "migrate_task" {
  name               = "${var.name}-migrate-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}
