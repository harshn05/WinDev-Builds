
$ErrorActionPreference = "Stop"

$RepoRoot = $PSScriptRoot
$Staging = Join-Path $RepoRoot "Build-Output\Staging"
$Deploy = Join-Path $RepoRoot "WinDev"

function Get-LatestBuild($Prefix, $Module) {
    $build = Get-ChildItem $Staging -Directory -Filter "$Prefix-*" |
        Where-Object {
            Test-Path (Join-Path $_.FullName $Module)
        } |
        Sort-Object Name -Descending |
        Select-Object -First 1

    if (-not $build) {
        throw "No valid staging build found for $Module"
    }

    return Join-Path $build.FullName $Module
}

function Set-Junction($Link, $Target) {
    if (Test-Path -LiteralPath $Link) {
        $item = Get-Item -LiteralPath $Link -Force

        if (-not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Refusing to replace a real directory: $Link"
        }

        cmd /c rmdir "`"$Link`""
        if ($LASTEXITCODE -ne 0) {
            throw "Could not remove old junction: $Link"
        }
    }

    cmd /c mklink /J "`"$Link`"" "`"$Target`""
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create junction: $Link"
    }
}

New-Item -ItemType Directory -Force $Deploy | Out-Null

$Base = Get-LatestBuild "WinDev-Base" "WinDev-Base"
$MSYS2 = Get-LatestBuild "WinDev-MSYS2" "WinDev-MSYS2"
$Python = Get-LatestBuild "WinDev-Python" "WinDev-Python"

Write-Host "`nSelected builds:"
Write-Host "Base  : $Base"
Write-Host "MSYS2 : $MSYS2"
Write-Host "Python: $Python"

Set-Junction (Join-Path $Deploy "WinDev-Base") $Base
Set-Junction (Join-Path $Deploy "WinDev-MSYS2") $MSYS2
Set-Junction (Join-Path $Deploy "WinDev-Python") $Python

$Launcher = Join-Path $RepoRoot "WinDev.exe"

if (Test-Path $Launcher) {
    Copy-Item $Launcher $Deploy -Force
}

Write-Host "`nWinDev deployment updated successfully!"
Write-Host "Location: $Deploy"
