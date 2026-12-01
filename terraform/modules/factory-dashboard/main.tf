# Cloud-agnostic Mission Control Dashboard deployment descriptor.
# Produces standardized runtime config consumed by AWS ECS/App Runner or Azure Container Apps.
locals {
  service_name = "sf-mission-control-${var.environment}"
  container_env = {
    FACTORY_ENVIRONMENT = var.environment
    FACTORY_CLOUD       = var.cloud_provider
    PORT                = tostring(var.port)
  }
}

resource "terraform_data" "dashboard_spec" {
  input = {
    service_name        = local.service_name
    cloud_provider      = var.cloud_provider
    container_image     = var.container_image
    port                = var.port
    allowed_cidr_blocks = var.allowed_cidr_blocks
    environment         = local.container_env
  }
}
