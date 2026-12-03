$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $RepoRoot 'Deploy-Lifecycle.ps1')
. (Join-Path $RepoRoot 'WinDev-Packaging.ps1')

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw "ASSERTION FAILED: $Message" }
}
function Assert-Throws([scriptblock]$Action, [string]$Message) {
    $thrown = $false
    try { & $Action } catch { $thrown = $true }
    Assert-True $thrown $Message
}
function Write-TestJson([string]$Path, $Value) {
    $Value | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $Path -Encoding UTF8
}
function Get-FileSha256([string]$Path) {
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
}
function Get-ArtifactSnapshot([string]$Root) {
    $records = @()
    foreach ($relativeRoot in @('.win-dev-manifests')) {
        $directory = Join-Path $Root $relativeRoot
        if (Test-Path -LiteralPath $directory -PathType Container) {
            foreach ($file in (Get-ChildItem -LiteralPath $directory -File -Recurse | Sort-Object FullName)) {
                $records += ($file.FullName.Substring($Root.Length + 1) + ':' + (Get-FileSha256 $file.FullName))
            }
        }
    }
    foreach ($file in (Get-ChildItem -LiteralPath $Root -File -Force | Where-Object {
        $_.Name -match '^WinDev-(Base|MSYS2|Python|ToolChains|DotNet)\.iso(\.zst)?$'
    } | Sort-Object Name)) {
        $records += ($file.Name + ':' + (Get-FileSha256 $file.FullName))
    }
    return ($records -join "`n")
}

$Modules = @(Get-WinDevPackagingModuleNames)
$Required = Get-WinDevPackagingRequiredPaths

function Get-PackageTestBuildId([string]$Module, [int]$Sequence = 1) {
    switch ($Module) {
        { $_ -in @('WinDev-Base', 'WinDev-Python', 'WinDev-ToolChains') } {
            return ('20261202-120000-{0:D6}' -f $Sequence)
        }
        'WinDev-MSYS2' {
            if ($Sequence -eq 1) { return '20261202-120000' }
            return ('20261202-120000-{0:D2}' -f $Sequence)
        }
        'WinDev-DotNet' {
            if ($Sequence -eq 1) { return '20261202-120000' }
            return ('20261202-120000-{0}' -f $Sequence)
        }
        default { throw "Unknown package test module: $Module" }
    }
}

function New-PackageBuild {
    param(
        [string]$Root,
        [string]$Module,
        [string]$BuildId,
        [string]$Status = 'completed'
    )
    $stageName = "$Module-$BuildId"
    $outputRoot = Join-Path $Root 'Build-Output'
    $stage = Join-Path (Join-Path $outputRoot 'Staging') $stageName
    $moduleRoot = Join-Path $stage $Module
    New-Item -ItemType Directory -Force -Path $moduleRoot | Out-Null

    foreach ($relative in $Required[$Module]) {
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
    return $stage
}

function New-PackageFixture([string]$Root) {
    New-Item -ItemType Directory -Force -Path (Join-Path $Root 'Build-Output\Staging') | Out-Null
    foreach ($module in $Modules) {
        $buildId = Get-PackageTestBuildId -Module $module
        New-PackageBuild -Root $Root -Module $module -BuildId $buildId | Out-Null
    }
}

$root = Join-Path ([System.IO.Path]::GetTempPath()) ('windev-packaging-tests-' + [guid]::NewGuid().ToString('N'))
try {
    New-Item -ItemType Directory -Force -Path $root | Out-Null

    # 1. Successful mocked build, selection fallback, and output naming.
    $successRoot = Join-Path $root 'success'
    New-Item -ItemType Directory -Force -Path $successRoot | Out-Null
    New-PackageFixture $successRoot
    New-PackageBuild -Root $successRoot -Module 'WinDev-Base' -BuildId (Get-PackageTestBuildId -Module 'WinDev-Base' -Sequence 2) -Status 'failed' | Out-Null

    $createMock = {
        param($Source, $Destination, $Module)
        [System.IO.File]::WriteAllText($Destination, "MOCK-ISO|$Module|$Source")
    }
    $compressMock = {
        param($Source, $Destination, $Module)
        $isoPayload = [System.IO.File]::ReadAllText($Source)
        [System.IO.File]::WriteAllText($Destination, "MOCK-ZST|$isoPayload")
    }
    $verifyMock = {
        param($Path, $Module)
        return ([System.IO.File]::ReadAllText($Path).StartsWith('MOCK-ZST|'))
    }

    $result = Invoke-WinDevPackaging -Root $successRoot `
        -CreateIsoOperation $createMock `
        -CompressOperation $compressMock `
        -VerifyOperation $verifyMock
    Assert-True $result.Succeeded 'All mocked packaging operations should succeed.'
    Assert-True ($result.Rebuilt -eq 5) 'A fresh fixture should rebuild all five module archives.'
    Assert-True ($result.SelectedBuilds['WinDev-Base'].BuildId -eq (Get-PackageTestBuildId -Module 'WinDev-Base')) 'Invalid newest Base candidate must fall back to the older valid build.'
    foreach ($module in $Modules) {
        $expectedBuildId = Get-PackageTestBuildId -Module $module
        Assert-True ($result.SelectedBuilds[$module].BuildId -ceq $expectedBuildId) "$module must select its valid module-specific build ID."
        Assert-True (Test-Path -LiteralPath (Join-Path $successRoot "$module.iso") -PathType Leaf) "$module ISO must be published."
        Assert-True (Test-Path -LiteralPath (Join-Path $successRoot "$module.iso.zst") -PathType Leaf) "$module ZST must be published."
        Assert-True (Test-Path -LiteralPath (Join-Path $successRoot ".win-dev-manifests\$module.json") -PathType Leaf) "$module metadata manifest must be written."
    }
    $baseIso = Join-Path $successRoot 'WinDev-Base.iso'
    Assert-True (([System.IO.File]::ReadAllText($baseIso)).Contains('WinDev-Base-' + (Get-PackageTestBuildId -Module 'WinDev-Base'))) 'Packaging must use the selected older valid Base staging directory.'

    # 2. A second run with unchanged source metadata must not invoke mock tools.
    $counter = [pscustomobject]@{ Count = 0 }
    $countingCreate = { param($s, $d, $m) $counter.Count++; [System.IO.File]::WriteAllText($d, 'unexpected') }.GetNewClosure()
    $countingCompress = { param($s, $d, $m) $counter.Count++; [System.IO.File]::WriteAllText($d, 'unexpected') }.GetNewClosure()
    $incremental = Invoke-WinDevPackaging -Root $successRoot `
        -CreateIsoOperation $countingCreate `
        -CompressOperation $countingCompress `
        -VerifyOperation $verifyMock
    Assert-True $incremental.Succeeded 'Incremental packaging run should succeed.'
    Assert-True ($incremental.Rebuilt -eq 0) 'Unchanged inputs should not rebuild.'
    Assert-True ($counter.Count -eq 0) 'Mock tools must not run when metadata and outputs are unchanged.'

    # 3. Invalid all-five preflight must preserve every archive and metadata byte.
    $invalidRoot = Join-Path $root 'invalid-preflight'
    New-Item -ItemType Directory -Force -Path $invalidRoot | Out-Null
    New-PackageFixture $invalidRoot
    foreach ($module in $Modules) {
        [System.IO.File]::WriteAllText((Join-Path $invalidRoot "$module.iso"), "old-iso:$module")
        [System.IO.File]::WriteAllText((Join-Path $invalidRoot "$module.iso.zst"), "old-zst:$module")
    }
    New-Item -ItemType Directory -Force -Path (Join-Path $invalidRoot '.win-dev-manifests') | Out-Null
    [System.IO.File]::WriteAllText((Join-Path $invalidRoot '.win-dev-manifests\sentinel.json'), 'keep-this-manifest')
    $dotnetBuildId = Get-PackageTestBuildId -Module 'WinDev-DotNet'
    $badMarker = Join-Path $invalidRoot "Build-Output\Staging\WinDev-DotNet-$dotnetBuildId\Build-Status.json"
    Remove-Item -LiteralPath $badMarker -Force
    $before = Get-ArtifactSnapshot $invalidRoot
    Assert-Throws {
        Invoke-WinDevPackaging -Root $invalidRoot `
            -CreateIsoOperation $createMock `
            -CompressOperation $compressMock `
            -VerifyOperation $verifyMock
    } 'Missing one completed module must fail packaging preflight.'
    $after = Get-ArtifactSnapshot $invalidRoot
    Assert-True ($before -ceq $after) 'Invalid preflight must preserve all ISO, ZST and metadata files byte-for-byte.'

    # 4. Compression failure must preserve old archive pair and metadata baseline.
    $compressionRoot = Join-Path $root 'compression-failure'
    New-Item -ItemType Directory -Force -Path $compressionRoot | Out-Null
    New-PackageFixture $compressionRoot
    $baseBuildId = Get-PackageTestBuildId -Module 'WinDev-Base'
    $baseModule = Join-Path $compressionRoot "Build-Output\Staging\WinDev-Base-$baseBuildId\WinDev-Base"
    [System.IO.File]::WriteAllText((Join-Path $baseModule 'changed.txt'), 'force-rebuild')
    $oldIso = Join-Path $compressionRoot 'WinDev-Base.iso'
    $oldZst = "$oldIso.zst"
    $oldManifest = Join-Path $compressionRoot '.win-dev-manifests\WinDev-Base.json'
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $oldManifest) | Out-Null
    [System.IO.File]::WriteAllText($oldIso, 'old-iso-preserve')
    [System.IO.File]::WriteAllText($oldZst, 'old-zst-preserve')
    [System.IO.File]::WriteAllText($oldManifest, 'old-metadata-preserve')
    $isoHash = Get-FileSha256 $oldIso
    $zstHash = Get-FileSha256 $oldZst
    $manifestHash = Get-FileSha256 $oldManifest
    $partialCompress = {
        param($Source, $Destination, $Module)
        [System.IO.File]::WriteAllText($Destination, 'partial-zst')
        if ($Module -ceq 'WinDev-Base') { throw 'Injected compressor failure' }
        [System.IO.File]::WriteAllText($Destination, 'MOCK-ZST')
    }
    $compressionResult = Invoke-WinDevPackaging -Root $compressionRoot `
        -CreateIsoOperation $createMock `
        -CompressOperation $partialCompress `
        -VerifyOperation $verifyMock
    Assert-True (-not $compressionResult.Succeeded) 'Injected compression failure must be reported.'
    Assert-True ((Get-FileSha256 $oldIso) -ceq $isoHash) 'Old ISO must remain unchanged after compression failure.'
    Assert-True ((Get-FileSha256 $oldZst) -ceq $zstHash) 'Old ZST must remain unchanged after compression failure.'
    Assert-True ((Get-FileSha256 $oldManifest) -ceq $manifestHash) 'Old metadata baseline must remain unchanged after compression failure.'
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $compressionRoot 'WinDev-Base.building.iso'))) 'Failed temporary ISO must be cleaned.'
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $compressionRoot 'WinDev-Base.building.iso.zst'))) 'Failed temporary ZST must be cleaned.'

    # 5. Failure while publishing the second archive must restore the original pair.
    $publishRoot = Join-Path $root 'publish-failure'
    New-Item -ItemType Directory -Force -Path $publishRoot | Out-Null
    New-PackageFixture $publishRoot
    $baseBuildId2 = Get-PackageTestBuildId -Module 'WinDev-Base'
    $baseModule2 = Join-Path $publishRoot "Build-Output\Staging\WinDev-Base-$baseBuildId2\WinDev-Base"
    [System.IO.File]::WriteAllText((Join-Path $baseModule2 'changed.txt'), 'force-rebuild')
    $oldIso2 = Join-Path $publishRoot 'WinDev-Base.iso'
    $oldZst2 = "$oldIso2.zst"
    $oldManifest2 = Join-Path $publishRoot '.win-dev-manifests\WinDev-Base.json'
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $oldManifest2) | Out-Null
    [System.IO.File]::WriteAllText($oldIso2, 'old-iso-preserve-2')
    [System.IO.File]::WriteAllText($oldZst2, 'old-zst-preserve-2')
    [System.IO.File]::WriteAllText($oldManifest2, 'old-metadata-preserve-2')
    $isoHash2 = Get-FileSha256 $oldIso2
    $zstHash2 = Get-FileSha256 $oldZst2
    $manifestHash2 = Get-FileSha256 $oldManifest2
    $failSecondArchiveMove = {
        param($Source, $Destination)
        if ($Source -like '*.building.iso.zst' -and $Destination -like '*WinDev-Base.iso.zst') {
            throw 'Injected second archive publication failure'
        }
        Microsoft.PowerShell.Management\Move-Item -LiteralPath $Source -Destination $Destination -Force -ErrorAction Stop
    }.GetNewClosure()
    $publishResult = Invoke-WinDevPackaging -Root $publishRoot `
        -CreateIsoOperation $createMock `
        -CompressOperation $compressMock `
        -VerifyOperation $verifyMock `
        -MoveOperation $failSecondArchiveMove
    Assert-True (-not $publishResult.Succeeded) 'Injected second archive publication failure must be reported.'
    Assert-True ((Get-FileSha256 $oldIso2) -ceq $isoHash2) 'Old ISO must be restored after second archive publication failure.'
    Assert-True ((Get-FileSha256 $oldZst2) -ceq $zstHash2) 'Old ZST must remain unchanged after second archive publication failure.'
    Assert-True ((Get-FileSha256 $oldManifest2) -ceq $manifestHash2) 'Old metadata baseline must remain unchanged after archive publication failure.'
    Assert-True (@(Get-ChildItem -LiteralPath $publishRoot -Force -File | Where-Object { $_.Name -match '\.(tmp|bak)$' }).Count -eq 0) 'Successful archive rollback must clean temporary and backup files.'


    # 6. Existing ISO destination directory must be rejected.
    $directoryTestRoot = Join-Path $root 'destination-directory-tests'
    New-Item -ItemType Directory -Force -Path $directoryTestRoot | Out-Null

    $isoDirectoryCase = Join-Path $directoryTestRoot 'iso-directory'
    New-Item -ItemType Directory -Force -Path $isoDirectoryCase | Out-Null

    $tempIso = Join-Path $isoDirectoryCase 'source.iso'
    $tempZst = Join-Path $isoDirectoryCase 'source.iso.zst'
    $isoDestination = Join-Path $isoDirectoryCase 'WinDev-Base.iso'
    $zstDestination = Join-Path $isoDirectoryCase 'WinDev-Base.iso.zst'

    [System.IO.File]::WriteAllText($tempIso, 'temporary-iso')
    [System.IO.File]::WriteAllText($tempZst, 'temporary-zst')
    New-Item -ItemType Directory -Force -Path $isoDestination | Out-Null

    Assert-Throws {
        Publish-WinDevArchivePair `
            -TemporaryIso $tempIso `
            -TemporaryZst $tempZst `
            -IsoDestination $isoDestination `
            -ZstDestination $zstDestination
    } 'ISO destination directory must be rejected.'

    Assert-True (Test-Path -LiteralPath $tempIso -PathType Leaf) 'Temporary ISO must remain untouched.'
    Assert-True (Test-Path -LiteralPath $tempZst -PathType Leaf) 'Temporary ZST must remain untouched.'

    # 7. Existing ZST destination directory must be rejected.
    $zstDirectoryCase = Join-Path $directoryTestRoot 'zst-directory'
    New-Item -ItemType Directory -Force -Path $zstDirectoryCase | Out-Null

    $tempIso = Join-Path $zstDirectoryCase 'source.iso'
    $tempZst = Join-Path $zstDirectoryCase 'source.iso.zst'
    $isoDestination = Join-Path $zstDirectoryCase 'WinDev-Base.iso'
    $zstDestination = Join-Path $zstDirectoryCase 'WinDev-Base.iso.zst'

    [System.IO.File]::WriteAllText($tempIso, 'temporary-iso')
    [System.IO.File]::WriteAllText($tempZst, 'temporary-zst')
    New-Item -ItemType Directory -Force -Path $zstDestination | Out-Null

    Assert-Throws {
        Publish-WinDevArchivePair `
            -TemporaryIso $tempIso `
            -TemporaryZst $tempZst `
            -IsoDestination $isoDestination `
            -ZstDestination $zstDestination
    } 'ZST destination directory must be rejected.'

    Assert-True (Test-Path -LiteralPath $tempIso -PathType Leaf) 'Temporary ISO must remain untouched.'
    Assert-True (Test-Path -LiteralPath $tempZst -PathType Leaf) 'Temporary ZST must remain untouched.'
    Write-Host 'WinDev packaging mocked integration tests passed.' -ForegroundColor Green
}
finally {
    Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
}
