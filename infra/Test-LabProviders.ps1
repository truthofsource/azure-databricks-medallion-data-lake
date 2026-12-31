# Read-only Azure preflight. Never register providers or change CLI defaults here.
[CmdletBinding()]
param(
    [string]$Subscription = $env:LAB_SUBSCRIPTION_ID,
    [ValidateSet('Base','Scan','Runtime')]
    [string]$Stage = 'Runtime',
    [switch]$ReportOnly
)
$ErrorActionPreference = 'Stop'
if ($Subscription -notmatch '^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$') {
    throw 'Set LAB_SUBSCRIPTION_ID to the intended sandbox subscription GUID first.'
}
$required = @('Authorization','CognitiveServices','DataFactory','Databricks',
              'KeyVault','ManagedIdentity','Sql','Storage')
if ($Stage -ne 'Base') { $required += @('EventGrid','Security') }
if ($Stage -eq 'Runtime') { $required += @('App','Network','Web') }

$rows = az provider list --subscription $Subscription --only-show-errors --query '[].{name:namespace,state:registrationState}' --output json 2>$null
if ($LASTEXITCODE -ne 0 -or !$rows) {
    throw 'Cannot read the selected subscription. Check Azure CLI sign-in and permissions.'
}
$states = @{}
foreach ($row in ($rows | ConvertFrom-Json)) { $states[$row.name] = $row.state }
$blocked = 0
Write-Output "Azure provider readiness | $Stage | read only"
foreach ($suffix in ($required | Sort-Object)) {
    $name = "Microsoft.$suffix"
    $state = $states[$name]
    if ($state -notin @('Registered','NotRegistered','Registering','Unregistering')) {
        $state = 'Unknown'
    }
    if ($state -ne 'Registered') { $blocked++ }
    Write-Output ('{0,-34} {1}' -f $name,$state)
}
Write-Output "Pending or unknown providers: $blocked of $($required.Count)"
Write-Output 'This checks registration only. No resources or settings changed.'
if ($blocked -and !$ReportOnly) { exit 2 }
