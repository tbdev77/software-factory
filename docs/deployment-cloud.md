# Cloud Deployment Guide (AWS & Azure via Terraform)

> **Note:** Local testing requires zero cloud accounts. Follow this guide when you are ready to promote Software Factory into staging or production on **AWS** or **Microsoft Azure**.

---

## 1. Deploying on AWS (Lambda + CloudWatch + DynamoDB)

### What Terraform Provisions (`terraform/modules/aws-factory-agent`)
- `aws_lambda_function.monitor_agent` (Python 3.12 runtime running `runtimes/aws-lambda/handler.py`)
- `aws_cloudwatch_log_subscription_filter.error_stream` filtering `?ERROR ?CRITICAL ?Traceback ?Exception` from your target app's Log Group
- `aws_dynamodb_table.state` (PAY_PER_REQUEST with TTL and point-in-time recovery)
- `aws_iam_role` with least-privilege permissions (CloudWatch Logs write, scoped DynamoDB table, Bedrock `Converse`, optional Secrets Manager ARN)

### Usage in Your Application's Terraform Stack
```hcl
module "orders_api_agent" {
  source = "git::https://github.com/<your-org>/software-factory.git//terraform/modules/aws-factory-agent?ref=v0.1.0"

  project_id            = "orders-api"
  environment           = "production"
  target_log_group_name = aws_cloudwatch_log_group.orders_api.name
  lambda_package_path   = "${path.module}/dist/monitor_agent.zip"
  llm_provider          = "bedrock"     # claude | codex | foundry | bedrock | local
  scm_platform          = "gitlab"      # ado | gitlab
  autonomy_level        = "L2_PR_GATED"
  secrets_arn           = aws_secretsmanager_secret.factory_creds.arn
}
```

---

## 2. Deploying on Microsoft Azure (Function App + Log Analytics + Table Storage)

### What Terraform Provisions (`terraform/modules/azure-factory-agent`)
- `azurerm_linux_function_app.monitor_agent` (Python 3.12 with System-Assigned Managed Identity and HTTPS-only)
- `azurerm_storage_account` + `azurerm_storage_table.state` (`factorystate`)
- `azurerm_monitor_scheduled_query_rules_alert_v2` running KQL `AppExceptions` sweeps every 5 minutes
- `azurerm_monitor_action_group` routing Common Alert Schema webhooks to `/api/monitor-alert`

### Usage in Your Application's Terraform Stack
```hcl
module "payments_gateway_agent" {
  source = "git::https://github.com/<your-org>/software-factory.git//terraform/modules/azure-factory-agent?ref=v0.1.0"

  project_id                 = "payments-gateway"
  environment                = "production"
  resource_group_name        = azurerm_resource_group.app.name
  location                   = azurerm_resource_group.app.location
  log_analytics_workspace_id = azurerm_log_analytics_workspace.app.id
  llm_provider               = "foundry"
  scm_platform               = "ado"
  autonomy_level             = "L2_PR_GATED"
}
```

---

## 3. Wiring CI/CD Webhooks to the Ephemeral Engineer Runner

### Azure DevOps (`pipelines/azure-devops/engineer-remediate.yml`)
1. Import `pipelines/azure-devops/engineer-remediate.yml` into Azure Pipelines.
2. Add an **ADO Service Hook** (`Project Settings → Service hooks → Web Hooks / Azure Pipelines`) filtered to:
   - Event: `Work item created`
   - Tag contains: `agent:ready`
3. Enforce Branch Policies on `main` requiring build validation + minimum 1 human reviewer.

### GitLab (`pipelines/gitlab/.gitlab-ci.yml`)
1. Include `pipelines/gitlab/.gitlab-ci.yml` in your project repository.
2. Configure a **GitLab Webhook / Pipeline Trigger** on Issue creation with label `agent:ready`, passing `FACTORY_TRIGGER=issue_remediate`, `FACTORY_WORK_ITEM_ID`, and `FACTORY_WORK_ITEM_TITLE`.
3. Protect `main` so only maintainers can merge approved MRs.
