variable "operator_access" {
  description = "Optional operator-only network policy. Restore the default binding before removing this object."
  type = object({
    account_id = string
    user_name  = string
    ipv4       = string
    mode       = string
  })
  default = null
  validation {
    condition = var.operator_access == null ? true : try(
      var.workspace && contains(["attach", "restore", "remove"], var.operator_access.mode) &&
      can(regex("^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$", var.operator_access.account_id)) &&
      can(regex("^[^@[:space:]]+@[^@[:space:]]+$", var.operator_access.user_name)) &&
      cidrhost("${var.operator_access.ipv4}/32", 0) == var.operator_access.ipv4 &&
    !can(regex("^(0|10|127|169\\.254|172\\.(1[6-9]|2[0-9]|3[01])|192\\.168|100\\.(6[4-9]|[78][0-9]|9[0-9]|1[01][0-9]|12[0-7])|22[4-9]|2[34][0-9]|25[0-5])\\.", var.operator_access.ipv4)), false)
    error_message = "Enable the sandbox workspace and supply an account UUID, operator UPN, single public IPv4 without a prefix, and attach, restore or remove."
  }
}

provider "databricks" {
  alias      = "account"
  host       = "https://accounts.azuredatabricks.net"
  account_id = try(var.operator_access.account_id, null)
  auth_type  = "azure-cli"
}

locals {
  access      = var.operator_access == null ? {} : { lab = var.operator_access }
  configured  = { for k, v in local.access : k => v if v.mode != "remove" }
  policy_name = "lab-${var.prefix}-operator"
}

data "external" "binding" {
  for_each = local.access
  program  = ["python", "${path.module}/check_binding.py"]
  query = {
    account_id   = each.value.account_id
    workspace_id = tostring(azurerm_databricks_workspace.lab[0].workspace_id)
    policy       = local.policy_name
    ipv4         = each.value.ipv4
    mode         = each.value.mode
  }
  lifecycle {
    postcondition {
      condition     = self.result.checked == "true"
      error_message = "Stop until the account policy and existing workspace binding are verified."
    }
  }
}

data "databricks_user" "operator" {
  provider  = databricks.account
  for_each  = local.configured
  user_name = each.value.user_name
}

data "databricks_account_network_policy" "baseline" {
  provider          = databricks.account
  for_each          = local.configured
  network_policy_id = "default-policy"
}

resource "databricks_account_network_policy" "operator" {
  provider               = databricks.account
  for_each               = local.configured
  network_policy_id      = local.policy_name
  account_id             = each.value.account_id
  egress                 = data.databricks_account_network_policy.baseline[each.key].egress
  cross_workspace_policy = data.databricks_account_network_policy.baseline[each.key].cross_workspace_policy
  ingress_dry_run        = data.databricks_account_network_policy.baseline[each.key].ingress_dry_run
  ingress = {
    private_access         = data.databricks_account_network_policy.baseline[each.key].ingress.private_access
    cross_workspace_access = data.databricks_account_network_policy.baseline[each.key].ingress.cross_workspace_access
    public_access = {
      restriction_mode = "RESTRICTED_ACCESS"
      deny_rules       = data.databricks_account_network_policy.baseline[each.key].ingress.public_access.deny_rules
      # The read-only guard verifies this is the only public allow rule on the default.
      allow_rules = [{
        label       = "Existing workspace UI access"
        origin      = { all_ip_ranges = true }
        destination = { workspace_ui = { all_destinations = true } }
        }, {
        label       = "Sandbox operator reads"
        origin      = { included_ip_ranges = { ip_ranges = ["${each.value.ipv4}/32"] } }
        destination = { workspace_api = { scopes = ["all-apis"], scope_qualifier = "API_SCOPE_QUALIFIER_READ" } }
        authentication = {
          identity_type = "IDENTITY_TYPE_SELECTED_IDENTITIES"
          identities    = [{ principal_type = "PRINCIPAL_TYPE_USER", principal_id = tonumber(data.databricks_user.operator[each.key].id) }]
        }
      }]
    }
  }
  depends_on = [data.external.binding]
  lifecycle {
    precondition {
      condition     = try(data.databricks_user.operator[each.key].active && lower(data.databricks_user.operator[each.key].user_name) == lower(each.value.user_name) && tonumber(data.databricks_user.operator[each.key].id) > 0, false)
      error_message = "The named Databricks operator must be active and match the lookup."
    }
    precondition {
      condition     = try(data.databricks_account_network_policy.baseline[each.key].ingress.public_access.restriction_mode == "RESTRICTED_ACCESS", false)
      error_message = "Stop and review the account default before using this restricted sandbox pattern."
    }
  }
}

resource "databricks_workspace_network_option" "operator" {
  provider          = databricks.account
  for_each          = local.configured
  workspace_id      = tonumber(azurerm_databricks_workspace.lab[0].workspace_id)
  network_policy_id = each.value.mode == "restore" ? "default-policy" : databricks_account_network_policy.operator[each.key].network_policy_id
}
