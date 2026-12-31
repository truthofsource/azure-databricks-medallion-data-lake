mock_provider "external" {}
mock_provider "databricks" {
  alias = "account"
}
mock_provider "azurerm" {
  mock_data "azurerm_client_config" {
    defaults = { tenant_id = "11111111-1111-1111-1111-111111111111" }
  }
}
mock_provider "azapi" {}
variables {
  subscription_id = "22222222-2222-2222-2222-222222222222"
  prefix          = "trialdoc73"
  sql_admin       = { name = "sandbox-group", object_id = "33333333-3333-3333-3333-333333333333" }
}
run "base" {
  command = plan
  assert {
    condition     = length(azurerm_storage_account.store) == 2 && length(azurerm_function_app_flex_consumption.app) == 0 && length(azurerm_databricks_workspace.lab) == 0 && length(azurerm_eventgrid_topic.scan) == 0 && alltrue([for s in azurerm_storage_account.store : !s.public_network_access_enabled && !s.shared_access_key_enabled])
    error_message = "Base should have only closed storage and no apps, topic or workspace."
  }
}
run "scan" {
  command = plan
  variables { scan_path = true }
  assert {
    condition     = length(azapi_resource.queue) == 2 && !azurerm_eventgrid_topic.scan[0].local_auth_enabled && azurerm_security_center_storage_defender.scan[0].malware_scanning_on_upload_cap_gb_per_month == 1 && !azurerm_storage_account.store["lake"].public_network_access_enabled
    error_message = "Check scan path, cap and lake exposure."
  }
}
run "stopped" {
  command = plan
  variables {
    runtime         = true
    scan_path       = true
    dropbox_app_key = "fictional01"
    workspace       = true
  }
  assert {
    condition     = length(azurerm_nat_gateway.worker) == 0 && length(azurerm_data_factory_managed_private_endpoint.adf) == 2 && length(azurerm_private_endpoint.path) == 11 && length(azurerm_private_endpoint.app) == 2 && length(azurerm_role_assignment.credential) == 0 && length(azapi_resource.pipeline) == 0 && alltrue([for k, a in azurerm_function_app_flex_consumption.app : !a.enabled && !a.public_network_access_enabled && a.app_settings["APP_ROLE"] == k])
    error_message = "Check endpoints, app identities, ingress and startup."
  }
  assert {
    condition     = length(azurerm_data_factory_managed_private_endpoint.notebook) == 0 && length(azurerm_data_factory_linked_service_azure_databricks.notebook) == 0
    error_message = "The notebook connection must remain opt-in."
  }
}
run "activated" {
  command = plan
  variables {
    runtime             = true
    scan_path           = true
    dropbox_app_key     = "fictional01"
    start_apps          = true
    publish_definitions = true
  }
  assert {
    condition     = length(azurerm_subnet_nat_gateway_association.worker) == 1 && length(azapi_resource.pipeline) == 2 && length(azurerm_role_assignment.credential) == 2 && !contains(keys(azurerm_function_app_flex_consumption.app["scanner"].app_settings), "DROPBOX_APP_KEY") && alltrue([for a in azurerm_function_app_flex_consumption.app : a.enabled && !a.public_network_access_enabled])
    error_message = "Check enabled stage and role boundaries."
  }
}
run "reject_missing_scan" {
  command = plan
  variables { runtime = true }
  expect_failures = [var.runtime]
}
run "reject_missing_client" {
  command = plan
  variables {
    runtime   = true
    scan_path = true
  }
  expect_failures = [var.dropbox_app_key]
}
run "reject_no_runtime" {
  command = plan
  variables {
    start_apps = true
  }
  expect_failures = [var.start_apps]
}
run "reject_publish" {
  command = plan
  variables { publish_definitions = true }
  expect_failures = [var.publish_definitions]
}

run "notebook_link" {
  command = plan
  variables {
    runtime             = true
    scan_path           = true
    workspace           = true
    dropbox_app_key     = "fictional01"
    notebook_cluster_id = "0101-000000-example"
  }
  assert {
    condition     = one(azurerm_data_factory_linked_service_azure_databricks.notebook).name == "LabDatabricks" && one(azurerm_data_factory_linked_service_azure_databricks.notebook).access_token == null && one(azurerm_data_factory_linked_service_azure_databricks.notebook).integration_runtime_name == "PrivateAzureIR" && one(azurerm_data_factory_managed_private_endpoint.notebook).subresource_name == "databricks_ui_api" && length(azapi_resource.pipeline) == 0
    error_message = "Use a private managed runtime, no token and no automatic publication."
  }
  assert {
    condition = one(flatten([
      for activity in jsondecode(file("${path.module}/../adf/Publish.json")).properties.activities : [
        for task in try(activity.typeProperties.ifTrueActivities, []) : task.linkedServiceName.referenceName
        if task.name == "BuildLayers" && task.type == "DatabricksNotebook"
      ] if activity.name == "ReadyOnly"
    ])) == one(azurerm_data_factory_linked_service_azure_databricks.notebook).name
    error_message = "The Publish pipeline must use the linked service managed here."
  }
}

run "reject_link_without_workspace" {
  command = plan
  variables {
    runtime             = true
    scan_path           = true
    dropbox_app_key     = "fictional01"
    notebook_cluster_id = "0101-000000-example"
  }
  expect_failures = [var.notebook_cluster_id]
}

run "reject_link_without_runtime" {
  command = plan
  variables {
    workspace           = true
    notebook_cluster_id = "0101-000000-example"
  }
  expect_failures = [var.notebook_cluster_id]
}
