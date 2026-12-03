# Shared lifecycle-aware ISO/ZST packaging implementation.
# Windows PowerShell 5.1 compatible. The entry-point script and tests both use
# this function so mocked operations exercise the real packaging path.

function Get-WinDevPackagingModuleNames {
    return @(
        'WinDev-Base',
        'WinDev-MSYS2',
        'WinDev-Python',
        'WinDev-ToolChains',
        'WinDev-DotNet'
    )
}

function Get-WinDevPackagingRequiredPaths {
    return @{
        'WinDev-Base' = @(
            '_Toolchains\loadenv_WinPython.cmd',
            '_Toolchains\loadenv_DotNet.cmd',
            '_Toolchains\login_MSYS2_UCRT64.bat',
            '_Toolchains\resolve_ToolChains.cmd'
        )
        'WinDev-MSYS2' = @('usr\bin\bash.exe')
        'WinDev-Python' = @('python\python.exe', 'scripts\env.bat')
        'WinDev-ToolChains' = @(
            'clang\bin\clang.exe',
            'clang\bin\clang-cl.exe',
            'clang\lib\libomp.lib',
            'mingw64\bin\gcc.exe',
            'mingw64\bin\g++.exe',
            'mingw64\mingwvars.bat',
            'msvc\setup_x64.bat',
            'msvc\Windows Kits\10\Include',
            'accept_license_for_msvc.txt',
            'Build-Manifest.json'
        )
        'WinDev-DotNet' = @(
            'dotnet.exe',
            'sdk',
            'host\fxr',
            'NuGet\Packages',
            'NuGet\PackageInventory.json',
            'Build-Manifest.json'
        )
    }
}

function Get-WinDevPackagingMetadata {
    param([Parameter(Mandatory = $true)][string]$Source)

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

function Publish-WinDevArchivePair {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string]$TemporaryIso,
        [Parameter(Mandatory = $true)][string]$TemporaryZst,
        [Parameter(Mandatory = $true)][string]$IsoDestination,
        [Parameter(Mandatory = $true)][string]$ZstDestination,
        [scriptblock]$MoveOperation = {
            param($Source, $Destination)
            Microsoft.PowerShell.Management\Move-Item -LiteralPath $Source -Destination $Destination -Force -ErrorAction Stop
        },
        [scriptblock]$CopyOperation = {
            param($Source, $Destination)
            Microsoft.PowerShell.Management\Copy-Item -LiteralPath $Source -Destination $Destination -Force -ErrorAction Stop
        },
        [scriptblock]$RemoveOperation = {
            param($Path)
            Microsoft.PowerShell.Management\Remove-Item -LiteralPath $Path -Force -ErrorAction Stop
        }
    )

    $directory = Split-Path -Parent $IsoDestination
    $token = [guid]::NewGuid().ToString('N')
    $isoBackup = Join-Path $directory ('.' + [IO.Path]::GetFileName($IsoDestination) + '.' + $token + '.bak')
    $zstBackup = Join-Path $directory ('.' + [IO.Path]::GetFileName($ZstDestination) + '.' + $token + '.bak')
    $isoExisted = Test-Path -LiteralPath $IsoDestination -PathType Leaf
    $zstExisted = Test-Path -LiteralPath $ZstDestination -PathType Leaf
    $rollbackErrors = New-Object System.Collections.Generic.List[string]
    $success = $false
	if (Test-Path -LiteralPath $IsoDestination -PathType Container) {
		throw "ISO destination exists as a directory: $IsoDestination"
	}

	if (Test-Path -LiteralPath $ZstDestination -PathType Container) {
		throw "ZST destination exists as a directory: $ZstDestination"
	}

    try {
        if ($isoExisted) { & $CopyOperation $IsoDestination $isoBackup }
        if ($zstExisted) { & $CopyOperation $ZstDestination $zstBackup }

        & $MoveOperation $TemporaryIso $IsoDestination
        & $MoveOperation $TemporaryZst $ZstDestination
        $success = $true
    }
    catch {
        $publishError = $_
        if ($isoExisted -and (Test-Path -LiteralPath $isoBackup -PathType Leaf)) {
            try { & $CopyOperation $isoBackup $IsoDestination }
            catch { $rollbackErrors.Add("ISO restore failed: $($_.Exception.Message)") }
        }
        elseif (-not $isoExisted -and (Test-Path -LiteralPath $IsoDestination -PathType Leaf)) {
            try { & $RemoveOperation $IsoDestination }
            catch { $rollbackErrors.Add("New ISO removal failed: $($_.Exception.Message)") }
        }

        if ($zstExisted -and (Test-Path -LiteralPath $zstBackup -PathType Leaf)) {
            try { & $CopyOperation $zstBackup $ZstDestination }
            catch { $rollbackErrors.Add("ZST restore failed: $($_.Exception.Message)") }
        }
        elseif (-not $zstExisted -and (Test-Path -LiteralPath $ZstDestination -PathType Leaf)) {
            try { & $RemoveOperation $ZstDestination }
            catch { $rollbackErrors.Add("New ZST removal failed: $($_.Exception.Message)") }
        }

        if ($rollbackErrors.Count -gt 0) {
            $recovery = @()
            if (Test-Path -LiteralPath $isoBackup -PathType Leaf) { $recovery += $isoBackup }
            if (Test-Path -LiteralPath $zstBackup -PathType Leaf) { $recovery += $zstBackup }
            throw ("Archive publication failed: {0}`nRollback was incomplete: {1}`nRecovery backups were retained: {2}" -f
                $publishError.Exception.Message, ($rollbackErrors -join '; '), ($recovery -join '; '))
        }
        throw $publishError
    }
    finally {
        if ($success -or $rollbackErrors.Count -eq 0) {
            foreach ($backup in @($isoBackup, $zstBackup)) {
                if (Test-Path -LiteralPath $backup -PathType Leaf) {
                    Remove-Item -LiteralPath $backup -Force -ErrorAction SilentlyContinue
                }
            }
        }
    }
}

function Invoke-WinDevPackaging {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [string]$OutputRoot,
        [string]$ManifestDir,
        [string]$OscdimgPath,
        [string]$ZstdPath,
        [scriptblock]$CreateIsoOperation,
        [scriptblock]$CompressOperation,
        [scriptblock]$VerifyOperation,
        [scriptblock]$MoveOperation = {
            param($Source, $Destination)
            Microsoft.PowerShell.Management\Move-Item -LiteralPath $Source -Destination $Destination -Force -ErrorAction Stop
        },
        [scriptblock]$CopyOperation = {
            param($Source, $Destination)
            Microsoft.PowerShell.Management\Copy-Item -LiteralPath $Source -Destination $Destination -Force -ErrorAction Stop
        },
        [scriptblock]$RemoveOperation = {
            param($Path)
            Microsoft.PowerShell.Management\Remove-Item -LiteralPath $Path -Force -ErrorAction Stop
        }
    )

    if ([string]::IsNullOrWhiteSpace($OutputRoot)) { $OutputRoot = Join-Path $Root 'Build-Output' }
    if ([string]::IsNullOrWhiteSpace($ManifestDir)) { $ManifestDir = Join-Path $Root '.win-dev-manifests' }
    if ([string]::IsNullOrWhiteSpace($OscdimgPath)) { $OscdimgPath = Join-Path $Root 'oscdimg.exe' }
    if ([string]::IsNullOrWhiteSpace($ZstdPath)) { $ZstdPath = Join-Path $Root 'zstd.exe' }

    if (-not (Test-Path -LiteralPath $OutputRoot -PathType Container)) {
        throw "Build output directory not found: $OutputRoot"
    }
    if (-not $CreateIsoOperation -and -not (Test-Path -LiteralPath $OscdimgPath -PathType Leaf)) {
        throw "oscdimg.exe not found: $OscdimgPath"
    }
    if ((-not $CompressOperation -or -not $VerifyOperation) -and
        -not (Test-Path -LiteralPath $ZstdPath -PathType Leaf)) {
        throw "zstd.exe not found: $ZstdPath"
    }

    # Full five-module preflight happens before creating the manifest directory,
    # calculating incremental states, creating temporary archives, or replacing outputs.
    $moduleNames = @(Get-WinDevPackagingModuleNames)
    $requiredPaths = Get-WinDevPackagingRequiredPaths
    $selected = @{}
    $selectionErrors = New-Object System.Collections.Generic.List[string]

    foreach ($name in $moduleNames) {
        try {
            $selected[$name] = Get-LatestValidWinDevBuild `
                -OutputRoot $OutputRoot `
                -Module $name `
                -RequiredRelativePaths $requiredPaths[$name]
        }
        catch {
            $selectionErrors.Add("$name : $($_.Exception.Message)")
        }
    }
    if ($selectionErrors.Count -gt 0) {
        throw ("Packaging preflight failed. No archive or metadata output was modified.`n" +
            ($selectionErrors -join "`n"))
    }

    New-Item -ItemType Directory -Force -Path $ManifestDir | Out-Null
    $failedModules = New-Object System.Collections.Generic.List[string]
    $rebuilt = 0
    $baselineCreated = 0

    foreach ($name in $moduleNames) {
        $source = $selected[$name].ModulePath
        $iso = Join-Path $Root "$name.iso"
        $zstFile = "$iso.zst"
        $manifest = Join-Path $ManifestDir "$name.json"
        $buildToken = [guid]::NewGuid().ToString('N')
		$tempIso = Join-Path $Root "$name.$buildToken.building.iso"
		$tempZst = Join-Path $Root "$name.$buildToken.building.iso.zst"

        try {
            $current = Get-WinDevPackagingMetadata -Source $source
            $hasManifest = Test-Path -LiteralPath $manifest -PathType Leaf
            $isoExists = Test-Path -LiteralPath $iso -PathType Leaf
            $zstExists = Test-Path -LiteralPath $zstFile -PathType Leaf

            if (-not $hasManifest -and $isoExists -and $zstExists) {
                # Preserve the established first-run behaviour for manually created pairs.
                Set-Content -LiteralPath $manifest -Value $current -Encoding UTF8
                $baselineCreated++
                continue
            }

            if ($hasManifest) {
                $previous = Get-Content -LiteralPath $manifest -Raw
                if ($current.Trim() -ceq $previous.Trim() -and $isoExists -and $zstExists) {
                    continue
                }
            }

            Remove-Item -LiteralPath $tempIso, $tempZst -Force -ErrorAction SilentlyContinue

            if ($CreateIsoOperation) {
                $null = & $CreateIsoOperation $source $tempIso $name
            }
            else {
                & $OscdimgPath '-m' '-u2' '-udfver102' "-l$name" $source $tempIso
                if ($LASTEXITCODE -ne 0) {
                    throw "oscdimg failed for $name (exit code $LASTEXITCODE)."
                }
            }
            if (-not (Test-Path -LiteralPath $tempIso -PathType Leaf)) {
                throw "ISO creation did not produce the expected file for $name."
            }

            if ($CompressOperation) {
                $null = & $CompressOperation $tempIso $tempZst $name
            }
            else {
                & $ZstdPath '-T0' '-3' '-f' $tempIso '-o' $tempZst
                if ($LASTEXITCODE -ne 0) {
                    throw "zstd compression failed for $name (exit code $LASTEXITCODE)."
                }
            }
            if (-not (Test-Path -LiteralPath $tempZst -PathType Leaf)) {
                throw "Zstandard compression did not produce the expected file for $name."
            }

            if ($VerifyOperation) {
                $verified = & $VerifyOperation $tempZst $name
                if (-not $verified) { throw "Zstandard integrity test failed for $name." }
            }
            else {
                & $ZstdPath '-t' $tempZst
                if ($LASTEXITCODE -ne 0) { throw "Zstandard integrity test failed for $name." }
            }

            Publish-WinDevArchivePair `
                -TemporaryIso $tempIso `
                -TemporaryZst $tempZst `
                -IsoDestination $iso `
                -ZstDestination $zstFile `
                -MoveOperation $MoveOperation `
                -CopyOperation $CopyOperation `
                -RemoveOperation $RemoveOperation

            # Update the metadata baseline only after both output files are published.
            Set-Content -LiteralPath $manifest -Value $current -Encoding UTF8
            $rebuilt++
        }
        catch {
            $failedModules.Add("$name : $($_.Exception.Message)")
        }
        finally {
            foreach ($temporary in @($tempIso, $tempZst)) {
                if (Test-Path -LiteralPath $temporary -PathType Leaf) {
                    Remove-Item -LiteralPath $temporary -Force -ErrorAction SilentlyContinue
                }
            }
        }
    }

    return [pscustomobject]@{
        Succeeded = ($failedModules.Count -eq 0)
        Rebuilt = $rebuilt
        BaselinesCreated = $baselineCreated
        FailedModules = @($failedModules.ToArray())
        SelectedBuilds = $selected
    }
}
