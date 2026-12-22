resource "aws_ecr_repository" "api" {
  name = var.name
  # `make aws-deploy` pushes :latest (and the git commit) and redeploys, so the service config never changes.
  image_tag_mutability = "MUTABLE"
  force_delete         = true
  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "api" {
  repository = aws_ecr_repository.api.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the last 10 images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 10 }
      action       = { type = "expire" }
    }]
  })
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/ecs/${var.name}"
  retention_in_days = 30
}

resource "aws_ecs_cluster" "main" {
  name = var.name
  setting {
    name  = "containerInsights"
    value = "disabled"
  }
}

# --------------------------------------------------------------------------- IAM

data "aws_iam_policy_document" "ecs_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

# Used by ECS to pull the image, write logs and read the secrets into the container's environment.
resource "aws_iam_role" "execution" {
  name               = "${var.name}-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "execution_secrets" {
  name = "read-secrets"
  role = aws_iam_role.execution.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = "secretsmanager:GetSecretValue"
      Resource = [
        aws_secretsmanager_secret.db_password.arn,
        aws_secretsmanager_secret.app_password.arn,
        aws_secretsmanager_secret.anthropic_api_key.arn,
      ]
    }]
  })
}

# Used by the app itself: the template bucket only.
resource "aws_iam_role" "task" {
  name               = "${var.name}-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

resource "aws_iam_role_policy" "task_s3" {
  name = "templates-bucket"
  role = aws_iam_role.task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "s3:ListBucket", Resource = aws_s3_bucket.templates.arn },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
        Resource = "${aws_s3_bucket.templates.arn}/*"
      },
    ]
  })
}

# --------------------------------------------------------------------------- Service (ECS Express Mode)

# Lets ECS create and manage the load balancer, HTTPS certificate, target group, security groups and scaling for
# the Express Mode service.
resource "aws_iam_role" "infrastructure" {
  name = "${var.name}-infrastructure"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "infrastructure" {
  role       = aws_iam_role.infrastructure.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSInfrastructureRoleforExpressGatewayServices"
}

# Express Mode gives the service an HTTPS URL on an AWS-provided domain, so no domain or certificate of our own
# is needed. The image must already be in ECR when this is created (`make aws-bootstrap`).
resource "aws_ecs_express_gateway_service" "api" {
  service_name            = var.name
  cluster                 = aws_ecs_cluster.main.name
  execution_role_arn      = aws_iam_role.execution.arn
  infrastructure_role_arn = aws_iam_role.infrastructure.arn
  task_role_arn           = aws_iam_role.task.arn
  cpu                     = tostring(var.task_cpu)
  memory                  = tostring(var.task_memory)
  cpu_architecture        = "ARM64"
  health_check_path       = "/api/health"
  wait_for_steady_state   = true

  network_configuration {
    subnets         = aws_subnet.public[*].id
    security_groups = [aws_security_group.task.id]
  }

  # One task: migrations run at container start, and page caches are per process. Expected load is small.
  scaling_target {
    min_task_count            = 1
    max_task_count            = 1
    auto_scaling_metric       = "AVERAGE_CPU"
    auto_scaling_target_value = 60
  }

  primary_container {
    # `make aws-deploy` pushes :latest and forces a new deployment; ECS resolves the tag to a digest each time.
    image          = "${aws_ecr_repository.api.repository_url}:latest"
    container_port = 8000

    aws_logs_configuration {
      log_group         = aws_cloudwatch_log_group.api.name
      log_stream_prefix = "api"
    }

    environment {
      name  = "DB_HOST"
      value = aws_db_instance.main.address
    }
    environment {
      name  = "DB_PORT"
      value = tostring(aws_db_instance.main.port)
    }
    environment {
      name  = "DB_NAME"
      value = aws_db_instance.main.db_name
    }
    environment {
      name  = "DB_USER"
      value = aws_db_instance.main.username
    }
    environment {
      name  = "S3_BUCKET"
      value = aws_s3_bucket.templates.bucket
    }
    environment {
      name  = "AWS_REGION"
      value = var.region
    }
    environment {
      name  = "AWS_DEFAULT_REGION"
      value = var.region
    }
    environment {
      name  = "LLM_MODE"
      value = var.llm_mode
    }

    secret {
      name       = "DB_PASSWORD"
      value_from = aws_secretsmanager_secret.db_password.arn
    }
    secret {
      name       = "APP_PASSWORD"
      value_from = aws_secretsmanager_secret.app_password.arn
    }
    secret {
      name       = "ANTHROPIC_API_KEY"
      value_from = aws_secretsmanager_secret.anthropic_api_key.arn
    }
  }

  # Keep the roles' policies until the service has drained on destroy.
  depends_on = [
    aws_iam_role_policy_attachment.infrastructure,
    aws_iam_role_policy_attachment.execution,
    aws_iam_role_policy.execution_secrets,
    aws_iam_role_policy.task_s3,
    aws_secretsmanager_secret_version.db_password,
    aws_secretsmanager_secret_version.app_password,
    aws_secretsmanager_secret_version.anthropic_api_key,
  ]
}

# --------------------------------------------------------------------------- Budget

resource "aws_budgets_budget" "monthly" {
  count        = var.budget_email != "" ? 1 : 0
  name         = "${var.name}-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.budget_monthly_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.budget_email]
  }
}
