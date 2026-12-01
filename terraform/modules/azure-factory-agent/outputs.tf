output "function_app_id" {
  value = azurerm_linux_function_app.monitor_agent.id
}

output "function_app_hostname" {
  value = azurerm_linux_function_app.monitor_agent.default_hostname
}

output "managed_identity_principal_id" {
  value = azurerm_linux_function_app.monitor_agent.identity[0].principal_id
}
