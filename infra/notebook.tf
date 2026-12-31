# This connects the existing BuildLayers notebook activity. No cluster or job is created.
variable "notebook_cluster_id" {
  description = "Existing compatible sandbox cluster. Leave null to manage LabDatabricks separately."
  type        = string
  default     = null
  validation {
    condition = var.notebook_cluster_id == null ? true : (
      var.workspace && var.runtime &&
      can(regex("^[0-9]{4}-[0-9]{6}-[a-zA-Z0-9-]+$", var.notebook_cluster_id))
    )
    error_message = "A notebook link needs a sandbox workspace, PrivateAzureIR and an existing cluster ID."
  }
}

resource "azurerm_data_factory_managed_private_endpoint" "notebook" {
  count              = var.notebook_cluster_id == null ? 0 : 1
  name               = "link-databricks"
  data_factory_id    = azurerm_data_factory.lab.id
  target_resource_id = azurerm_databricks_workspace.lab[0].id
  subresource_name   = "databricks_ui_api"
  depends_on         = [azurerm_data_factory_integration_runtime_azure.managed]
}

resource "azurerm_data_factory_linked_service_azure_databricks" "notebook" {
  count                    = var.notebook_cluster_id == null ? 0 : 1
  name                     = "LabDatabricks"
  data_factory_id          = azurerm_data_factory.lab.id
  adb_domain               = "https://${azurerm_databricks_workspace.lab[0].workspace_url}"
  msi_workspace_id         = azurerm_databricks_workspace.lab[0].id
  existing_cluster_id      = var.notebook_cluster_id
  integration_runtime_name = azurerm_data_factory_integration_runtime_azure.managed[0].name
  depends_on               = [azurerm_data_factory_managed_private_endpoint.notebook]
}
