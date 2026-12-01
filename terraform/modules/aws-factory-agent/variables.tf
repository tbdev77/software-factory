variable "project_id" {
  type        = string
  description = "Unique identifier of the target application monitored by this agent."
}

variable "environment" {
  type        = string
  default     = "production"
  description = "Deployment environment (local, staging, production)."
}

variable "target_log_group_name" {
  type        = string
  description = "CloudWatch Log Group name of the deployed application to monitor."
}

variable "lambda_package_path" {
  type        = string
  description = "Path to the zipped AWS Lambda deployment package containing factory-core + handler.py."
}

variable "llm_provider" {
  type        = string
  default     = "bedrock"
  description = "LLM backend for triage: claude | codex | foundry | bedrock | local"
}

variable "scm_platform" {
  type        = string
  default     = "gitlab"
  description = "Work tracking & SCM platform: ado | gitlab"
}

variable "autonomy_level" {
  type        = string
  default     = "L2_PR_GATED"
  description = "Governance policy: L1_ADVISORY | L2_PR_GATED | L3_AUTONOMOUS_CANARY"
}

variable "dashboard_api_url" {
  type        = string
  default     = ""
  description = "Optional Mission Control Control-Plane API URL for live lifecycle streaming."
}

variable "secrets_arn" {
  type        = string
  default     = ""
  description = "Secrets Manager ARN storing LLM & SCM credentials."
}
