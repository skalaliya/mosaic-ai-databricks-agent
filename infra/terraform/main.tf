# Azure landing zone for the agent: a Premium Databricks workspace with VNet
# injection and Private Link, a Key Vault for model keys, Azure OpenAI with a
# private endpoint, and an Entra ID group for agent users. Region pinned to
# Australia East for data residency.

terraform {
  required_version = ">= 1.6"
  required_providers {
    azurerm    = { source = "hashicorp/azurerm", version = "~> 4.0" }
    azuread    = { source = "hashicorp/azuread", version = "~> 3.0" }
    databricks = { source = "databricks/databricks", version = "~> 1.60" }
  }
}

provider "azurerm" {
  features {}
}

data "azurerm_client_config" "current" {}

locals {
  name = "harbourline-ai-${var.environment}"
  tags = { project = "mosaic-agent", environment = var.environment, data_classification = "confidential" }
}

resource "azurerm_resource_group" "this" {
  name     = "rg-${local.name}"
  location = var.location
  tags     = local.tags
}

# --- Networking -------------------------------------------------------------
resource "azurerm_virtual_network" "this" {
  name                = "vnet-${local.name}"
  address_space       = [var.vnet_cidr]
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  tags                = local.tags
}

resource "azurerm_subnet" "host" {
  name                 = "snet-dbx-host"
  resource_group_name  = azurerm_resource_group.this.name
  virtual_network_name = azurerm_virtual_network.this.name
  address_prefixes     = [cidrsubnet(var.vnet_cidr, 4, 0)]
  delegation {
    name = "databricks"
    service_delegation { name = "Microsoft.Databricks/workspaces" }
  }
}

resource "azurerm_subnet" "container" {
  name                 = "snet-dbx-container"
  resource_group_name  = azurerm_resource_group.this.name
  virtual_network_name = azurerm_virtual_network.this.name
  address_prefixes     = [cidrsubnet(var.vnet_cidr, 4, 1)]
  delegation {
    name = "databricks"
    service_delegation { name = "Microsoft.Databricks/workspaces" }
  }
}

resource "azurerm_subnet" "private_endpoints" {
  name                 = "snet-private-endpoints"
  resource_group_name  = azurerm_resource_group.this.name
  virtual_network_name = azurerm_virtual_network.this.name
  address_prefixes     = [cidrsubnet(var.vnet_cidr, 4, 2)]
}

resource "azurerm_network_security_group" "dbx" {
  name                = "nsg-${local.name}"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
}

resource "azurerm_subnet_network_security_group_association" "host" {
  subnet_id                 = azurerm_subnet.host.id
  network_security_group_id = azurerm_network_security_group.dbx.id
}

resource "azurerm_subnet_network_security_group_association" "container" {
  subnet_id                 = azurerm_subnet.container.id
  network_security_group_id = azurerm_network_security_group.dbx.id
}

# --- Databricks workspace (no public IP, front-end Private Link) -------------
resource "azurerm_databricks_workspace" "this" {
  name                                  = "dbw-${local.name}"
  location                              = azurerm_resource_group.this.location
  resource_group_name                   = azurerm_resource_group.this.name
  sku                                   = "premium"
  public_network_access_enabled         = var.public_network_access
  network_security_group_rules_required = "NoAzureDatabricksRules"
  custom_parameters {
    no_public_ip                                         = true
    virtual_network_id                                   = azurerm_virtual_network.this.id
    public_subnet_name                                   = azurerm_subnet.host.name
    private_subnet_name                                  = azurerm_subnet.container.name
    public_subnet_network_security_group_association_id  = azurerm_subnet_network_security_group_association.host.id
    private_subnet_network_security_group_association_id = azurerm_subnet_network_security_group_association.container.id
  }
  tags = local.tags
}

resource "azurerm_private_endpoint" "dbx_ui_api" {
  name                = "pe-${local.name}-ui-api"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  subnet_id           = azurerm_subnet.private_endpoints.id
  private_service_connection {
    name                           = "dbx-ui-api"
    private_connection_resource_id = azurerm_databricks_workspace.this.id
    subresource_names              = ["databricks_ui_api"]
    is_manual_connection           = false
  }
}

# --- Key Vault (backs the Databricks secret scope for model keys) -----------
resource "azurerm_key_vault" "this" {
  name                          = substr(replace("kv-${local.name}", "-", ""), 0, 24)
  location                      = azurerm_resource_group.this.location
  resource_group_name           = azurerm_resource_group.this.name
  tenant_id                     = data.azurerm_client_config.current.tenant_id
  sku_name                      = "standard"
  enable_rbac_authorization     = true
  purge_protection_enabled      = true
  public_network_access_enabled = false
  tags                          = local.tags
}

# --- Azure OpenAI with a private endpoint ----------------------------------
resource "azurerm_cognitive_account" "aoai" {
  name                          = "aoai-${local.name}"
  location                      = var.location
  resource_group_name           = azurerm_resource_group.this.name
  kind                          = "OpenAI"
  sku_name                      = "S0"
  custom_subdomain_name         = "aoai-${local.name}"
  public_network_access_enabled = false
  local_auth_enabled            = true # key stored in Key Vault; switch to Entra auth when the external-model connector supports it for your setup
  tags                          = local.tags
}

resource "azurerm_cognitive_deployment" "chat" {
  name                 = "gpt-4o"
  cognitive_account_id = azurerm_cognitive_account.aoai.id
  model {
    format  = "OpenAI"
    name    = "gpt-4o"
    version = var.aoai_model_version
  }
  sku {
    name     = "Standard"
    capacity = var.aoai_capacity_ktpm
  }
}

resource "azurerm_private_endpoint" "aoai" {
  name                = "pe-${local.name}-aoai"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  subnet_id           = azurerm_subnet.private_endpoints.id
  private_service_connection {
    name                           = "aoai"
    private_connection_resource_id = azurerm_cognitive_account.aoai.id
    subresource_names              = ["account"]
    is_manual_connection           = false
  }
}

resource "azurerm_key_vault_secret" "aoai_key" {
  name         = "azure-openai-key"
  value        = azurerm_cognitive_account.aoai.primary_access_key
  key_vault_id = azurerm_key_vault.this.id
}

# --- Entra ID group for agent users (SCIM-synced into Databricks) -----------
resource "azuread_group" "agent_users" {
  display_name     = "harbourline-agent-users-${var.environment}"
  security_enabled = true
}

# --- Workspace-level objects ------------------------------------------------
provider "databricks" {
  host = "https://${azurerm_databricks_workspace.this.workspace_url}"
}

resource "databricks_secret_scope" "kv" {
  name = "kv-harbourline-ai"
  keyvault_metadata {
    resource_id = azurerm_key_vault.this.id
    dns_name    = azurerm_key_vault.this.vault_uri
  }
}
