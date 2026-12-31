resource "azapi_resource" "queue" {
  for_each  = var.scan_path ? toset(["scan-results", "scan-results-poison"]) : toset([])
  type      = "Microsoft.Storage/storageAccounts/queueServices/queues@2023-05-01"
  parent_id = "${azurerm_storage_account.store["events"].id}/queueServices/default"
  name      = each.key
  body      = { properties = {} }
}
resource "azurerm_eventgrid_topic" "scan" {
  count                         = var.scan_path ? 1 : 0
  name                          = "${local.p}-results"
  resource_group_name           = local.rg
  location                      = local.loc
  input_schema                  = "EventGridSchema"
  public_network_access_enabled = true
  local_auth_enabled            = false
  identity { type = "SystemAssigned" }
  tags = local.tags
}
resource "azurerm_role_assignment" "sender" {
  count                = var.scan_path ? 1 : 0
  scope                = azapi_resource.queue["scan-results"].id
  role_definition_name = "Storage Queue Data Message Sender"
  principal_id         = azurerm_eventgrid_topic.scan[0].identity[0].principal_id
  principal_type       = "ServicePrincipal"
}
resource "azurerm_eventgrid_event_subscription" "scan" {
  count                 = var.scan_path ? 1 : 0
  name                  = "scan-results"
  scope                 = azurerm_eventgrid_topic.scan[0].id
  included_event_types  = ["Microsoft.Security.MalwareScanningResult"]
  event_delivery_schema = "EventGridSchema"
  delivery_identity { type = "SystemAssigned" }
  storage_queue_endpoint {
    storage_account_id = azurerm_storage_account.store["events"].id
    queue_name         = azapi_resource.queue["scan-results"].name
  }
  depends_on = [azurerm_role_assignment.sender]
}
resource "azurerm_security_center_storage_defender" "scan" {
  count                                       = var.scan_path ? 1 : 0
  storage_account_id                          = azurerm_storage_account.store["intake"].id
  override_subscription_settings_enabled      = true
  malware_scanning_on_upload_enabled          = true
  malware_scanning_on_upload_cap_gb_per_month = 1
  sensitive_data_discovery_enabled            = false
  scan_results_event_grid_topic_id            = azurerm_eventgrid_topic.scan[0].id
  depends_on                                  = [azurerm_eventgrid_event_subscription.scan]
}
