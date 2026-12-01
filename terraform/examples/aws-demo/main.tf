# Example: Deploying an application + companion Software Factory Agent on AWS
module "orders_api_agent" {
  source = "../../modules/aws-factory-agent"

  project_id            = "orders-api"
  environment           = "production"
  target_log_group_name = "/aws/ecs/orders-api-production"
  lambda_package_path   = "${path.module}/dist/monitor_agent.zip"
  llm_provider          = "bedrock" # claude | codex | foundry | bedrock | local
  scm_platform          = "gitlab"  # ado | gitlab
  autonomy_level        = "L2_PR_GATED"
  dashboard_api_url     = "https://mission-control.internal.example.com"
}
