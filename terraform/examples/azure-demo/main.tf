# Example: Deploying an application + companion Software Factory Agent on Azure
module "payments_gateway_agent" {
  source = "../../modules/azure-factory-agent"

  project_id                 = "payments-gateway"
  environment                = "production"
  resource_group_name        = "rg-software-factory-prod"
  location                   = "eastus2"
  log_analytics_workspace_id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-software-factory-prod/providers/Microsoft.OperationalInsights/workspaces/law-payments"
  llm_provider               = "foundry" # claude | codex | foundry | bedrock | local
  scm_platform               = "ado"     # ado | gitlab
  autonomy_level             = "L2_PR_GATED"
  dashboard_api_url          = "https://mission-control.internal.example.com"
}
