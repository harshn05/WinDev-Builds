param()

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot

. (Join-Path $Root 'Deploy-Lifecycle.ps1')
. (Join-Path $Root 'WinDev-Packaging.ps1')

Write-Host ''
Write-Host '==================================================' -ForegroundColor Cyan
Write-Host '       WinDev Incremental ISO + ZST Packager' -ForegroundColor Cyan
Write-Host '==================================================' -ForegroundColor Cyan
Write-Host "Root: $Root"
Write-Host 'Inputs: newest lifecycle-valid completed staging builds'
Write-Host 'Change detection: file metadata (no content hashing)'
Write-Host ''

try {
    $result = Invoke-WinDevPackaging -Root $Root
}
catch {
    Write-Host 'PACKAGING PREFLIGHT FAILED' -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}

Write-Host ''
Write-Host 'Selected validated builds:' -ForegroundColor Green
foreach ($name in (Get-WinDevPackagingModuleNames)) {
    Write-Host ("  {0,-20} {1}" -f $name, $result.SelectedBuilds[$name].BuildId)
}

if (-not $result.Succeeded) {
    Write-Host 'COMPLETED WITH ERRORS' -ForegroundColor Red
    foreach ($failure in $result.FailedModules) { Write-Host $failure -ForegroundColor Red }
    exit 1
}

if ($result.Rebuilt -eq 0 -and $result.BaselinesCreated -gt 0) {
    Write-Host 'BASELINE INITIALIZED. No rebuild performed.' -ForegroundColor Yellow
    Write-Host 'Next run will rebuild only modules whose metadata changes.'
}
elseif ($result.Rebuilt -eq 0) {
    Write-Host 'ALL MODULES UNCHANGED. Nothing to rebuild.' -ForegroundColor Green
}
else {
    Write-Host "SUCCESS. Rebuilt $($result.Rebuilt) module(s)." -ForegroundColor Green
}
exit 0
