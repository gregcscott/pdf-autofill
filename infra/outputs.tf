output "url" {
  value = (startswith(local.endpoint, "https://") ? local.endpoint : "https://${local.endpoint}")
}

locals {
  endpoint = aws_ecs_express_gateway_service.api.ingress_paths[0].endpoint
}

output "region" {
  value = var.region
}

output "ecr_repository_url" {
  value = aws_ecr_repository.api.repository_url
}

output "cluster" {
  value = aws_ecs_cluster.main.name
}

output "service" {
  value = aws_ecs_express_gateway_service.api.service_name
}

output "service_arn" {
  value = aws_ecs_express_gateway_service.api.service_arn
}

output "alb_idle_timeout" {
  value = var.alb_idle_timeout
}

output "log_group" {
  value = aws_cloudwatch_log_group.api.name
}

output "anthropic_secret_id" {
  value = aws_secretsmanager_secret.anthropic_api_key.id
}

output "app_password" {
  value     = random_password.app.result
  sensitive = true
}

output "templates_bucket" {
  value = aws_s3_bucket.templates.bucket
}
