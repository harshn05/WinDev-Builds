$ErrorActionPreference = 'Stop'

$RepoRoot = $PSScriptRoot
$OutputRoot = Join-Path $RepoRoot 'Build-Output'
$Deploy = Join-Path $RepoRoot 'WinDev'
$ModuleConfig = Join-Path $Deploy 'WinDev-Modules.cmd'

. (Join-Path $PSScriptRoot 'Deploy-Lifecycle.ps1')
# Publication helper is embedded below so isolated test fixtures remain self-contained.
# Best-effort transactional publication of the two deployment artifacts.
# A filesystem cannot atomically replace two independent files as one operation.
# This helper publishes them in order and restores the previous state on failure.
function Invoke-WinDevDeploymentPublication {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory=$true)][string]$LauncherSource,
        [Parameter(Mandatory=$true)][string]$LauncherDestination,
        [Parameter(Mandatory=$true)][string]$ConfigContent,
        [Parameter(Mandatory=$true)][string]$ConfigDestination,
        [scriptblock]$MoveOperation = { param($Source,$Destination) Microsoft.PowerShell.Management\Move-Item -LiteralPath $Source -Destination $Destination -Force -ErrorAction Stop },
        [scriptblock]$CopyOperation = { param($Source,$Destination) Microsoft.PowerShell.Management\Copy-Item -LiteralPath $Source -Destination $Destination -Force -ErrorAction Stop },
        [scriptblock]$RemoveOperation = { param($Path) Microsoft.PowerShell.Management\Remove-Item -LiteralPath $Path -Force -ErrorAction Stop }
    )

    foreach ($target in @(@{Path=$LauncherDestination;Label='launcher'},@{Path=$ConfigDestination;Label='module configuration'})) {
        if (Test-Path -LiteralPath $target.Path) {
            $item = Get-Item -LiteralPath $target.Path -Force
            if ($item.PSIsContainer) { throw "Deployment $($target.Label) destination is a directory, not a file: $($target.Path)" }
        }
    }
    if (-not (Test-Path -LiteralPath $LauncherSource -PathType Leaf)) { throw "Launcher source not found: $LauncherSource" }

    $deployDirectory = Split-Path -Parent $LauncherDestination
    $configDirectory = Split-Path -Parent $ConfigDestination
    if (-not (Test-Path -LiteralPath $deployDirectory -PathType Container)) { New-Item -ItemType Directory -Force -Path $deployDirectory | Out-Null }
    if (-not (Test-Path -LiteralPath $configDirectory -PathType Container)) { New-Item -ItemType Directory -Force -Path $configDirectory | Out-Null }

    $token = [guid]::NewGuid().ToString('N')
    $launcherTemp = Join-Path $deployDirectory ('.WinDev.exe.' + $token + '.tmp')
    $configTemp = Join-Path $configDirectory ('.WinDev-Modules.cmd.' + $token + '.tmp')
    $launcherBackup = Join-Path $deployDirectory ('.WinDev.exe.' + $token + '.bak')
    $configBackup = Join-Path $configDirectory ('.WinDev-Modules.cmd.' + $token + '.bak')
    $launcherExisted = Test-Path -LiteralPath $LauncherDestination -PathType Leaf
    $configExisted = Test-Path -LiteralPath $ConfigDestination -PathType Leaf
    $rollbackErrors = New-Object System.Collections.Generic.List[string]
    $publishedLauncher = $false
    $publishedConfig = $false
    $success = $false

    try {
        & $CopyOperation $LauncherSource $launcherTemp
        $utf8 = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($configTemp,$ConfigContent,$utf8)
        if ($launcherExisted) { & $CopyOperation $LauncherDestination $launcherBackup }
        if ($configExisted) { & $CopyOperation $ConfigDestination $configBackup }

        & $MoveOperation $launcherTemp $LauncherDestination
        $publishedLauncher = $true
        & $MoveOperation $configTemp $ConfigDestination
        $publishedConfig = $true
        $success = $true
    }
    catch {
        $publicationError = $_
        if ($configExisted -and (Test-Path -LiteralPath $configBackup -PathType Leaf)) {
            try { & $CopyOperation $configBackup $ConfigDestination } catch { $rollbackErrors.Add("Config restore failed: $($_.Exception.Message)") }
        }
        elseif (-not $configExisted -and (Test-Path -LiteralPath $ConfigDestination -PathType Leaf)) {
            try { & $RemoveOperation $ConfigDestination } catch { $rollbackErrors.Add("New config removal failed: $($_.Exception.Message)") }
        }
        if ($launcherExisted -and (Test-Path -LiteralPath $launcherBackup -PathType Leaf)) {
            try { & $CopyOperation $launcherBackup $LauncherDestination } catch { $rollbackErrors.Add("Launcher restore failed: $($_.Exception.Message)") }
        }
        elseif (-not $launcherExisted -and (Test-Path -LiteralPath $LauncherDestination -PathType Leaf)) {
            try { & $RemoveOperation $LauncherDestination } catch { $rollbackErrors.Add("New launcher removal failed: $($_.Exception.Message)") }
        }
        if ($rollbackErrors.Count -gt 0) {
            $backupInfo = @()
            if (Test-Path -LiteralPath $launcherBackup -PathType Leaf) { $backupInfo += $launcherBackup }
            if (Test-Path -LiteralPath $configBackup -PathType Leaf) { $backupInfo += $configBackup }
            throw ("Deployment publication failed: {0}`nRollback was incomplete: {1}`nRecovery backups were retained: {2}" -f $publicationError.Exception.Message,($rollbackErrors -join '; '),($backupInfo -join '; '))
        }
        throw $publicationError
    }
    finally {
        foreach ($temporary in @($launcherTemp,$configTemp)) {
            if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary -Force -ErrorAction SilentlyContinue }
        }
        # Backups are disposable only after success or a fully successful rollback.
        if ($success -or $rollbackErrors.Count -eq 0) {
            foreach ($backup in @($launcherBackup,$configBackup)) {
                if (Test-Path -LiteralPath $backup) { Remove-Item -LiteralPath $backup -Force -ErrorAction SilentlyContinue }
            }
        }
    }
}


function New-ModuleConfigContent(
    [string]$Base,
    [string]$MSYS2,
    [string]$Python,
    [string]$ToolChains,
    [string]$DotNet
) {
    foreach ($path in @($Base, $MSYS2, $Python, $ToolChains, $DotNet)) {
        if ($path.Contains('%') -or $path.Contains('"') -or $path.Contains('!') -or $path.Contains([char]13) -or $path.Contains([char]10)) {
            throw "Module path contains a CMD-sensitive character (%, !, quote, or newline): $path"
        }
    }

    $lines = @(
        '@echo off',
        'rem Generated by Deploy.PS1. Paths point directly to staged modules.',
        'rem This file intentionally creates no copies, junctions, or symbolic links.',
        ('set "WINDEV_MODULE_BASE_DIR={0}"' -f $Base),
        ('set "WINDEV_MODULE_MSYS2_DIR={0}"' -f $MSYS2),
        ('set "WINDEV_MODULE_PYTHON_DIR={0}"' -f $Python),
        ('set "WINDEV_MODULE_TOOLCHAINS_DIR={0}"' -f $ToolChains),
        ('set "WINDEV_MODULE_DOTNET_DIR={0}"' -f $DotNet)
    )
    return (($lines -join "`r`n") + "`r`n")
}

if (-not (Test-Path -LiteralPath $OutputRoot -PathType Container)) {
    throw "Build output directory not found: $OutputRoot"
}

$LauncherSource = Join-Path $RepoRoot 'WinDevLauncherBuilder\WinDev.exe'
if (-not (Test-Path -LiteralPath $LauncherSource -PathType Leaf)) {
    throw "WinDev launcher not found: $LauncherSource. Rebuild it using WinDevLauncherBuilder\build-msvc.cmd."
}

# Discover and validate every module before touching the deployment directory.
$BaseBuild = Get-LatestValidWinDevBuild -OutputRoot $OutputRoot -Module 'WinDev-Base' -RequiredRelativePaths @(
    '_Toolchains\loadenv_WinPython.cmd', '_Toolchains\loadenv_DotNet.cmd',
    '_Toolchains\login_MSYS2_UCRT64.bat', '_Toolchains\resolve_ToolChains.cmd'
)
$MSYS2Build = Get-LatestValidWinDevBuild -OutputRoot $OutputRoot -Module 'WinDev-MSYS2' -RequiredRelativePaths @('usr\bin\bash.exe')
$PythonBuild = Get-LatestValidWinDevBuild -OutputRoot $OutputRoot -Module 'WinDev-Python' -RequiredRelativePaths @('python\python.exe', 'scripts\env.bat')
$ToolChainsBuild = Get-LatestValidWinDevBuild -OutputRoot $OutputRoot -Module 'WinDev-ToolChains' -RequiredRelativePaths @(
    'clang\bin\clang.exe', 'clang\bin\clang-cl.exe', 'clang\lib\libomp.lib',
    'mingw64\bin\gcc.exe', 'mingw64\bin\g++.exe', 'mingw64\mingwvars.bat',
    'msvc\setup_x64.bat', 'msvc\Windows Kits\10\Include',
    'accept_license_for_msvc.txt', 'Build-Manifest.json'
)
$DotNetBuild = Get-LatestValidWinDevBuild -OutputRoot $OutputRoot -Module 'WinDev-DotNet' -RequiredRelativePaths @(
    'dotnet.exe', 'sdk', 'host\fxr', 'NuGet\Packages',
    'NuGet\PackageInventory.json', 'Build-Manifest.json'
)

$Base = $BaseBuild.ModulePath
$MSYS2 = $MSYS2Build.ModulePath
$Python = $PythonBuild.ModulePath
$ToolChains = $ToolChainsBuild.ModulePath
$DotNet = $DotNetBuild.ModulePath
$configContent = New-ModuleConfigContent -Base $Base -MSYS2 $MSYS2 -Python $Python -ToolChains $ToolChains -DotNet $DotNet

Invoke-WinDevDeploymentPublication `
    -LauncherSource $LauncherSource `
    -LauncherDestination (Join-Path $Deploy 'WinDev.exe') `
    -ConfigContent $configContent `
    -ConfigDestination $ModuleConfig

Write-Host "`nPath-based WinDev deployment updated successfully!" -ForegroundColor Green
Write-Host "Location     : $Deploy"
Write-Host "Launcher     : $(Join-Path $Deploy 'WinDev.exe')"
Write-Host "Module config: $ModuleConfig"
Write-Host 'All five modules are lifecycle-validated and referenced directly from staging.'
Write-Host 'Invalid newest builds are skipped in favour of the newest older valid build.'
Write-Host 'No module copies or junctions were created; existing module directories were left untouched.'
