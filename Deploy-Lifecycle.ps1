# Shared lifecycle validation and staging discovery for Deploy.PS1.
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.

$script:WinDevLifecycleSchemaVersion = 1

function Read-WinDevJson {
    param([Parameter(Mandatory = $true)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "Required JSON file not found: $Path"
    }
    try {
        return (Get-Content -LiteralPath $Path -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop)
    }
    catch {
        throw "Invalid JSON in '$Path': $($_.Exception.Message)"
    }
}

function Test-WinDevBuildId {
    param(
        [AllowNull()][string]$BuildId,
        [Parameter(Mandatory = $true)][string]$Module
    )
    if ([string]::IsNullOrWhiteSpace($BuildId)) { return $false }

    # Use explicit branches rather than a switch scriptblock clause. This keeps
    # the module-specific validation unambiguous in Windows PowerShell 5.1.
    if ($Module -in @('WinDev-Base','WinDev-Python','WinDev-ToolChains')) {
        return ($BuildId -cmatch '^[0-9]{8}-[0-9]{6}-[0-9]{6}$')
    }
    elseif ($Module -ceq 'WinDev-MSYS2') {
        return ($BuildId -cmatch '^[0-9]{8}-[0-9]{6}(?:-[0-9]{2})?$')
    }
    elseif ($Module -ceq 'WinDev-DotNet') {
        return ($BuildId -cmatch '^[0-9]{8}-[0-9]{6}(?:-[0-9]+)?$')
    }
    return $false
}

function Get-WinDevBuildIdSortValues {
    param(
        [Parameter(Mandatory = $true)][string]$BuildId,
        [Parameter(Mandatory = $true)][string]$Module
    )
    if (-not (Test-WinDevBuildId -BuildId $BuildId -Module $Module)) {
        throw "Invalid build_id '$BuildId' for module '$Module'."
    }

    $base = $BuildId.Substring(0, 15)
    $timestamp = [DateTime]::ParseExact(
        $base,
        'yyyyMMdd-HHmmss',
        [Globalization.CultureInfo]::InvariantCulture,
        [Globalization.DateTimeStyles]::AssumeUniversal
    )
    $fraction = [long]0
    $collision = [long]0
    if ($BuildId.Length -gt 15) {
        $suffix = $BuildId.Substring(16)
        if ($Module -in @('WinDev-Base','WinDev-Python','WinDev-ToolChains')) {
            $fraction = [long]$suffix
        }
        else {
            $collision = [long]$suffix
        }
    }

    return [pscustomobject]@{
        TimestampTicks = $timestamp.Ticks
        Fraction = $fraction
        Collision = $collision
    }
}

function Test-WinDevUtcTimestamp {
    param([AllowNull()][string]$Value)
    if ([string]::IsNullOrWhiteSpace($Value)) { return $false }
    if ($Value -cnotmatch '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$') { return $false }
    try {
        $parsed = [DateTime]::ParseExact(
            $Value,
            "yyyy-MM-dd'T'HH:mm:ss'Z'",
            [Globalization.CultureInfo]::InvariantCulture,
            ([Globalization.DateTimeStyles]::AssumeUniversal -bor [Globalization.DateTimeStyles]::AdjustToUniversal)
        )
        return ($parsed.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", [Globalization.CultureInfo]::InvariantCulture) -ceq $Value)
    }
    catch { return $false }
}

function Test-WinDevRelativePath {
    param(
        [AllowNull()][string]$Actual,
        [Parameter(Mandatory = $true)][string]$Expected
    )
    if ([string]::IsNullOrWhiteSpace($Actual)) { return $false }
    if ([System.IO.Path]::IsPathRooted($Actual)) { return $false }
    if ($Actual.StartsWith('/') -or $Actual.StartsWith('\')) { return $false }
    if ($Actual.Contains(':') -or $Actual.Contains([char]0)) { return $false }
    if ($Actual -match '(^|[\\/])\.{1,2}([\\/]|$)' -or $Actual -match '[\\/]{2,}') { return $false }
    $normalized = $Actual.Replace('/', '\')
    return [string]::Equals($normalized, $Expected.Replace('/', '\'), [StringComparison]::OrdinalIgnoreCase)
}

function Test-WinDevBuildCandidate {
    param(
        [Parameter(Mandatory = $true)][System.IO.DirectoryInfo]$Directory,
        [Parameter(Mandatory = $true)][string]$Module,
        [Parameter(Mandatory = $true)][string]$OutputRoot,
        [string[]]$RequiredRelativePaths = @()
    )

    $moduleRoot = Join-Path $Directory.FullName $Module
    $markerPath = Join-Path $Directory.FullName 'Build-Status.json'
    $manifestPath = Join-Path $moduleRoot 'Build-Manifest.json'
    $historyPath = Join-Path (Join-Path $OutputRoot 'Build-Status') ($Directory.Name + '.json')

    try {
        if (-not (Test-Path -LiteralPath $moduleRoot -PathType Container)) { throw "Missing module directory: $moduleRoot" }
        $marker = Read-WinDevJson -Path $markerPath
        $history = Read-WinDevJson -Path $historyPath
        $manifest = Read-WinDevJson -Path $manifestPath

        $buildId = [string]$marker.build_id
        if (-not (Test-WinDevBuildId -BuildId $buildId -Module $Module)) { throw "Build status build_id is invalid for $Module." }
        if ($Directory.Name -cne ($Module + '-' + $buildId)) { throw 'Staging directory name does not match module/build_id.' }

        foreach ($record in @($marker, $history)) {
            if ($null -eq $record -or [int]$record.schema_version -ne $script:WinDevLifecycleSchemaVersion) { throw 'Unsupported or missing status schema_version.' }
            if ([string]$record.module -cne $Module) { throw 'Build status module identity mismatch.' }
            if ([string]$record.build_id -cne $buildId) { throw 'Build status build_id mismatch.' }
            if ([string]$record.status -cne 'completed') { throw "Build status is '$($record.status)', not completed." }
            if ($null -eq $record.validation -or [string]$record.validation.status -cne 'passed') { throw 'Build validation has not passed.' }
            if (-not (Test-WinDevUtcTimestamp ([string]$record.started_at_utc))) { throw 'Build status started_at_utc is missing or invalid.' }
            if (-not (Test-WinDevUtcTimestamp ([string]$record.updated_at_utc))) { throw 'Build status updated_at_utc is missing or invalid.' }
            if (-not (Test-WinDevUtcTimestamp ([string]$record.completed_at_utc))) { throw 'Build status completed_at_utc is missing or invalid.' }

            $started = [DateTime]::ParseExact([string]$record.started_at_utc,"yyyy-MM-dd'T'HH:mm:ss'Z'",[Globalization.CultureInfo]::InvariantCulture,[Globalization.DateTimeStyles]::AssumeUniversal)
            $updated = [DateTime]::ParseExact([string]$record.updated_at_utc,"yyyy-MM-dd'T'HH:mm:ss'Z'",[Globalization.CultureInfo]::InvariantCulture,[Globalization.DateTimeStyles]::AssumeUniversal)
            $completed = [DateTime]::ParseExact([string]$record.completed_at_utc,"yyyy-MM-dd'T'HH:mm:ss'Z'",[Globalization.CultureInfo]::InvariantCulture,[Globalization.DateTimeStyles]::AssumeUniversal)
            if ($updated -lt $started -or $completed -lt $started -or $completed -gt $updated) { throw 'Build status timestamps are not chronologically consistent.' }

            if (-not (Test-WinDevRelativePath -Actual ([string]$record.staging_path) -Expected ('Staging/' + $Directory.Name))) { throw 'Build status staging_path mismatch or unsafe path.' }
            if (-not (Test-WinDevRelativePath -Actual ([string]$record.module_path) -Expected ('Staging/' + $Directory.Name + '/' + $Module))) { throw 'Build status module_path mismatch or unsafe path.' }
            if (-not (Test-WinDevRelativePath -Actual ([string]$record.manifest_path) -Expected ('Staging/' + $Directory.Name + '/' + $Module + '/Build-Manifest.json'))) { throw 'Build status manifest_path mismatch or unsafe path.' }
        }

        if ([string]$marker.started_at_utc -cne [string]$history.started_at_utc) {
            throw 'Staging status marker and build history started_at_utc do not match.'
        }

        if ($null -eq $manifest -or [int]$manifest.schema_version -ne $script:WinDevLifecycleSchemaVersion) { throw 'Unsupported or missing manifest schema_version.' }
        if ([string]$manifest.module -cne $Module) { throw 'Manifest module identity mismatch.' }
        if ([string]$manifest.build_id -cne $buildId) { throw 'Manifest build_id mismatch.' }
        if ([string]$manifest.build_status -cne 'completed') { throw 'Manifest is not marked completed.' }

        foreach ($relative in $RequiredRelativePaths) {
            $requiredPath = Join-Path $moduleRoot $relative
            if (-not (Test-Path -LiteralPath $requiredPath)) { throw "Missing required module content: $relative" }
        }
        if ($Module -ceq 'WinDev-ToolChains') {
            $msvcRoot = Join-Path $moduleRoot 'msvc\VC\Tools\MSVC'
            $clFound = $false
            if (Test-Path -LiteralPath $msvcRoot -PathType Container) {
                foreach ($version in (Get-ChildItem -LiteralPath $msvcRoot -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending)) {
                    if (Test-Path -LiteralPath (Join-Path $version.FullName 'bin\Hostx64\x64\cl.exe') -PathType Leaf) { $clFound = $true; break }
                }
            }
            if (-not $clFound) { throw 'MSVC x64 cl.exe is missing.' }
        }

        $sort = Get-WinDevBuildIdSortValues -BuildId $buildId -Module $Module
        return [pscustomobject]@{
            IsValid = $true
            Module = $Module
            BuildId = $buildId
            Directory = $Directory.FullName
            ModulePath = (Resolve-Path -LiteralPath $moduleRoot).Path.TrimEnd('\')
            TimestampTicks = $sort.TimestampTicks
            Fraction = $sort.Fraction
            Collision = $sort.Collision
            Reason = $null
        }
    }
    catch {
        return [pscustomobject]@{
            IsValid = $false
            Module = $Module
            BuildId = $null
            Directory = $Directory.FullName
            ModulePath = $null
            TimestampTicks = [long]0
            Fraction = [long]0
            Collision = [long]0
            Reason = $_.Exception.Message
        }
    }
}

function Get-WinDevBuildCandidates {
    param(
        [Parameter(Mandatory = $true)][string]$OutputRoot,
        [Parameter(Mandatory = $true)][string]$Module,
        [string[]]$RequiredRelativePaths = @()
    )
    $staging = Join-Path $OutputRoot 'Staging'
    if (-not (Test-Path -LiteralPath $staging -PathType Container)) {
        throw "Staging directory not found: $staging"
    }

    $candidates = @(Get-ChildItem -LiteralPath $staging -Directory -Filter ($Module + '-*'))
    $valid = @()
    $rejected = @()
    foreach ($candidate in $candidates) {
        $result = Test-WinDevBuildCandidate -Directory $candidate -Module $Module -OutputRoot $OutputRoot -RequiredRelativePaths $RequiredRelativePaths
        if ($result.IsValid) { $valid += $result }
        else { $rejected += ($candidate.Name + ': ' + $result.Reason) }
    }
    if ($valid.Count -eq 0) {
        $detail = if ($rejected.Count) { $rejected -join "`n  " } else { 'No matching staging directories found.' }
        throw "No valid completed staging build found for $Module.`n  $detail"
    }
    return @($valid | Sort-Object -Property TimestampTicks,Fraction,Collision -Descending)
}

function Get-LatestValidWinDevBuild {
    param(
        [Parameter(Mandatory = $true)][string]$OutputRoot,
        [Parameter(Mandatory = $true)][string]$Module,
        [string[]]$RequiredRelativePaths = @()
    )
    $candidates = @(Get-WinDevBuildCandidates -OutputRoot $OutputRoot -Module $Module -RequiredRelativePaths $RequiredRelativePaths)
    return $candidates[0]
}
