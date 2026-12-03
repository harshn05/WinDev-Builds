$ErrorActionPreference = 'Stop'

# WinDev incremental folder -> ISO -> ZST packager.
# Detects changes using file metadata (path, size, last-write time), not content hashes.
# First run creates a baseline and assumes existing ISO/ZST files are current.

$Root = $PSScriptRoot
$RepoRoot = Split-Path -Parent $Root
$StagingRoot = Join-Path $RepoRoot 'Build-Output\Staging'
$Oscdimg = if ($env:WINDEV_OSCDIMG -and (Test-Path -LiteralPath $env:WINDEV_OSCDIMG -PathType Leaf)) {
    $env:WINDEV_OSCDIMG
} else {
    Join-Path $Root 'oscdimg.exe'
}
$Zstd = if ($env:WINDEV_ZSTD -and (Test-Path -LiteralPath $env:WINDEV_ZSTD -PathType Leaf)) {
    $env:WINDEV_ZSTD
} else {
    Join-Path $Root 'zstd.exe'
}
$ManifestDir = Join-Path $Root '.win-dev-manifests'
$ReleaseDir = Join-Path $Root 'release'
$LauncherSource = Join-Path $RepoRoot 'WinDevLauncherBuilder\WinDev.exe'
$LauncherDestination = Join-Path $ReleaseDir 'WinDev.exe'
$ChecksumFile = Join-Path $ReleaseDir 'checksum.txt'

function Get-LatestStagedModule {
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][string]$StagingDirectory
    )

    if (-not (Test-Path -LiteralPath $StagingDirectory -PathType Container)) {
        return $null
    }

    $matches = @(
        Get-ChildItem -LiteralPath $StagingDirectory -Directory -Filter "$Name-*" |
        Sort-Object -Property Name -Descending
    )

    if ($matches.Count -eq 0) { return $null }
    return $matches[0].FullName
}
 
$Modules = @(
    [pscustomobject]@{ Name = 'WinDev-Base';       Label = 'WinDev-Base' },
    [pscustomobject]@{ Name = 'WinDev-MSYS2';      Label = 'WinDev-MSYS2' },
    [pscustomobject]@{ Name = 'WinDev-Python';     Label = 'WinDev-Python' },
    [pscustomobject]@{ Name = 'WinDev-ToolChains'; Label = 'WinDev-ToolChains' },
    [pscustomobject]@{ Name = 'WinDev-DotNet';     Label = 'WinDev-DotNet' }
)

function Get-MetadataManifest {
    param([Parameter(Mandatory)][string]$Source)
    $base = (Get-Item -LiteralPath $Source).FullName.TrimEnd('\') + '\'
    $entries = @(
        Get-ChildItem -LiteralPath $Source -Force -File -Recurse |
        ForEach-Object {
            [pscustomobject]@{
                Path = $_.FullName.Substring($base.Length)
                Size = $_.Length
                LastWriteUtcTicks = $_.LastWriteTimeUtc.Ticks
            }
        } |
        Sort-Object -Property Path
    )
    return ConvertTo-Json -InputObject $entries -Depth 3 -Compress
}

function Test-Zstd {
    param([Parameter(Mandatory)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    & $Zstd -t $Path
    return ($LASTEXITCODE -eq 0)
}

if (-not (Test-Path -LiteralPath $Oscdimg -PathType Leaf)) { throw "oscdimg.exe not found: $Oscdimg`nPlace oscdimg.exe beside this script or update `$Oscdimg to its full path." }
if (-not (Test-Path -LiteralPath $Zstd -PathType Leaf)) { throw "zstd.exe not found: $Zstd" }
New-Item -ItemType Directory -Force -Path $ManifestDir | Out-Null
New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null

if (-not (Test-Path -LiteralPath $LauncherSource -PathType Leaf)) {
    throw "WinDev launcher not found: $LauncherSource"
}

Write-Host ''
Write-Host '==================================================' -ForegroundColor Cyan
Write-Host '       WinDev Incremental ISO + ZST Packager' -ForegroundColor Cyan
Write-Host '==================================================' -ForegroundColor Cyan
Write-Host "Root: $Root"
Write-Host 'Change detection: file metadata (no content hashing)'
Write-Host ''

$failed = $false
$baselineCreated = $false
$rebuilt = 0

if (-not (Test-Path -LiteralPath $StagingRoot -PathType Container)) {
    throw "Staging directory not found: $StagingRoot"
}

$BaseBuild = Get-LatestStagedModule -Name 'WinDev-Base' -StagingDirectory $StagingRoot
if (-not $BaseBuild) {
    throw "Required module WinDev-Base was not found in staging: $StagingRoot"
}

# A staging entry is a build wrapper. Package only its module payload directory,
# not wrapper-level files such as Build-Status.json.
$BaseSource = Join-Path $BaseBuild 'WinDev-Base'
if (-not (Test-Path -LiteralPath $BaseSource -PathType Container)) {
    throw "Required WinDev-Base payload folder not found: $BaseSource"
}

Write-Host "Staging: $StagingRoot"
Write-Host "Required entry point: $BaseSource"
Write-Host 'ISO contents: module payload only (staging metadata is excluded).'
Write-Host 'Other modules are optional; missing modules will be skipped.'
Write-Host ''

foreach ($module in $Modules) {
    $name = $module.Name
    $stagedBuild = Get-LatestStagedModule -Name $name -StagingDirectory $StagingRoot
    $source = if ($stagedBuild) { Join-Path $stagedBuild $name } else { $null }
    $iso = Join-Path $ReleaseDir "$name.iso"
    $zstFile = "$iso.zst"
    $manifest = Join-Path $ManifestDir "$name.json"
    $tempIso = Join-Path $ReleaseDir "$name.building.iso"
    $tempZst = Join-Path $ReleaseDir "$name.building.iso.zst"

    Write-Host ''
    Write-Host '--------------------------------------------------' -ForegroundColor Cyan
    Write-Host "Module: $name" -ForegroundColor Cyan
    Write-Host '--------------------------------------------------' -ForegroundColor Cyan

    try {
        if (-not $stagedBuild) {
            Write-Host "SKIPPED: $name has no staged build." -ForegroundColor Yellow
            Remove-Item -LiteralPath $iso, $zstFile -Force -ErrorAction SilentlyContinue
            Remove-Item -LiteralPath $manifest -Force -ErrorAction SilentlyContinue
            continue
        }

        if (-not (Test-Path -LiteralPath $source -PathType Container)) {
            if ($name -eq 'WinDev-Base') {
                throw "Required WinDev-Base payload folder not found: $source"
            }
            Write-Host "SKIPPED: $name payload folder is missing from its staged build: $source" -ForegroundColor Yellow
            Remove-Item -LiteralPath $iso, $zstFile -Force -ErrorAction SilentlyContinue
            Remove-Item -LiteralPath $manifest -Force -ErrorAction SilentlyContinue
            continue
        }

        Write-Host "Source: $source"
        Write-Host 'Scanning file metadata...'
        $current = Get-MetadataManifest -Source $source
        $hasManifest = Test-Path -LiteralPath $manifest -PathType Leaf
        $isoExists = Test-Path -LiteralPath $iso -PathType Leaf
        $zstExists = Test-Path -LiteralPath $zstFile -PathType Leaf

        if (-not $hasManifest -and $isoExists -and $zstExists) {
            Set-Content -LiteralPath $manifest -Value $current -Encoding UTF8
            Write-Host 'BASELINE CREATED: existing ISO/ZST retained (assumed current).' -ForegroundColor Yellow
            $baselineCreated = $true
            continue
        }

        if ($hasManifest) {
            $previous = Get-Content -LiteralPath $manifest -Raw
            if ($current.Trim() -ceq $previous.Trim() -and $isoExists -and $zstExists) {
                Write-Host 'UNCHANGED: ISO and ZST exist; skipping.' -ForegroundColor Green
                continue
            }
            if ($current.Trim() -ceq $previous.Trim()) {
                Write-Host 'Source unchanged, but ISO/ZST output is missing; rebuilding.' -ForegroundColor Yellow
            } else {
                Write-Host 'CHANGES DETECTED: rebuilding this module.' -ForegroundColor Yellow
            }
        } else {
            Write-Host 'No baseline and no complete output pair; building module.' -ForegroundColor Yellow
        }

        Remove-Item -LiteralPath $tempIso, $tempZst -Force -ErrorAction SilentlyContinue

        Write-Host '[1/3] Creating temporary ISO...'
        & $Oscdimg '-m' '-u2' '-udfver102' "-l$($module.Label)" $source $tempIso
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $tempIso -PathType Leaf)) {
            throw "oscdimg failed for $name (exit code $LASTEXITCODE)."
        }

        Write-Host '[2/3] Compressing ISO with Zstandard level 3...'
        & $Zstd '-T0' '-3' '-f' $tempIso '-o' $tempZst
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $tempZst -PathType Leaf)) {
            throw "zstd compression failed for $name (exit code $LASTEXITCODE)."
        }

        Write-Host '[3/3] Verifying compressed archive...'
        if (-not (Test-Zstd -Path $tempZst)) { throw "Zstandard integrity test failed for $name." }

        Move-Item -LiteralPath $tempIso -Destination $iso -Force
        Move-Item -LiteralPath $tempZst -Destination $zstFile -Force
        Set-Content -LiteralPath $manifest -Value $current -Encoding UTF8

        $rebuilt++
        $isoSize = (Get-Item -LiteralPath $iso).Length
        $zstSize = (Get-Item -LiteralPath $zstFile).Length
        $saved = if ($isoSize -gt 0) { [math]::Round((1 - $zstSize / $isoSize) * 100, 1) } else { 0 }
        Write-Host "SUCCESS: $name" -ForegroundColor Green
        Write-Host "ISO: $([math]::Round($isoSize / 1GB, 2)) GiB | ZST: $([math]::Round($zstSize / 1GB, 2)) GiB | Reduction: $saved%"
    }
    catch {
        $failed = $true
        Write-Host "FAILED: $name" -ForegroundColor Red
        Write-Host $_.Exception.Message -ForegroundColor Red
        Remove-Item -LiteralPath $tempIso, $tempZst -Force -ErrorAction SilentlyContinue
    }
}

# Always refresh the launcher in the release directory, including when all
# module archives were unchanged.
Write-Host ''
Write-Host 'Copying WinDev launcher...'
Copy-Item -LiteralPath $LauncherSource -Destination $LauncherDestination -Force

# Generate SHA-256 checksums for the launcher and every ISO/ZST file in release/.
# Missing optional modules are intentionally omitted from this inventory.
Write-Host 'Generating SHA-256 checksums...'
$releaseFiles = @(
    Get-ChildItem -LiteralPath $ReleaseDir -File |
    Where-Object {
        $_.Name -match '^(WinDev\.exe|WinDev-(Base|MSYS2|Python|ToolChains|DotNet)\.iso(\.zst)?)$'
    } |
    Sort-Object -Property Name
)

$moduleIsoFiles = @(
    $releaseFiles | Where-Object { $_.Name -match '^WinDev-.*\.iso(\.zst)?$' }
)
if ($moduleIsoFiles.Count -eq 0) {
    throw "No module ISO/ZST files were found in release directory: $ReleaseDir"
}

$checksumLines = [System.Collections.Generic.List[string]]::new()
foreach ($file in $releaseFiles) {
    $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    $checksumLines.Add("$hash  $($file.Name)")
    Write-Host "SHA256: $($file.Name)"
}
[System.IO.File]::WriteAllLines($ChecksumFile, $checksumLines, [System.Text.Encoding]::ASCII)
Write-Host "Checksum file: $ChecksumFile"
Write-Host "Launcher: $LauncherDestination"

Write-Host ''
Write-Host '==================================================' -ForegroundColor Cyan
if ($failed) { Write-Host 'COMPLETED WITH ERRORS' -ForegroundColor Red; exit 1 }
if ($rebuilt -eq 0 -and $baselineCreated) {
    Write-Host 'BASELINE INITIALIZED. No rebuild performed.' -ForegroundColor Yellow
    Write-Host 'Next run will rebuild only modules whose metadata changes.'
} elseif ($rebuilt -eq 0) {
    Write-Host 'NO MODULES REQUIRED A REBUILD.' -ForegroundColor Green
} else {
    Write-Host "SUCCESS. Rebuilt $rebuilt module(s)." -ForegroundColor Green
}
exit 0
