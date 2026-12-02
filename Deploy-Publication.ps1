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
