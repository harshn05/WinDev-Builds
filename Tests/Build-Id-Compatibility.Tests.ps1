# Focused build-ID compatibility and ordering regression tests.
$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $RepoRoot 'Deploy-Lifecycle.ps1')

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw "ASSERTION FAILED: $Message" }
}

$valid = @(
    @{Module='WinDev-Base';Id='20261202-120000-123456'},
    @{Module='WinDev-Python';Id='20261202-120000-123456'},
    @{Module='WinDev-ToolChains';Id='20261202-120000-123456'},
    @{Module='WinDev-MSYS2';Id='20261202-120000'},
    @{Module='WinDev-MSYS2';Id='20261202-120000-01'},
    @{Module='WinDev-MSYS2';Id='20261202-120000-12'},
    @{Module='WinDev-DotNet';Id='20261202-120000'},
    @{Module='WinDev-DotNet';Id='20261202-120000-1'},
    @{Module='WinDev-DotNet';Id='20261202-120000-10'}
)
foreach ($item in $valid) {
    Assert-True (Test-WinDevBuildId -BuildId $item.Id -Module $item.Module) "Should accept $($item.Module) ID $($item.Id)."
}

$invalid = @(
    @{Module='WinDev-Base';Id='20261202-120000'},
    @{Module='WinDev-MSYS2';Id='20261202-120000-001'},
    @{Module='WinDev-DotNet';Id='20261202-120000-01x'},
    @{Module='WinDev-Python';Id='20261202-120000-1'},
    @{Module='WinDev-ToolChains';Id='20261202-120000-12345'},
    @{Module='WinDev-Base';Id='2026-12-02-120000-123456'},
    @{Module='Unknown';Id='20261202-120000-123456'}
)
foreach ($item in $invalid) {
    Assert-True (-not (Test-WinDevBuildId -BuildId $item.Id -Module $item.Module)) "Should reject $($item.Module) ID $($item.Id)."
}

$dotnet = @('20261202-120000','20261202-120000-1','20261202-120000-2','20261202-120000-10')
$orderedDotnet = @($dotnet | ForEach-Object {
    $s = Get-WinDevBuildIdSortValues -BuildId $_ -Module 'WinDev-DotNet'
    [pscustomobject]@{Id=$_;TimestampTicks=$s.TimestampTicks;Fraction=$s.Fraction;Collision=$s.Collision}
} | Sort-Object TimestampTicks,Fraction,Collision)
Assert-True (($orderedDotnet.Id -join ',') -ceq '20261202-120000,20261202-120000-1,20261202-120000-2,20261202-120000-10') 'DotNet collision suffixes must sort numerically.'

$msys = @('20261202-120000','20261202-120000-01','20261202-120000-02','20261202-120000-12')
$orderedMsys = @($msys | ForEach-Object {
    $s = Get-WinDevBuildIdSortValues -BuildId $_ -Module 'WinDev-MSYS2'
    [pscustomobject]@{Id=$_;TimestampTicks=$s.TimestampTicks;Fraction=$s.Fraction;Collision=$s.Collision}
} | Sort-Object TimestampTicks,Fraction,Collision)
Assert-True (($orderedMsys.Id -join ',') -ceq '20261202-120000,20261202-120000-01,20261202-120000-02,20261202-120000-12') 'MSYS2 collision suffixes must sort numerically.'

$base = @('20261202-120000-000001','20261202-120000-000010','20261202-120001-000001')
$orderedBase = @($base | ForEach-Object {
    $s = Get-WinDevBuildIdSortValues -BuildId $_ -Module 'WinDev-Base'
    [pscustomobject]@{Id=$_;TimestampTicks=$s.TimestampTicks;Fraction=$s.Fraction;Collision=$s.Collision}
} | Sort-Object TimestampTicks,Fraction,Collision)
Assert-True (($orderedBase.Id -join ',') -ceq ($base -join ',')) 'Microsecond IDs must sort chronologically.'

Write-Host 'Build-ID compatibility tests passed.' -ForegroundColor Green
