@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem WinDev full build -> deploy -> package orchestrator.
rem Default: Minimal build for every module.
rem Optional: --full builds every module in its Full mode.

set "REPO_ROOT=%~dp0"
for %%I in ("%REPO_ROOT%.") do set "REPO_ROOT=%%~fI"
set "FULL_ARGS="

if "%~1"=="" goto arguments_done
if /i "%~1"=="--full" if "%~2"=="" goto enable_full
echo [WinDev][ERROR] Unknown argument: %*
echo Usage: Build-All.cmd [--full]
exit /b 2

:enable_full
set "FULL_ARGS=--full"
:arguments_done

pushd "%REPO_ROOT%" >nul
if errorlevel 1 (
    echo [WinDev][ERROR] Could not enter repository root: "%REPO_ROOT%"
    exit /b 2
)

rem Check the orchestration entry points before starting any build.
for %%F in (
    "Builders\WinDev-Base\Build\Build.cmd"
    "Builders\WinDev-MSYS2\Build\Build.cmd"
    "Builders\WinDev-Python\Build\Build.cmd"
    "Builders\WinDev-ToolChains\Build\Build.cmd"
    "Builders\WinDev-DotNet\Build\Build.cmd"
    "Deploy.cmd"
    "Packager\bootstrap.py"
) do (
    if not exist "%%~F" (
        echo [WinDev][ERROR] Required file is missing: %%~F
        popd
        exit /b 2
    )
)

echo.
echo ============================================================
echo  WinDev Build ^> Deploy ^> Package
if defined FULL_ARGS (
    echo  Build mode: FULL
) else (
    echo  Build mode: MINIMAL
)
echo ============================================================
echo.

echo [1/7] Building WinDev-Base...
call "Builders\WinDev-Base\Build\Build.cmd" build --repo-root "%REPO_ROOT%" %FULL_ARGS%
if errorlevel 1 goto step_failed

echo.
echo [2/7] Building WinDev-MSYS2...
call "Builders\WinDev-MSYS2\Build\Build.cmd" build %FULL_ARGS%
if errorlevel 1 goto step_failed

echo.
echo [3/7] Building WinDev-Python...
call "Builders\WinDev-Python\Build\Build.cmd" build %FULL_ARGS%
if errorlevel 1 goto step_failed

echo.
echo [4/7] Building WinDev-ToolChains...
call "Builders\WinDev-ToolChains\Build\Build.cmd" build %FULL_ARGS%
if errorlevel 1 goto step_failed

echo.
echo [5/7] Building WinDev-DotNet...
call "Builders\WinDev-DotNet\Build\Build.cmd" build %FULL_ARGS%
if errorlevel 1 goto step_failed

echo.
echo [6/7] Deploying WinDev...
call "Deploy.cmd"
if errorlevel 1 goto step_failed

echo.
echo [7/7] Preparing tools and packaging WinDev...
set "BASE_PYTHON=%REPO_ROOT%\Builders\WinDev-Base\Build\runtime\python.exe"
if exist "%BASE_PYTHON%" (
    "%BASE_PYTHON%" "Packager\bootstrap.py"
    if errorlevel 1 goto step_failed
    goto build_complete
)

where py.exe >nul 2>nul
if not errorlevel 1 (
    py.exe -3 "Packager\bootstrap.py"
    if errorlevel 1 goto step_failed
    goto build_complete
)

where python.exe >nul 2>nul
if not errorlevel 1 (
    python.exe "Packager\bootstrap.py"
    if errorlevel 1 goto step_failed
    goto build_complete
)

echo [WinDev][ERROR] Python was not found to run Packager\bootstrap.py.
echo [WinDev] The WinDev-Base embedded Python runtime is also missing.
set "RC=2"
goto failed

:step_failed
set "RC=%ERRORLEVEL%"
echo.
echo [WinDev][ERROR] A build, deployment, or packaging step failed.
goto failed

:build_complete
echo.
echo ============================================================
echo  WinDev build, deployment and packaging completed.
echo ============================================================
popd
exit /b 0

:failed
echo [WinDev] Stopping. Later steps were not executed.
popd
exit /b %RC%
