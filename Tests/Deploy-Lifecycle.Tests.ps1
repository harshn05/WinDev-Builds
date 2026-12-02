$ErrorActionPreference = 'Stop'
$Core = Join-Path (Split-Path -Parent $PSScriptRoot) 'Deploy-Lifecycle.ps1'
. $Core

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw "ASSERTION FAILED: $Message" }
}
function Assert-Throws([scriptblock]$Action, [string]$Message) {
    $thrown = $false
    try { & $Action } catch { $thrown = $true }
    Assert-True $thrown $Message
}
function New-TestBuild([string]$Root, [string]$Module, [string]$BuildId, [string]$Status = 'completed', [string]$ManifestBuildId = $BuildId, [bool]$WithMarker = $true) {
    $stageName = "$Module-$BuildId"
    $stage = Join-Path (Join-Path $Root 'Staging') $stageName
    $moduleRoot = Join-Path $stage $Module
    New-Item -ItemType Directory -Force -Path $moduleRoot | Out-Null
    $record = [ordered]@{
        schema_version = 1; module = $Module; build_id = $BuildId; status = $Status
        started_at_utc = '2026-12-02T00:00:00Z'; updated_at_utc = '2026-12-02T00:00:01Z'
        completed_at_utc = '2026-12-02T00:00:01Z'
        staging_path = "Staging/$stageName"
        module_path = "Staging/$stageName/$Module"
        manifest_path = "Staging/$stageName/$Module/Build-Manifest.json"
        log_path = $null; validation = @{ status = 'passed' }; error = $null; keep_work = $false
    }
    if ($WithMarker) {
        $record | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $stage 'Build-Status.json') -Encoding UTF8
    }
    $historyRoot = Join-Path $Root 'Build-Status'
    New-Item -ItemType Directory -Force -Path $historyRoot | Out-Null
    $record | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $historyRoot "$stageName.json") -Encoding UTF8
    @{ schema_version = 1; module = $Module; build_id = $ManifestBuildId; build_status = 'completed' } |
        ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $moduleRoot 'Build-Manifest.json') -Encoding UTF8
    return $stage
}

$root = Join-Path ([System.IO.Path]::GetTempPath()) ('windev-deploy-tests-' + [guid]::NewGuid().ToString('N'))
try {
    New-Item -ItemType Directory -Force -Path (Join-Path $root 'Staging') | Out-Null

    # Newest valid candidate wins.
    New-TestBuild $root 'WinDev-Base' '20261202-120000-000002' | Out-Null
    New-TestBuild $root 'WinDev-Base' '20261202-120000-000001' | Out-Null
    $selected = Get-LatestValidWinDevBuild -OutputRoot $root -Module 'WinDev-Base'
    Assert-True ($selected.BuildId -eq '20261202-120000-000002') 'Newest valid build should be selected.'

    # Invalid newest candidate is skipped in favour of the older valid build.
    New-TestBuild $root 'WinDev-Base' '20261202-120000-000003' 'failed' | Out-Null
    $selected = Get-LatestValidWinDevBuild -OutputRoot $root -Module 'WinDev-Base'
    Assert-True ($selected.BuildId -eq '20261202-120000-000002') 'Failed newest build should fall back.'

    # Missing marker, mismatched manifest identity, and unsafe paths are rejected.
    New-TestBuild $root 'WinDev-Python' '20261202-120000-000001' 'completed' '20261202-120000-000001' $false | Out-Null
    Assert-Throws { Get-LatestValidWinDevBuild -OutputRoot $root -Module 'WinDev-Python' } 'Missing marker must be rejected.'

    New-TestBuild $root 'WinDev-DotNet' '20261202-120000-000001' 'completed' 'wrong-id' | Out-Null
    Assert-Throws { Get-LatestValidWinDevBuild -OutputRoot $root -Module 'WinDev-DotNet' } 'Mismatched manifest build ID must be rejected.'

    $unsafeStage = New-TestBuild $root 'WinDev-ToolChains' '20261202-120000-000001'
    $markerPath = Join-Path $unsafeStage 'Build-Status.json'
    $marker = Get-Content -LiteralPath $markerPath -Raw | ConvertFrom-Json
    $marker.module_path = '..\outside'
    $marker | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $markerPath -Encoding UTF8
    Assert-Throws { Get-LatestValidWinDevBuild -OutputRoot $root -Module 'WinDev-ToolChains' } 'Path traversal must be rejected.'

    Write-Host 'Deploy lifecycle tests passed.' -ForegroundColor Green
}
finally {
    Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
}
