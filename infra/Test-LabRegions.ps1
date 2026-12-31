# Candidate screen only. Use PowerShell 7 and an existing Azure CLI sign-in.
[CmdletBinding()]
param(
    [string]$Subscription = $env:LAB_SUBSCRIPTION_ID,
    [string[]]$Regions = @('eastus2','southcentralus','centralus','eastus','westus2')
)
$ErrorActionPreference = 'Stop'
if ($Subscription -notmatch '^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$') {
    throw 'Set LAB_SUBSCRIPTION_ID to the intended subscription GUID.'
}
function Read-LabCapability([string[]]$QueryArgs) {
    $result = az @QueryArgs --subscription $Subscription --only-show-errors -o json 2>$null
    if ($LASTEXITCODE -ne 0 -or !$result) { throw 'Capability lookup failed. Check login and subscription permissions.' }
    return ($result | ConvertFrom-Json)
}
$flex = az functionapp list-flexconsumption-locations --subscription $Subscription -o tsv --only-show-errors 2>$null
if ($LASTEXITCODE -ne 0 -or !$flex) { throw 'Could not list Flex regions.' }
function Read-LabLocations([string]$Namespace,[string]$Type) {
    $locations = Read-LabCapability @('provider','show','--namespace',$Namespace,'--query',"resourceTypes[?resourceType=='$Type'].locations[]")
    if (!$locations) { throw "Region data unavailable for $Namespace." }
    return ($locations -replace ' ','')
}
$workspaces = Read-LabLocations 'Microsoft.Databricks' 'workspaces'
$factories = Read-LabLocations 'Microsoft.DataFactory' 'factories'
$results = foreach ($region in $Regions) {
    if ($region -notmatch '^[a-z0-9]+$') { throw 'Use Azure region codes.' }
    $sql = Read-LabCapability @('sql','db','list-editions','--location',$region,'--edition','Basic')
    $available = $sql.status -eq 'Available' -and @($sql.supportedServiceLevelObjectives | Where-Object {
        $_.name -eq 'Basic' -and $_.status -in @('Available','Default')
    }).Count -gt 0
    [pscustomobject]@{
        Region = $region
        SQLBasic = $available
        Flex = $region -in $flex
        WorkspaceListed = $region -in $workspaces
        FactoryListed = $region -in $factories
    }
}
$results | Format-Table -AutoSize
Write-Output 'Catalog checks only. Capacity, quotas, networking and policy still require review.'
