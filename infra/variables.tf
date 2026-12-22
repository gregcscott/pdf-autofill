variable "region" {
  description = "AWS region."
  type        = string
  default     = "us-east-2"
}

variable "name" {
  description = "Prefix for every resource name."
  type        = string
  default     = "pa-autofill"
}

variable "llm_mode" {
  description = "anthropic: uploads are labeled by Claude (paid). fake: labels come from tooltips, no API calls."
  type        = string
  default     = "anthropic"

  validation {
    condition     = contains(["anthropic", "fake"], var.llm_mode)
    error_message = "llm_mode must be anthropic or fake."
  }
}

variable "task_cpu" {
  description = "Fargate task CPU units."
  type        = number
  default     = 1024
}

variable "task_memory" {
  description = "Fargate task memory (MiB)."
  type        = number
  default     = 2048
}

variable "alb_idle_timeout" {
  description = "Seconds the load balancer waits on a silent request. Ingestion is synchronous until M6 and can take many minutes on a long form. ECS Express Mode creates the load balancer with the 60 s default; scripts/set-idle-timeout.sh raises it."
  type        = number
  default     = 1200
}

variable "db_instance_class" {
  description = "RDS instance class."
  type        = string
  default     = "db.t4g.micro"
}

variable "db_skip_final_snapshot" {
  description = "Skip the final RDS snapshot on destroy. Data is synthetic, but reviewed templates take work to redo."
  type        = bool
  default     = false
}

variable "budget_email" {
  description = "Email that gets AWS monthly budget alerts. Empty: no budget."
  type        = string
  default     = ""
}

variable "budget_monthly_usd" {
  description = "Monthly AWS budget in USD. Alerts at 80% actual and 100% forecast."
  type        = number
  default     = 150
}
