output "monitor_lambda_arn" {
  value = aws_lambda_function.monitor_agent.arn
}

output "state_table_name" {
  value = aws_dynamodb_table.state.name
}
