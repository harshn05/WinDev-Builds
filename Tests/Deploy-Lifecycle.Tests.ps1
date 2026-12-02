$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $RepoRoot 'Deploy-Lifecycle.ps1')

function Assert-True([bool]$Condition, [string]$Message) { if (-not $Condition) { throw "ASSERTION FAILED: $Message" } }
function Assert-Throws([scriptblock]$Action, [string]$Message) {
    $thrown = $false
    try { & $Action } catch { $thrown = $true }
    Assert-True $thrown $Message
}
function Write-TestJson([string]$Path, $Value) { $Value | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $Path -Encoding UTF8 }

$Required = @{
    'WinDev-Base' = @('_Toolchains\loadenv_WinPython.cmd','_Toolchains\loadenv_DotNet.cmd','_Toolchains\login_MSYS2_UCRT64.bat','_Toolchains\resolve_ToolChains.cmd')
    'WinDev-MSYS2' = @('usr\bin\bash.exe')
    'WinDev-Python' = @('python\python.exe','scripts\env.bat')
    'WinDev-ToolChains' = @('clang\bin\clang.exe','clang\bin\clang-cl.exe','clang\lib\libomp.lib','mingw64\bin\gcc.exe','mingw64\bin\g++.exe','mingw64\mingwvars.bat','msvc\setup_x64.bat','msvc\Windows Kits\10\Include','accept_license_for_msvc.txt','Build-Manifest.json')
    'WinDev-DotNet' = @('dotnet.exe','sdk','host\fxr','NuGet\Packages','NuGet\PackageInventory.json','Build-Manifest.json')
}
$Modules = @('WinDev-Base','WinDev-MSYS2','WinDev-Python','WinDev-ToolChains','WinDev-DotNet')

function Get-TestBuildId([string]$Module, [int]$Sequence=1) {
    switch ($Module) {
        { $_ -in @('WinDev-Base','WinDev-Python','WinDev-ToolChains') } {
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
        default { throw "Unknown test module: $Module" }
    }
}

function New-TestBuild([string]$Root, [string]$Module, [string]$BuildId=$null, [string]$Status='completed', [string]$ManifestBuildId=$null, [string]$MarkerBuildId=$null, [string]$HistoryBuildId=$null, [string]$BadPath=$null) {
    if ([string]::IsNullOrWhiteSpace($BuildId)) { $BuildId = Get-TestBuildId $Module 1 }
    if ([string]::IsNullOrWhiteSpace($ManifestBuildId)) {
        $ManifestBuildId = $BuildId
    }

    if ([string]::IsNullOrWhiteSpace($MarkerBuildId)) {
        $MarkerBuildId = $BuildId
    }

    if ([string]::IsNullOrWhiteSpace($HistoryBuildId)) {
        $HistoryBuildId = $BuildId
    }
    $stageName = "$Module-$BuildId"
    $stage = Join-Path (Join-Path (Join-Path $Root 'Build-Output') 'Staging') $stageName
    $moduleRoot = Join-Path $stage $Module
    New-Item -ItemType Directory -Force -Path $moduleRoot | Out-Null
    foreach ($relative in $Required[$Module]) {
        $path = Join-Path $moduleRoot $relative
        if ($relative.EndsWith('\Include')) { New-Item -ItemType Directory -Force -Path $path | Out-Null }
        else { $parent = Split-Path -Parent $path; New-Item -ItemType Directory -Force -Path $parent | Out-Null; Set-Content -LiteralPath $path -Value 'fixture' }
    }
    if ($Module -eq 'WinDev-ToolChains') {
        $cl = Join-Path $moduleRoot 'msvc\VC\Tools\MSVC\14.50.0\bin\Hostx64\x64\cl.exe'
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $cl) | Out-Null
        Set-Content -LiteralPath $cl -Value 'fixture'
    }
    $record = [ordered]@{ schema_version=1; module=$Module; build_id=$MarkerBuildId; status=$Status; started_at_utc='2026-12-02T00:00:00Z'; updated_at_utc='2026-12-02T00:00:01Z'; completed_at_utc='2026-12-02T00:00:01Z'; staging_path="Staging/$stageName"; module_path="Staging/$stageName/$Module"; manifest_path="Staging/$stageName/$Module/Build-Manifest.json"; log_path=$null; validation=@{status='passed'}; error=$null; keep_work=$false }
    if ($BadPath) { $record.module_path = $BadPath }
    Write-TestJson (Join-Path $stage 'Build-Status.json') $record
    $historyRoot = Join-Path (Join-Path $Root 'Build-Output') 'Build-Status'
    New-Item -ItemType Directory -Force -Path $historyRoot | Out-Null
    $history = [ordered]@{}
    foreach ($key in $record.Keys) { $history[$key] = $record[$key] }
    $history.build_id = $HistoryBuildId
    Write-TestJson (Join-Path $historyRoot "$stageName.json") $history
    Write-TestJson (Join-Path $moduleRoot 'Build-Manifest.json') @{schema_version=1;module=$Module;build_id=$ManifestBuildId;build_status='completed'}
    return $stage
}

function New-DeploymentFixture([string]$Root, [bool]$WithDeployment=$false) {
    New-Item -ItemType Directory -Force -Path (Join-Path $Root 'Build-Output\Staging') | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $Root 'WinDevLauncherBuilder') | Out-Null
    Set-Content -LiteralPath (Join-Path $Root 'WinDevLauncherBuilder\WinDev.exe') -Value 'test-launcher'
    foreach ($module in $Modules) { New-TestBuild $Root $module (Get-TestBuildId $module 1) | Out-Null }
    if ($WithDeployment) {
        New-Item -ItemType Directory -Force -Path (Join-Path $Root 'WinDev') | Out-Null
        Set-Content -LiteralPath (Join-Path $Root 'WinDev\WinDev.exe') -Value 'old-launcher'
        Set-Content -LiteralPath (Join-Path $Root 'WinDev\WinDev-Modules.cmd') -Value 'old-config'
        Set-Content -LiteralPath (Join-Path $Root 'WinDev\keep.txt') -Value 'preserve-me'
    }
}
function Invoke-TestDeployment([string]$Root) {
    Copy-Item -LiteralPath (Join-Path $RepoRoot 'Deploy.PS1') -Destination $Root
    Copy-Item -LiteralPath (Join-Path $RepoRoot 'Deploy-Lifecycle.ps1') -Destination $Root
    & (Join-Path $Root 'Deploy.PS1') *> $null
}
function Get-DeploymentSnapshot([string]$Root) {
    $deploy = Join-Path $Root 'WinDev'
    if (-not (Test-Path -LiteralPath $deploy -PathType Container)) { return '<absent>' }
    $items = Get-ChildItem -LiteralPath $deploy -File -Recurse | Sort-Object FullName
    return (($items | ForEach-Object { $_.FullName.Substring($deploy.Length) + ':' + (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash }) -join "`n")
}

$root = Join-Path ([System.IO.Path]::GetTempPath()) ('windev-deploy-tests-' + [guid]::NewGuid().ToString('N'))
try {
    New-Item -ItemType Directory -Force -Path $root | Out-Null

    # Helper selection and fallback.
    New-DeploymentFixture $root $false
    $baseCandidatePath = Join-Path (Join-Path (Join-Path $root 'Build-Output') 'Staging') ('WinDev-Base-' + (Get-TestBuildId 'WinDev-Base' 1))
    $baseCandidate = Get-Item -LiteralPath $baseCandidatePath
    $baseValidation = Test-WinDevBuildCandidate -Directory $baseCandidate -Module 'WinDev-Base' -OutputRoot (Join-Path $root 'Build-Output') -RequiredRelativePaths $Required['WinDev-Base']
    Assert-True $baseValidation.IsValid ('A complete Base fixture with the real six-digit microsecond ID must validate. Reason: ' + $baseValidation.Reason)
    $baseFirst = Get-TestBuildId 'WinDev-Base' 1
    $baseSecond = Get-TestBuildId 'WinDev-Base' 2
    New-TestBuild $root 'WinDev-Base' $baseSecond 'failed' | Out-Null
    $selected = Get-LatestValidWinDevBuild -OutputRoot (Join-Path $root 'Build-Output') -Module 'WinDev-Base'
    Assert-True ($selected.BuildId -eq $baseFirst) 'Invalid newest candidate must fall back to older valid build.'

    # Actual Deploy.PS1 succeeds with all five complete fixtures.
    Invoke-TestDeployment $root
    Assert-True (Test-Path -LiteralPath (Join-Path $root 'WinDev\WinDev.exe') -PathType Leaf) 'Successful deployment must publish launcher.'
    $config = Get-Content -LiteralPath (Join-Path $root 'WinDev\WinDev-Modules.cmd') -Raw
    foreach ($module in $Modules) { Assert-True ($config.Contains($module)) "Module config must include $module." }

    # Each invalid module must prevent any deployment mutation.
    $msysId = Get-TestBuildId 'WinDev-MSYS2' 1
    $pythonId = Get-TestBuildId 'WinDev-Python' 1
    $toolchainsId = Get-TestBuildId 'WinDev-ToolChains' 1
    $dotnetId = Get-TestBuildId 'WinDev-DotNet' 1
    $baseId = Get-TestBuildId 'WinDev-Base' 1
    $invalidCases = @(
        @{Name='missing marker'; Mutate={ param($r,$id) Remove-Item -LiteralPath (Join-Path $r "Build-Output\Staging\WinDev-Base-$id\Build-Status.json") -Force }},
        @{Name='failed status'; Mutate={ param($r,$id) $p=Join-Path $r "Build-Output\Staging\WinDev-MSYS2-$id\Build-Status.json"; $j=Get-Content $p -Raw|ConvertFrom-Json; $j.status='failed'; Write-TestJson $p $j }},
        @{Name='building status'; Mutate={ param($r,$id) $p=Join-Path $r "Build-Output\Staging\WinDev-Python-$id\Build-Status.json"; $j=Get-Content $p -Raw|ConvertFrom-Json; $j.status='building'; Write-TestJson $p $j }},
        @{Name='mismatched manifest ID'; Mutate={ param($r,$id) $p=Join-Path $r "Build-Output\Staging\WinDev-ToolChains-$id\WinDev-ToolChains\Build-Manifest.json"; Write-TestJson $p @{schema_version=1;module='WinDev-ToolChains';build_id='wrong-id';build_status='completed'} }},
        @{Name='unsafe status path'; Mutate={ param($r,$id) $p=Join-Path $r "Build-Output\Staging\WinDev-DotNet-$id\Build-Status.json"; $j=Get-Content $p -Raw|ConvertFrom-Json; $j.module_path='..\outside'; Write-TestJson $p $j }},
        @{Name='missing runtime file'; Mutate={ param($r,$id) Remove-Item -LiteralPath (Join-Path $r "Build-Output\Staging\WinDev-MSYS2-$id\WinDev-MSYS2\usr\bin\bash.exe") -Force }}
    )
    $caseIds = @($baseId,$msysId,$pythonId,$toolchainsId,$dotnetId,$msysId)
    for ($i=0; $i -lt $invalidCases.Count; $i++) {
        $case = $invalidCases[$i]
        $caseRoot = Join-Path $root ([guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Force -Path $caseRoot | Out-Null
        New-DeploymentFixture $caseRoot $true
        $mutator = $case.Mutate
        & $mutator $caseRoot $caseIds[$i]
        $before = Get-DeploymentSnapshot $caseRoot
        Assert-Throws { Invoke-TestDeployment $caseRoot } "Deployment must reject $($case.Name)."
        $after = Get-DeploymentSnapshot $caseRoot
        Assert-True ($before -ceq $after) "Deployment state must remain byte-identical for $($case.Name)."
        Remove-Item -LiteralPath $caseRoot -Recurse -Force
    }

    # A deployment target that is a directory must fail before replacing the launcher.
    $rollbackRoot = Join-Path $root 'rollback-case'
    New-Item -ItemType Directory -Force -Path $rollbackRoot | Out-Null
    New-DeploymentFixture $rollbackRoot $true
    Remove-Item -LiteralPath (Join-Path $rollbackRoot 'WinDev\WinDev-Modules.cmd') -Force
    New-Item -ItemType Directory -Force -Path (Join-Path $rollbackRoot 'WinDev\WinDev-Modules.cmd') | Out-Null
    Set-Content -LiteralPath (Join-Path $rollbackRoot 'WinDev\WinDev.exe') -Value 'original-launcher'
    Assert-Throws { Invoke-TestDeployment $rollbackRoot } 'Invalid config destination must fail.'
    Assert-True (([System.IO.File]::ReadAllText((Join-Path $rollbackRoot 'WinDev\WinDev.exe')).Trim()) -eq 'original-launcher') 'Launcher must remain unchanged when config publication fails.'

    Write-Host 'Deploy lifecycle integration tests passed.' -ForegroundColor Green
}
finally { Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue }
