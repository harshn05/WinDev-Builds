$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $RepoRoot 'Deploy-Publication.ps1')

function Assert-True([bool]$Condition,[string]$Message) { if (-not $Condition) { throw "ASSERTION FAILED: $Message" } }
function Assert-Throws([scriptblock]$Action,[string]$Message) {
    $failed=$false
    try { & $Action } catch { $failed=$true }
    Assert-True $failed $Message
}
function Get-Sha256([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash }

$root=Join-Path ([IO.Path]::GetTempPath()) ('windev-publication-tests-'+[guid]::NewGuid().ToString('N'))
try {
    New-Item -ItemType Directory -Force -Path $root | Out-Null
    $source=Join-Path $root 'source.exe'
    $deploy=Join-Path $root 'WinDev'
    $launcher=Join-Path $deploy 'WinDev.exe'
    $config=Join-Path $deploy 'WinDev-Modules.cmd'
    New-Item -ItemType Directory -Force -Path $deploy | Out-Null
    [IO.File]::WriteAllText($source,'new-launcher')
    [IO.File]::WriteAllText($launcher,'old-launcher')
    [IO.File]::WriteAllText($config,'old-config')
    $oldLauncherHash=Get-Sha256 $launcher
    $oldConfigHash=Get-Sha256 $config

    # Genuine post-launcher-publication failure: fail the second move only.
    $script:moveCount=0
    $failSecondMove={ param($s,$d) $script:moveCount++; if ($script:moveCount -eq 2) { throw 'Injected config publication failure' }; Microsoft.PowerShell.Management\Move-Item -LiteralPath $s -Destination $d -Force -ErrorAction Stop }.GetNewClosure()
    Assert-Throws { Invoke-WinDevDeploymentPublication -LauncherSource $source -LauncherDestination $launcher -ConfigContent 'new-config' -ConfigDestination $config -MoveOperation $failSecondMove } 'Injected second publication must fail.'
    Assert-True ((Get-Sha256 $launcher) -ceq $oldLauncherHash) 'Launcher must be restored byte-for-byte after config publication failure.'
    Assert-True ((Get-Sha256 $config) -ceq $oldConfigHash) 'Config must remain byte-for-byte unchanged after config publication failure.'
    Assert-True (@(Get-ChildItem -LiteralPath $deploy -Force -File | Where-Object { $_.Name -match '\.(tmp|bak)$' }).Count -eq 0) 'Successful rollback must clean temporary and backup files.'

    # Force rollback itself to fail. Backups must remain available for manual recovery.
    $script:moveCount=0
    $failSecondMoveAgain={ param($s,$d) $script:moveCount++; if ($script:moveCount -eq 2) { throw 'Injected config publication failure' }; Microsoft.PowerShell.Management\Move-Item -LiteralPath $s -Destination $d -Force -ErrorAction Stop }.GetNewClosure()
    $script:failRestore=$true
    $copyWithRestoreFailure={ param($s,$d) if ($s -like '*.bak' -and $script:failRestore) { $script:failRestore=$false; throw 'Injected launcher restore failure' }; Microsoft.PowerShell.Management\Copy-Item -LiteralPath $s -Destination $d -Force -ErrorAction Stop }.GetNewClosure()
    $failureMessage=$null
    try { Invoke-WinDevDeploymentPublication -LauncherSource $source -LauncherDestination $launcher -ConfigContent 'new-config' -ConfigDestination $config -MoveOperation $failSecondMoveAgain -CopyOperation $copyWithRestoreFailure } catch { $failureMessage=$_.Exception.Message }
    Assert-True ($failureMessage -match 'Rollback was incomplete') 'Incomplete rollback must be reported explicitly.'
    $backups=@(Get-ChildItem -LiteralPath $deploy -Force -File | Where-Object { $_.Name -like '*.bak' })
    Assert-True ($backups.Count -ge 1) 'At least the failed-recovery backup must be retained.'
    Assert-True ($failureMessage -match 'Recovery backups were retained') 'Error must identify retained recovery backups.'

    Write-Host 'Deploy publication transaction tests passed.' -ForegroundColor Green
}
finally { Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue }
