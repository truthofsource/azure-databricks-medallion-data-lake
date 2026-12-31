variable "subscription_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$", var.subscription_id))
    error_message = "Supply the dedicated sandbox subscription ID."
  }
}
variable "prefix" {
  type = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9]{6,12}$", var.prefix))
    error_message = "Choose 7 to 13 lowercase alphanumerics starting with a letter."
  }
}
variable "location" {
  type    = string
  default = "southcentralus"
}
variable "sql_admin" {
  type        = object({ name = string, object_id = string })
  description = "Existing Entra administrator group. Do not use a worker identity."
}
variable "scan_path" {
  type        = bool
  default     = false
  description = "Enable account-level Defender scanning, authenticated public Event Grid topic and queue."
}
variable "runtime" {
  type        = bool
  default     = false
  description = "Create integration network, private endpoints and two stopped Flex apps."
  validation {
    condition     = !var.runtime || var.scan_path
    error_message = "Provision the scan path before the runtime."
  }
}
variable "dropbox_app_key" {
  type        = string
  default     = ""
  description = "Public Dropbox client ID only. No token."
  validation {
    condition     = !var.runtime || can(regex("^[a-zA-Z0-9_-]{5,80}$", var.dropbox_app_key))
    error_message = "Supply a Dropbox app client ID before creating the worker."
  }
}
variable "workspace" {
  type        = bool
  default     = false
  description = "Create an optional Premium Azure Databricks workspace. No cluster."
}
variable "publish_definitions" {
  type    = bool
  default = false
  validation {
    condition     = !var.publish_definitions || var.runtime
    error_message = "Prepare and validate linked services before importing Data Factory definitions."
  }
}
variable "start_apps" {
  type    = bool
  default = false
  validation {
    condition     = !var.start_apps || var.runtime
    error_message = "Starting apps requires the runtime."
  }
}
data "azurerm_client_config" "current" {}
locals {
  p          = var.prefix
  rg         = azurerm_resource_group.lab.name
  loc        = azurerm_resource_group.lab.location
  tags       = { project = "document-lake", environment = "sandbox", data = "fictional" }
  apps       = var.runtime ? toset(["worker", "scanner"]) : toset([])
  accounts   = setunion(toset(["intake", "lake"]), local.apps, var.scan_path ? toset(["events"]) : toset([]))
  containers = merge({ quarantine = "intake", published = "lake", analytics = "lake" }, var.runtime ? { worker = "worker", scanner = "scanner" } : {})
}
resource "azurerm_resource_group" "lab" {
  name     = "rg-${local.p}"
  location = var.location
  tags     = local.tags
}
resource "azurerm_storage_account" "store" {
  for_each                        = local.accounts
  name                            = "${local.p}${each.key}"
  resource_group_name             = local.rg
  location                        = local.loc
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  is_hns_enabled                  = each.key == "lake"
  shared_access_key_enabled       = false
  allow_nested_items_to_be_public = false
  default_to_oauth_authentication = true
  public_network_access_enabled   = contains(["events", "intake"], each.key) && var.scan_path
  network_rules {
    default_action = "Deny"
    bypass         = contains(["events", "intake"], each.key) && var.scan_path ? ["AzureServices"] : ["None"]
  }
  min_tls_version = "TLS1_2"
  tags            = local.tags
}
# ARM control-plane resources avoid temporarily opening storage to the Terraform caller.
resource "azapi_resource" "container" {
  for_each  = local.containers
  type      = "Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01"
  parent_id = "${azurerm_storage_account.store[each.value].id}/blobServices/default"
  name      = each.key
  body      = { properties = { publicAccess = "None" } }
}
resource "azurerm_key_vault" "lab" {
  name                          = "kv-${local.p}"
  resource_group_name           = local.rg
  location                      = local.loc
  tenant_id                     = data.azurerm_client_config.current.tenant_id
  sku_name                      = "standard"
  rbac_authorization_enabled    = true
  public_network_access_enabled = false
  soft_delete_retention_days    = 7
  tags                          = local.tags
}
resource "azurerm_cognitive_account" "read" {
  name                          = "${local.p}-read"
  resource_group_name           = local.rg
  location                      = local.loc
  kind                          = "FormRecognizer"
  sku_name                      = "S0"
  custom_subdomain_name         = "${local.p}-read"
  local_auth_enabled            = false
  public_network_access_enabled = false
  tags                          = local.tags
}
resource "azurerm_mssql_server" "lab" {
  name                          = "${local.p}-sql"
  resource_group_name           = local.rg
  location                      = local.loc
  version                       = "12.0"
  minimum_tls_version           = "1.2"
  public_network_access_enabled = false
  azuread_administrator {
    azuread_authentication_only = true
    login_username              = var.sql_admin.name
    object_id                   = var.sql_admin.object_id
    tenant_id                   = data.azurerm_client_config.current.tenant_id
  }
  tags = local.tags
}
resource "azurerm_mssql_database" "ledger" {
  name      = "ledger"
  server_id = azurerm_mssql_server.lab.id
  sku_name  = "Basic"
  tags      = local.tags
}
resource "azurerm_data_factory" "lab" {
  name                            = "${local.p}-adf"
  resource_group_name             = local.rg
  location                        = local.loc
  managed_virtual_network_enabled = true
  identity { type = "SystemAssigned" }
  tags = local.tags
}
resource "azurerm_databricks_access_connector" "lake" {
  name                = "${local.p}-connector"
  resource_group_name = local.rg
  location            = local.loc
  identity { type = "SystemAssigned" }
  tags = local.tags
}
resource "azurerm_databricks_workspace" "lab" {
  count                       = var.workspace ? 1 : 0
  name                        = "${local.p}-workspace"
  resource_group_name         = local.rg
  managed_resource_group_name = "${local.rg}-managed"
  location                    = local.loc
  sku                         = "premium"
  custom_parameters { no_public_ip = true }
  tags = local.tags
}
resource "azurerm_role_assignment" "catalog" {
  for_each             = { published = "Storage Blob Data Reader", analytics = "Storage Blob Data Contributor" }
  principal_id         = azurerm_databricks_access_connector.lake.identity[0].principal_id
  principal_type       = "ServicePrincipal"
  role_definition_name = each.value
  scope                = azapi_resource.container[each.key].id
}
resource "azapi_resource" "pipeline" {
  depends_on = [azurerm_data_factory_linked_service_azure_databricks.notebook]
  for_each   = var.publish_definitions ? toset(["Intake", "Publish"]) : toset([])
  type       = "Microsoft.DataFactory/factories/pipelines@2018-06-01"
  parent_id  = azurerm_data_factory.lab.id
  name       = each.key
  body       = { properties = jsondecode(file("${path.module}/../adf/${each.key}.json")).properties }
}
output "sandbox" {
  value = { resource_group = local.rg, sql = azurerm_mssql_server.lab.fully_qualified_domain_name, factory = azurerm_data_factory.lab.name, root = "abfss://published@${azurerm_storage_account.store["lake"].name}.dfs.core.windows.net/", apps = { for k, v in azurerm_function_app_flex_consumption.app : k => v.name } }
}
