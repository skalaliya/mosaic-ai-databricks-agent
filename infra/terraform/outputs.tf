output "workspace_url" {
  value = azurerm_databricks_workspace.this.workspace_url
}

output "agent_users_group" {
  value = azuread_group.agent_users.display_name
}

output "key_vault_uri" {
  value = azurerm_key_vault.this.vault_uri
}
