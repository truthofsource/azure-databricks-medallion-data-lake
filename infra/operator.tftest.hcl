mock_provider "azurerm" {
  mock_data "azurerm_client_config" {
    defaults = { tenant_id = "11111111-1111-1111-1111-111111111111" }
  }
  mock_resource "azurerm_databricks_workspace" {
    defaults = { workspace_id = "1234567890123456" }
  }
}
mock_provider "azapi" {}
mock_provider "external" {
  mock_data "external" {
    defaults = { result = { checked = "true" } }
  }
}
mock_provider "databricks" {
  alias = "account"
  mock_data "databricks_user" {
    defaults = { id = "12345", active = true }
  }
  mock_data "databricks_account_network_policy" {
    defaults = {
      ingress = {
        public_access = {
          restriction_mode = "RESTRICTED_ACCESS"
        }
      }
    }
  }
}
variables {
  subscription_id = "22222222-2222-2222-2222-222222222222"
  prefix          = "trialdoc73"
  sql_admin       = { name = "sandbox-group", object_id = "33333333-3333-3333-3333-333333333333" }
  workspace       = true
}
run "off" {
  command = plan
  assert {
    condition     = length(databricks_account_network_policy.operator) == 0 && length(databricks_workspace_network_option.operator) == 0
    error_message = "No account changes without explicit opt-in."
  }
}
run "attach" {
  command = plan
  variables {
    operator_access = { account_id = "44444444-4444-4444-4444-444444444444", user_name = "reader@example.com", ipv4 = "192.0.2.6", mode = "attach" }
  }
  assert {
    condition     = databricks_workspace_network_option.operator["lab"].network_policy_id == "lab-trialdoc73-operator" && databricks_account_network_policy.operator["lab"].ingress.public_access.restriction_mode == "RESTRICTED_ACCESS"
    error_message = "Bind only the named sandbox policy."
  }
  assert {
    condition     = length(databricks_account_network_policy.operator["lab"].ingress.public_access.allow_rules) == 2 && databricks_account_network_policy.operator["lab"].ingress.public_access.allow_rules[0].destination.workspace_ui.all_destinations && one(databricks_account_network_policy.operator["lab"].ingress.public_access.allow_rules[1].origin.included_ip_ranges.ip_ranges) == "192.0.2.6/32" && databricks_account_network_policy.operator["lab"].ingress.public_access.allow_rules[1].destination.workspace_api.scope_qualifier == "API_SCOPE_QUALIFIER_READ" && one(databricks_account_network_policy.operator["lab"].ingress.public_access.allow_rules[1].authentication.identities).principal_id == 12345
    error_message = "Keep UI and add only one operator at one IP with read access."
  }
}
run "restore" {
  command = plan
  variables {
    operator_access = { account_id = "44444444-4444-4444-4444-444444444444", user_name = "reader@example.com", ipv4 = "192.0.2.6", mode = "restore" }
  }
  assert {
    condition     = databricks_workspace_network_option.operator["lab"].network_policy_id == "default-policy" && length(databricks_account_network_policy.operator) == 1
    error_message = "Rebind before deleting the custom policy."
  }
}
run "reject_range" {
  command = plan
  variables {

    operator_access = { account_id = "44444444-4444-4444-4444-444444444444", user_name = "reader@example.com", ipv4 = "0.0.0.0/0", mode = "attach" }
  }

  expect_failures = [var.operator_access]
}
run "reject_private" {
  command = plan
  variables {

    operator_access = { account_id = "44444444-4444-4444-4444-444444444444", user_name = "reader@example.com", ipv4 = "10.1.0.3", mode = "attach" }
  }

  expect_failures = [var.operator_access]
}
run "reject_invalid" {
  command = plan
  variables {

    operator_access = { account_id = "44444444-4444-4444-4444-444444444444", user_name = "reader@example.com", ipv4 = "not-an-ip", mode = "attach" }
  }

  expect_failures = [var.operator_access]
}
run "reject_mode" {
  command = plan
  variables {

    operator_access = { account_id = "44444444-4444-4444-4444-444444444444", user_name = "reader@example.com", ipv4 = "192.0.2.6", mode = "wrong" }
  }

  expect_failures = [var.operator_access]
}
run "reject_no_workspace" {
  command = plan
  variables {
    workspace       = false
    operator_access = { account_id = "44444444-4444-4444-4444-444444444444", user_name = "reader@example.com", ipv4 = "192.0.2.6", mode = "attach" }
  }

  expect_failures = [var.operator_access]
}
run "reject_inactive" {
  command = plan
  variables {

    operator_access = { account_id = "44444444-4444-4444-4444-444444444444", user_name = "reader@example.com", ipv4 = "192.0.2.6", mode = "attach" }
  }
  override_data {
    target = data.databricks_user.operator["lab"]
    values = { id = "12345", active = false }
  }
  expect_failures = [databricks_account_network_policy.operator]
}
run "reject_open_default" {
  command = plan
  variables {

    operator_access = { account_id = "44444444-4444-4444-4444-444444444444", user_name = "reader@example.com", ipv4 = "192.0.2.6", mode = "attach" }
  }
  override_data {
    target = data.databricks_account_network_policy.baseline["lab"]
    values = { ingress = { public_access = { restriction_mode = "FULL_ACCESS" } } }
  }
  expect_failures = [databricks_account_network_policy.operator]
}
run "remove_after_restore" {
  command = plan
  variables {
    operator_access = { account_id = "44444444-4444-4444-4444-444444444444", user_name = "reader@example.com", ipv4 = "192.0.2.6", mode = "remove" }
  }
  assert {
    condition     = length(databricks_workspace_network_option.operator) == 0 && length(databricks_account_network_policy.operator) == 0 && length(data.external.binding) == 1
    error_message = "Verify the default assignment even when removing both Terraform resources."
  }
}
