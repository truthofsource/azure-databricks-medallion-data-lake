resource "azurerm_data_factory_integration_runtime_azure" "managed" {
  count                   = var.runtime ? 1 : 0
  name                    = "PrivateAzureIR"
  data_factory_id         = azurerm_data_factory.lab.id
  location                = local.loc
  virtual_network_enabled = true
}
resource "azurerm_data_factory_managed_private_endpoint" "adf" {
  for_each           = var.runtime ? toset(["worker", "vault"]) : toset([])
  name               = "link-${each.key}"
  data_factory_id    = azurerm_data_factory.lab.id
  target_resource_id = each.key == "worker" ? azurerm_function_app_flex_consumption.app["worker"].id : azurerm_key_vault.lab.id
  subresource_name   = each.key == "worker" ? "sites" : "vault"
  depends_on         = [azurerm_data_factory_integration_runtime_azure.managed]
}
resource "azurerm_public_ip" "egress" {
  count               = var.start_apps ? 1 : 0
  name                = "${local.p}-out"
  resource_group_name = local.rg
  location            = local.loc
  allocation_method   = "Static"
  sku                 = "Standard"
  tags                = local.tags
}
resource "azurerm_nat_gateway" "worker" {
  count               = var.start_apps ? 1 : 0
  name                = "${local.p}-nat"
  resource_group_name = local.rg
  location            = local.loc
  sku_name            = "Standard"
  tags                = local.tags
}
resource "azurerm_nat_gateway_public_ip_association" "egress" {
  count                = var.start_apps ? 1 : 0
  nat_gateway_id       = azurerm_nat_gateway.worker[0].id
  public_ip_address_id = azurerm_public_ip.egress[0].id
}
resource "azurerm_subnet_nat_gateway_association" "worker" {
  count          = var.start_apps ? 1 : 0
  subnet_id      = azurerm_subnet.app["worker"].id
  nat_gateway_id = azurerm_nat_gateway.worker[0].id
  depends_on     = [azurerm_nat_gateway_public_ip_association.egress]
}
