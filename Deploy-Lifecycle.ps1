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

function Test-WinDevRelativePath {
    param(
        [AllowNull()][string]$Actual,
        [Parameter(Mandatory = $true)][string]$Expected
    )
    if ([string]::IsNullOrWhiteSpace($Actual)) { return $false }
    if ([System.IO.Path]::IsPathRooted($Actual)) { return $false }
    $normalized = $Actual.Replace('/', '\').TrimStart('.\')
    if ($normalized -match '(^|\\)\.\.(\\|$)') { return $false }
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

        $buildId = $marker.build_id
        if ([string]::IsNullOrWhiteSpace([string]$buildId)) { throw 'Build status has no build_id.' }
        if ($Directory.Name -cne ($Module + '-' + [string]$buildId)) { throw 'Staging directory name does not match module/build_id.' }

        foreach ($record in @($marker, $history)) {
            if ([int]$record.schema_version -ne $script:WinDevLifecycleSchemaVersion) { throw 'Unsupported or missing status schema_version.' }
            if ([string]$record.module -cne $Module) { throw 'Build status module identity mismatch.' }
            if ([string]$record.build_id -cne [string]$buildId) { throw 'Build status build_id mismatch.' }
            if ([string]$record.status -cne 'completed') { throw "Build status is '$($record.status)', not completed." }
            if ([string]$record.validation.status -cne 'passed') { throw 'Build validation has not passed.' }
            if (-not (Test-WinDevRelativePath -Actual ([string]$record.staging_path) -Expected ('Staging/' + $Directory.Name))) { throw 'Build status staging_path mismatch or unsafe path.' }
            if (-not (Test-WinDevRelativePath -Actual ([string]$record.module_path) -Expected ('Staging/' + $Directory.Name + '/' + $Module))) { throw 'Build status module_path mismatch or unsafe path.' }
            if (-not (Test-WinDevRelativePath -Actual ([string]$record.manifest_path) -Expected ('Staging/' + $Directory.Name + '/' + $Module + '/Build-Manifest.json'))) { throw 'Build status manifest_path mismatch or unsafe path.' }
        }

        if ([int]$manifest.schema_version -ne $script:WinDevLifecycleSchemaVersion) { throw 'Unsupported or missing manifest schema_version.' }
        if ([string]$manifest.module -cne $Module) { throw 'Manifest module identity mismatch.' }
        if ([string]$manifest.build_id -cne [string]$buildId) { throw 'Manifest build_id mismatch.' }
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

        return [pscustomobject]@{
            IsValid = $true
            Module = $Module
            BuildId = [string]$buildId
            Directory = $Directory.FullName
            ModulePath = (Resolve-Path -LiteralPath $moduleRoot).Path.TrimEnd('\')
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

    $candidates = @(Get-ChildItem -LiteralPath $staging -Directory -Filter ($Module + '-*') |
        Sort-Object Name -Descending)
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
    return $valid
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
