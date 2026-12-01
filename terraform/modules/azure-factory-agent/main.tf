locals {
  name_prefix = "sf-${var.project_id}-${var.environment}"
  clean_sa    = substr(replace("sf${var.project_id}${var.environment}", "/[^a-z0-9]/", ""), 0, 22)
}

resource "azurerm_storage_account" "agent" {
  name                     = local.clean_sa
  resource_group_name      = var.resource_group_name
  location                 = var.location
  account_tier             = "Standard"
  account_replication_type = "LRS"
  min_tls_version          = "TLS1_2"
}

resource "azurerm_storage_table" "state" {
  name                 = "factorystate"
  storage_account_name = azurerm_storage_account.agent.name
}

resource "azurerm_service_plan" "agent" {
  name                = "${local.name_prefix}-plan"
  resource_group_name = var.resource_group_name
  location            = var.location
  os_type             = "Linux"
  sku_name            = "Y1"
}

resource "azurerm_linux_function_app" "monitor_agent" {
  name                       = "${local.name_prefix}-monitor"
  resource_group_name        = var.resource_group_name
  location                   = var.location
  storage_account_name       = azurerm_storage_account.agent.name
  storage_account_access_key = azurerm_storage_account.agent.primary_access_key
  service_plan_id            = azurerm_service_plan.agent.id
  https_only                 = true

  identity {
    type = "SystemAssigned"
  }

  site_config {
    application_stack {
      python_version = "3.12"
    }
  }

  app_settings = {
    FUNCTIONS_WORKER_RUNTIME     = "python"
    FACTORY_PROJECT_ID           = var.project_id
    FACTORY_SERVICE_NAME         = var.project_id
    FACTORY_ENVIRONMENT          = var.environment
    FACTORY_CLOUD_PROVIDER       = "azure"
    FACTORY_AUTONOMY_LEVEL       = var.autonomy_level
    FACTORY_LLM__TRIAGE_PROVIDER = var.llm_provider
    FACTORY_PLATFORM__PLATFORM   = var.scm_platform
    FACTORY_DASHBOARD_API_URL    = var.dashboard_api_url
  }
}

resource "azurerm_monitor_action_group" "agent_webhook" {
  name                = "${local.name_prefix}-ag"
  resource_group_name = var.resource_group_name
  short_name          = "sfagent"

  azure_function_receiver {
    name                     = "monitor-alert"
    function_app_resource_id = azurerm_linux_function_app.monitor_agent.id
    function_name            = "monitor_alert"
    http_trigger_url         = "https://${azurerm_linux_function_app.monitor_agent.default_hostname}/api/monitor-alert"
    use_common_alert_schema  = true
  }
}

resource "azurerm_monitor_scheduled_query_rules_alert_v2" "app_errors" {
  name                = "${local.name_prefix}-errors"
  resource_group_name = var.resource_group_name
  location            = var.location
  evaluation_frequency = "PT5M"
  window_duration      = "PT5M"
  scopes               = [var.log_analytics_workspace_id]
  severity             = 2

  criteria {
    query                   = "AppExceptions | where TimeGenerated > ago(5m) | summarize ErrorCount = count() by ProblemId, OuterMessage"
    time_aggregation_method = "Count"
    operator                = "GreaterThan"
    threshold               = 0
  }

  action {
    action_groups = [azurerm_monitor_action_group.agent_webhook.id]
  }
}
