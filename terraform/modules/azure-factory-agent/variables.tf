variable "project_id" {
  type        = string
  description = "Unique identifier of the target application monitored by this Azure Function Agent."
}

variable "environment" {
  type    = string
  default = "production"
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type    = string
  default = "eastus2"
}

variable "log_analytics_workspace_id" {
  type        = string
  description = "Target application Log Analytics Workspace ID."
}

variable "llm_provider" {
  type    = string
  default = "foundry"
}

variable "scm_platform" {
  type    = string
  default = "ado"
}

variable "autonomy_level" {
  type    = string
  default = "L2_PR_GATED"
}

variable "dashboard_api_url" {
  type    = string
  default = ""
}
