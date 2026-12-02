$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $RepoRoot 'Deploy-Lifecycle.ps1')
. (Join-Path $RepoRoot 'WinDev-Packaging.ps1')

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw "ASSERTION FAILED: $Message" }
}
function Write-TestJson([string]$Path, $Value) {
    $Value | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $Path -Encoding UTF8
}
function Get-TestBuildId([string]$Module, [int]$Sequence, [string]$Timestamp = '20261202-120000') {
    switch ($Module) {
        { $_ -in @('WinDev-Base','WinDev-Python','WinDev-ToolChains') } {
            return ('{0}-{1:D6}' -f $Timestamp, $Sequence)
        }
        'WinDev-MSYS2' {
            if ($Sequence -eq 1) { return $Timestamp }
            return ('{0}-{1:D2}' -f $Timestamp, $Sequence)
        }
        'WinDev-DotNet' {
            if ($Sequence -eq 1) { return $Timestamp }
            return ('{0}-{1}' -f $Timestamp, $Sequence)
        }
        default { throw "Unknown test module: $Module" }
    }
}
function New-TestBuild([string]$Root, [string]$Module, [string]$BuildId, [string]$Status = 'completed') {
    $required = (Get-WinDevPackagingRequiredPaths)[$Module]
    $stageName = "$Module-$BuildId"
    $outputRoot = Join-Path $Root 'Build-Output'
    $stage = Join-Path (Join-Path $outputRoot 'Staging') $stageName
    $moduleRoot = Join-Path $stage $Module
    New-Item -ItemType Directory -Force -Path $moduleRoot | Out-Null

    foreach ($relative in $required) {
        $path = Join-Path $moduleRoot $relative
        if ($relative -match '(^|\\)(Include|sdk|fxr|Packages)$') {
            New-Item -ItemType Directory -Force -Path $path | Out-Null
        }
        else {
            $parent = Split-Path -Parent $path
            if (-not (Test-Path -LiteralPath $parent -PathType Container)) {
                New-Item -ItemType Directory -Force -Path $parent | Out-Null
            }
            [System.IO.File]::WriteAllText($path, "fixture:${Module}:$BuildId")
        }
    }
    if ($Module -ceq 'WinDev-ToolChains') {
        $cl = Join-Path $moduleRoot 'msvc\VC\Tools\MSVC\14.50.0\bin\Hostx64\x64\cl.exe'
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $cl) | Out-Null
        [System.IO.File]::WriteAllText($cl, 'fixture:cl.exe')
    }

    $completedAt = $null
    if ($Status -ceq 'completed') { $completedAt = '2026-12-02T00:00:01Z' }
    $record = [ordered]@{
        schema_version = 1
        module = $Module
        build_id = $BuildId
        status = $Status
        started_at_utc = '2026-12-02T00:00:00Z'
        updated_at_utc = '2026-12-02T00:00:01Z'
        completed_at_utc = $completedAt
        staging_path = "Staging/$stageName"
        module_path = "Staging/$stageName/$Module"
        manifest_path = "Staging/$stageName/$Module/Build-Manifest.json"
        log_path = $null
        validation = @{ status = 'passed' }
        error = $null
        keep_work = $false
    }
    Write-TestJson (Join-Path $stage 'Build-Status.json') $record

    $historyRoot = Join-Path $outputRoot 'Build-Status'
    New-Item -ItemType Directory -Force -Path $historyRoot | Out-Null
    Write-TestJson (Join-Path $historyRoot "$stageName.json") $record
    Write-TestJson (Join-Path $moduleRoot 'Build-Manifest.json') @{
        schema_version = 1
        module = $Module
        build_id = $BuildId
        build_status = 'completed'
    }
    return (Get-Item -LiteralPath $stage)
}

$modules = @(Get-WinDevPackagingModuleNames)
$root = Join-Path ([System.IO.Path]::GetTempPath()) ('windev-phase11c-tests-' + [guid]::NewGuid().ToString('N'))
try {
    New-Item -ItemType Directory -Force -Path (Join-Path $root 'Build-Output\Staging') | Out-Null

    # 1. Exercise real candidate discovery and ordering for every module.
    foreach ($module in $modules) {
        $id1 = Get-TestBuildId $module 1
        $id2 = Get-TestBuildId $module 2
        $id10 = Get-TestBuildId $module 10
        $id99 = Get-TestBuildId $module 99
        New-TestBuild $root $module $id1 | Out-Null
        New-TestBuild $root $module $id2 | Out-Null
        New-TestBuild $root $module $id10 | Out-Null
        New-TestBuild $root $module $id99 'failed' | Out-Null

        $candidates = @(Get-WinDevBuildCandidates -OutputRoot (Join-Path $root 'Build-Output') -Module $module -RequiredRelativePaths (Get-WinDevPackagingRequiredPaths)[$module])
        Assert-True ($candidates.Count -eq 3) "$module must exclude its failed newest candidate."
        Assert-True ($candidates[0].BuildId -ceq $id10) "$module must rank its numeric/microsecond sequence 10 above sequence 2."
        Assert-True ($candidates[1].BuildId -ceq $id2) "$module must rank sequence 2 above sequence 1."
        Assert-True ($candidates[2].BuildId -ceq $id1) "$module must retain the oldest valid candidate."
        $latest = Get-LatestValidWinDevBuild -OutputRoot (Join-Path $root 'Build-Output') -Module $module -RequiredRelativePaths (Get-WinDevPackagingRequiredPaths)[$module]
        Assert-True ($latest.BuildId -ceq $id10) "$module latest valid selection must choose sequence 10."
    }

    # 2. Regex-shaped but impossible calendar dates must be rejected as candidates.
    foreach ($module in $modules) {
        $badId = Get-TestBuildId $module 1 '20261340-120000'
        $badDirectory = New-TestBuild $root $module $badId
        $validation = Test-WinDevBuildCandidate -Directory $badDirectory -Module $module -OutputRoot (Join-Path $root 'Build-Output') -RequiredRelativePaths (Get-WinDevPackagingRequiredPaths)[$module]
        Assert-True (-not $validation.IsValid) "$module must reject an impossible calendar date in build_id."
        Assert-True ($validation.Reason -match 'date|time|String') "$module invalid-date rejection must report the parse failure."
    }

    # 3. Exercise the real packaging selection path with all five modules.
    $packageRoot = Join-Path $root 'package-run'
    New-Item -ItemType Directory -Force -Path (Join-Path $packageRoot 'Build-Output\Staging') | Out-Null
    foreach ($module in $modules) {
        New-TestBuild $packageRoot $module (Get-TestBuildId $module 1) | Out-Null
        New-TestBuild $packageRoot $module (Get-TestBuildId $module 2) | Out-Null
        New-TestBuild $packageRoot $module (Get-TestBuildId $module 10) | Out-Null
        New-TestBuild $packageRoot $module (Get-TestBuildId $module 99) 'failed' | Out-Null
    }
    $createIso = {
        param($Source, $Destination, $Module)
        [System.IO.File]::WriteAllText($Destination, "MOCK-ISO|$Module|$Source")
    }
    $compress = {
        param($Source, $Destination, $Module)
        [System.IO.File]::WriteAllText($Destination, 'MOCK-ZST|' + [System.IO.File]::ReadAllText($Source))
    }
    $verify = {
        param($Path, $Module)
        return ([System.IO.File]::ReadAllText($Path).StartsWith('MOCK-ZST|'))
    }
    $package = Invoke-WinDevPackaging -Root $packageRoot -CreateIsoOperation $createIso -CompressOperation $compress -VerifyOperation $verify
    Assert-True $package.Succeeded 'Packaging must succeed with valid older candidates and failed newest candidates for all modules.'
    Assert-True ($package.Rebuilt -eq 5) 'Cross-module packaging test must rebuild all five module archives.'
    foreach ($module in $modules) {
        $expected = Get-TestBuildId $module 10
        Assert-True ($package.SelectedBuilds[$module].BuildId -ceq $expected) "Packaging must select sequence 10 for $module."
        Assert-True (Test-Path -LiteralPath (Join-Path $packageRoot "$module.iso") -PathType Leaf) "$module ISO must be published."
        Assert-True (Test-Path -LiteralPath (Join-Path $packageRoot "$module.iso.zst") -PathType Leaf) "$module ZST must be published."
    }

    Write-Host 'Cross-module lifecycle and packaging regression tests passed.' -ForegroundColor Green
}
finally {
    Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
}
