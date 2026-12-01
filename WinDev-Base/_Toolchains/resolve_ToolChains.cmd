@echo off

REM ============================================================
REM WinDev - Resolve ToolChains module
REM
REM Resolution priority:
REM   1. WINDEV_MODULE_TOOLCHAINS_DIR from WinDev-Modules.cmd
REM   2. Traditional WinDev-ToolChains directory
REM   3. Traditional WinDev-ToolChains.iso
REM
REM This helper intentionally does not use SETLOCAL. The resolved
REM WINDEV_TOOLCHAINS variable must remain available to its caller.
REM ============================================================

if not defined WINDEV (
    echo [WinDev] ERROR: WINDEV is not defined.
    exit /b 1
)

set "WINDEV_TOOLCHAINS="

REM ------------------------------------------------------------
REM Path-based deployment map
REM ------------------------------------------------------------

if defined WINDEV_MODULE_TOOLCHAINS_DIR (
    if exist "%WINDEV_MODULE_TOOLCHAINS_DIR%\." (
        set "WINDEV_TOOLCHAINS=%WINDEV_MODULE_TOOLCHAINS_DIR%"
        goto ToolChainsResolved
    )

    echo [WinDev] ERROR: Configured ToolChains module directory does not exist:
    echo          %WINDEV_MODULE_TOOLCHAINS_DIR%
    exit /b 1
)

REM ------------------------------------------------------------
REM Legacy folder / ISO deployment
REM ------------------------------------------------------------

set "WINDEV_TOOLCHAINS_DIR=%WINDEV%\WinDev-ToolChains"
set "WINDEV_TOOLCHAINS_ISO=%WINDEV%\WinDev-ToolChains.iso"

if not exist "%WINDEV%\WinDev.cmd" (
    echo [WinDev] ERROR: WinDev.cmd not found:
    echo          %WINDEV%\WinDev.cmd
    exit /b 1
)

for /f "delims=" %%I in ('call "%WINDEV%\WinDev.cmd" LocateEnvironment "%WINDEV_TOOLCHAINS_DIR%" "%WINDEV_TOOLCHAINS_ISO%" "WinDev-ToolChains"') do (
    set "WINDEV_TOOLCHAINS=%%I"
)

if not defined WINDEV_TOOLCHAINS (
    echo [WinDev] ERROR: ToolChains environment could not be located.
    exit /b 1
)

:ToolChainsResolved
exit /b 0
