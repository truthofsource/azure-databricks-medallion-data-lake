locals {
  endpoints = var.runtime ? {
    intake       = ["intake", "blob", "blob.core.windows.net"]
    lake         = ["lake", "blob", "blob.core.windows.net"]
    dfs          = ["lake", "dfs", "dfs.core.windows.net"]
    events       = ["events", "queue", "queue.core.windows.net"]
    worker       = ["worker", "blob", "blob.core.windows.net"]
    scanner      = ["scanner", "blob", "blob.core.windows.net"]
    workerqueue  = ["worker", "queue", "queue.core.windows.net"]
    scannerqueue = ["scanner", "queue", "queue.core.windows.net"]
    vault        = ["vault", "vault", "vaultcore.azure.net"]
    read         = ["read", "account", "cognitiveservices.azure.com"]
    ledger       = ["ledger", "sqlServer", "database.windows.net"]
  } : {}
  targets = merge({ for k, v in azurerm_storage_account.store : k => v.id }, { vault = azurerm_key_vault.lab.id, read = azurerm_cognitive_account.read.id, ledger = azurerm_mssql_server.lab.id })
}
resource "azurerm_virtual_network" "lab" {
  count               = var.runtime ? 1 : 0
  name                = "${local.p}-network"
  resource_group_name = local.rg
  location            = local.loc
  address_space       = ["10.82.0.0/20"]
  tags                = local.tags
}
resource "azurerm_subnet" "app" {
  for_each             = local.apps
  name                 = each.key
  resource_group_name  = local.rg
  virtual_network_name = azurerm_virtual_network.lab[0].name
  address_prefixes     = [each.key == "worker" ? "10.82.1.0/24" : "10.82.2.0/24"]
  delegation {
    name = "flex"
    service_delegation {
      name    = "Microsoft.App/environments"
      actions = ["Microsoft.Network/virtualNetworks/subnets/join/action"]
    }
  }
}
resource "azurerm_subnet" "private" {
  count                = var.runtime ? 1 : 0
  name                 = "private"
  resource_group_name  = local.rg
  virtual_network_name = azurerm_virtual_network.lab[0].name
  address_prefixes     = ["10.82.3.0/24"]
}
resource "azurerm_private_dns_zone" "zone" {
  for_each            = toset([for entry in values(local.endpoints) : entry[2]])
  name                = "privatelink.${each.key}"
  resource_group_name = local.rg
  tags                = local.tags
}
resource "azurerm_private_dns_zone_virtual_network_link" "link" {
  for_each              = azurerm_private_dns_zone.zone
  name                  = "lab"
  resource_group_name   = local.rg
  private_dns_zone_name = each.value.name
  virtual_network_id    = azurerm_virtual_network.lab[0].id
  registration_enabled  = false
  tags                  = local.tags
}
resource "azurerm_private_endpoint" "path" {
  for_each            = local.endpoints
  name                = "pe-${local.p}-${each.key}"
  resource_group_name = local.rg
  location            = local.loc
  subnet_id           = azurerm_subnet.private[0].id
  private_service_connection {
    name                           = each.key
    private_connection_resource_id = local.targets[each.value[0]]
    subresource_names              = [each.value[1]]
    is_manual_connection           = false
  }
  private_dns_zone_group {
    name                 = "default"
    private_dns_zone_ids = [azurerm_private_dns_zone.zone[each.value[2]].id]
  }
  tags = local.tags
}
