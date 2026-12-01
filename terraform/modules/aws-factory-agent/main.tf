locals {
  name_prefix = "sf-agent-${var.project_id}-${var.environment}"
}

resource "aws_dynamodb_table" "state" {
  name         = "${local.name_prefix}-state"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = true
  }

  tags = {
    ManagedBy   = "software-factory"
    Project     = var.project_id
    Environment = var.environment
  }
}

resource "aws_iam_role" "monitor_lambda" {
  name = "${local.name_prefix}-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "monitor_least_privilege" {
  name = "${local.name_prefix}-policy"
  role = aws_iam_role.monitor_lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [
        {
          Sid      = "CloudWatchLogsWrite"
          Effect   = "Allow"
          Action   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
          Resource = "arn:aws:logs:*:*:*"
        },
        {
          Sid    = "IncidentStateStore"
          Effect = "Allow"
          Action = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Query", "dynamodb:Scan"]
          Resource = [
            aws_dynamodb_table.state.arn,
            "${aws_dynamodb_table.state.arn}/index/*"
          ]
        },
        {
          Sid      = "BedrockInvoke"
          Effect   = "Allow"
          Action   = ["bedrock:InvokeModel", "bedrock:Converse"]
          Resource = "*"
        }
      ],
      var.secrets_arn != "" ? [{
        Sid      = "ReadAgentSecrets"
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = var.secrets_arn
      }] : []
    )
  })
}

resource "aws_lambda_function" "monitor_agent" {
  function_name    = "${local.name_prefix}-monitor"
  role             = aws_iam_role.monitor_lambda.arn
  handler          = "handler.lambda_handler"
  runtime          = "python3.12"
  filename         = var.lambda_package_path
  source_code_hash = filebase64sha256(var.lambda_package_path)
  timeout          = 60
  memory_size      = 512

  environment {
    variables = {
      FACTORY_PROJECT_ID           = var.project_id
      FACTORY_SERVICE_NAME         = var.project_id
      FACTORY_ENVIRONMENT          = var.environment
      FACTORY_CLOUD_PROVIDER       = "aws"
      FACTORY_AUTONOMY_LEVEL       = var.autonomy_level
      FACTORY_DYNAMODB_TABLE       = aws_dynamodb_table.state.name
      FACTORY_LLM__TRIAGE_PROVIDER = var.llm_provider
      FACTORY_PLATFORM__PLATFORM   = var.scm_platform
      FACTORY_DASHBOARD_API_URL    = var.dashboard_api_url
    }
  }
}

resource "aws_lambda_permission" "allow_cloudwatch" {
  statement_id  = "AllowExecutionFromCloudWatchLogs"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.monitor_agent.function_name
  principal     = "logs.amazonaws.com"
}

resource "aws_cloudwatch_log_subscription_filter" "error_stream" {
  name            = "${local.name_prefix}-errors"
  log_group_name  = var.target_log_group_name
  filter_pattern  = "?ERROR ?CRITICAL ?Traceback ?Exception"
  destination_arn = aws_lambda_function.monitor_agent.arn
  depends_on      = [aws_lambda_permission.allow_cloudwatch]
}
