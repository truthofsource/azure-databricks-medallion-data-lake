# Read-only. Check the intended lab workspace before uploading anything.
[CmdletBinding()]
param(
    [string]$Subscription = $env:LAB_SUBSCRIPTION_ID,
    [Parameter(Mandatory)][ValidatePattern('^[a-z][a-z0-9]{6,12}$')][string]$Prefix,
    [switch]$ReportOnly
)
$ErrorActionPreference='Stop'
if ($Subscription -notmatch '^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$') {
    throw 'Set LAB_SUBSCRIPTION_ID to the intended sandbox subscription GUID.'
}
$resource = "/subscriptions/$Subscription/resourceGroups/rg-$Prefix/providers/Microsoft.Databricks/workspaces/$Prefix-workspace"
$uri = "https://management.azure.com${resource}?api-version=2026-01-01"
$raw = az rest --method get --url $uri --subscription $Subscription --only-show-errors -o json 2>$null
if ($LASTEXITCODE -ne 0 -or !$raw) { throw 'Workspace metadata unavailable.' }
$workspace = $raw | ConvertFrom-Json
if ($workspace.id -ne $resource) { throw 'Wrong workspace.' }
$w = $workspace.properties
Write-Output "Region: $($workspace.location)"
Write-Output "Provisioning: $($w.provisioningState)"
Write-Output "Unity Catalog flag: $($w.isUcEnabled)"
if ($w.provisioningState -ne 'Succeeded' -or $w.isUcEnabled -ne $true) {
    Write-Output 'HOLD: Verify workspace access and Unity Catalog before running the notebook.'
    if (!$ReportOnly) { exit 2 }
} else {
    Write-Output 'Control plane ready. Verify API, metastore, permissions and storage independently.'
}
