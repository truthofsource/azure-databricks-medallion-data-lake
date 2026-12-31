resource "azurerm_service_plan" "flex" {
  for_each            = local.apps
  name                = "${local.p}-${each.key}-plan"
  resource_group_name = local.rg
  location            = local.loc
  os_type             = "Linux"
  sku_name            = "FC1"
  tags                = local.tags
}
resource "azurerm_function_app_flex_consumption" "app" {
  for_each                                       = local.apps
  name                                           = "${local.p}-${each.key}"
  resource_group_name                            = local.rg
  location                                       = local.loc
  service_plan_id                                = azurerm_service_plan.flex[each.key].id
  enabled                                        = var.start_apps
  public_network_access_enabled                  = false
  https_only                                     = true
  webdeploy_publish_basic_authentication_enabled = false
  storage_container_type                         = "blobContainer"
  storage_container_endpoint                     = "${azurerm_storage_account.store[each.key].primary_blob_endpoint}${azapi_resource.container[each.key].name}"
  storage_authentication_type                    = "SystemAssignedIdentity"
  runtime_name                                   = "python"
  runtime_version                                = "3.12"
  maximum_instance_count                         = 40
  instance_memory_in_mb                          = 2048
  virtual_network_subnet_id                      = azurerm_subnet.app[each.key].id
  identity { type = "SystemAssigned" }
  site_config {
    minimum_tls_version = "1.2"
  }
  app_settings = merge({
    APP_ROLE                         = each.key
    AzureWebJobsStorage__accountName = azurerm_storage_account.store[each.key].name
    SQL_SERVER                       = azurerm_mssql_server.lab.name
    SQL_DATABASE                     = azurerm_mssql_database.ledger.name
    INTAKE_ACCOUNT                   = azurerm_storage_account.store["intake"].name
    }, each.key == "worker" ? tomap({
      LAKE_ACCOUNT      = azurerm_storage_account.store["lake"].name
      VAULT_NAME        = azurerm_key_vault.lab.name
      DROPBOX_APP_KEY   = var.dropbox_app_key
      DOCUMENT_RESOURCE = azurerm_cognitive_account.read.custom_subdomain_name
      }) : tomap({
      SCAN_TOPIC                 = azurerm_eventgrid_topic.scan[0].id
      ScanQueue__queueServiceUri = azurerm_storage_account.store["events"].primary_queue_endpoint
  }))
  tags       = local.tags
  depends_on = [azurerm_private_endpoint.path, azurerm_private_dns_zone_virtual_network_link.link]
}
locals {
  rights = var.runtime ? {
    workerhost  = ["worker", "Storage Blob Data Owner", azurerm_storage_account.store["worker"].id]
    scannerhost = ["scanner", "Storage Blob Data Owner", azurerm_storage_account.store["scanner"].id]
    scanqueue   = ["scanner", "Storage Queue Data Message Processor", azapi_resource.queue["scan-results"].id]
    scanread    = ["scanner", "Storage Queue Data Reader", azapi_resource.queue["scan-results"].id]
    poison      = ["scanner", "Storage Queue Data Contributor", azapi_resource.queue["scan-results-poison"].id]
    input       = ["worker", "Storage Blob Data Contributor", azapi_resource.container["quarantine"].id]
    export      = ["worker", "Storage Blob Data Contributor", azapi_resource.container["published"].id]
    ocr         = ["worker", "Cognitive Services User", azurerm_cognitive_account.read.id]
  } : {}
}
resource "azurerm_role_assignment" "functions" {
  for_each             = local.rights
  scope                = each.value[2]
  role_definition_name = each.value[1]
  principal_id         = azurerm_function_app_flex_consumption.app[each.value[0]].identity[0].principal_id
  principal_type       = "ServicePrincipal"
}
resource "azurerm_role_assignment" "credential" {
  for_each             = var.start_apps ? toset(["dropbox-refresh", "dropbox-secret"]) : toset([])
  scope                = "${azurerm_key_vault.lab.id}/secrets/${each.key}"
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_function_app_flex_consumption.app["worker"].identity[0].principal_id
  principal_type       = "ServicePrincipal"
}
resource "azurerm_private_dns_zone" "site" {
  count               = var.runtime ? 1 : 0
  name                = "privatelink.azurewebsites.net"
  resource_group_name = local.rg
  tags                = local.tags
}
resource "azurerm_private_dns_zone_virtual_network_link" "site" {
  count                 = var.runtime ? 1 : 0
  name                  = "lab"
  resource_group_name   = local.rg
  private_dns_zone_name = azurerm_private_dns_zone.site[0].name
  virtual_network_id    = azurerm_virtual_network.lab[0].id
  tags                  = local.tags
}
resource "azurerm_private_endpoint" "app" {
  for_each            = local.apps
  name                = "pe-${local.p}-${each.key}-site"
  resource_group_name = local.rg
  location            = local.loc
  subnet_id           = azurerm_subnet.private[0].id
  private_service_connection {
    name                           = "site"
    private_connection_resource_id = azurerm_function_app_flex_consumption.app[each.key].id
    subresource_names              = ["sites"]
    is_manual_connection           = false
  }
  private_dns_zone_group {
    name                 = "default"
    private_dns_zone_ids = [azurerm_private_dns_zone.site[0].id]
  }
  tags = local.tags
}
