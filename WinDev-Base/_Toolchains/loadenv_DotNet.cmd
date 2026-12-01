@echo off
setlocal EnableExtensions

echo.
echo [WinDev] Locating .NET environment...
echo.

REM ============================================================
REM Resolve WinDev-DotNet
REM
echo ============================================================

if not defined WINDEV (
    echo [WinDev] ERROR: WINDEV is not defined.
    exit /b 1
)

REM Prefer the path written by Deploy.PS1. Keep the old relative
REM directory and ISO discovery paths for non-deployed layouts.
if exist "%WINDEV%\WinDev-Modules.cmd" call "%WINDEV%\WinDev-Modules.cmd"

if defined WINDEV_MODULE_DOTNET_DIR (
    set "WINDEV_DOTNET_DIR=%WINDEV_MODULE_DOTNET_DIR%"
) else (
    set "WINDEV_DOTNET_DIR=%WINDEV%\WinDev-DotNet"
)
set "WINDEV_DOTNET_ISO=%WINDEV%\WinDev-DotNet.iso"
set "WINDEV_DOTNET="

for /f "delims=" %%I in ('
    call "%WINDEV%\WinDev.cmd" LocateEnvironment ^
        "%WINDEV_DOTNET_DIR%" ^
        "%WINDEV_DOTNET_ISO%" ^
        "WinDev-DotNet"
') do (
    set "WINDEV_DOTNET=%%I"
)

if errorlevel 1 (
    echo.
    echo [WinDev] ERROR: .NET environment could not be located.
    exit /b 1
)

if not defined WINDEV_DOTNET (
    echo.
    echo [WinDev] ERROR: Could not determine .NET module path.
    exit /b 1
)

REM ============================================================
REM Validate the portable SDK
REM ============================================================

set "DOTNET_ROOT=%WINDEV_DOTNET%"

if not exist "%DOTNET_ROOT%\dotnet.exe" (
    echo.
    echo [WinDev] ERROR: dotnet.exe not found.
    echo [WinDev] Expected:
    echo          %DOTNET_ROOT%\dotnet.exe
    exit /b 1
)

if not exist "%DOTNET_ROOT%\sdk\" (
    echo.
    echo [WinDev] ERROR: .NET SDK directory not found.
    echo [WinDev] Expected:
    echo          %DOTNET_ROOT%\sdk
    exit /b 1
)

echo [WinDev] .NET installation:
echo          %DOTNET_ROOT%
echo.

REM ============================================================
REM Configure .NET environment
REM ============================================================

set "DOTNET_ROOT_X64=%DOTNET_ROOT%"
set "DOTNET_MULTILEVEL_LOOKUP=0"
set "DOTNET_CLI_TELEMETRY_OPTOUT=1"
set "DOTNET_NOLOGO=1"
set "DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1"

REM Keep SDK and NuGet packages inside the selected WinDev module.
REM NuGet HTTP cache is disposable; scratch remains user-local.
set "NUGET_ROOT=%DOTNET_ROOT%\NuGet"
set "NUGET_PACKAGES=%NUGET_ROOT%\Packages"
set "NUGET_HTTP_CACHE_PATH=%NUGET_ROOT%\HttpCache"
set "NUGET_PLUGINS_CACHE_PATH=%NUGET_ROOT%\PluginsCache"
set "NUGET_SCRATCH=%LOCALAPPDATA%\NuGet\Scratch"

if not exist "%NUGET_PACKAGES%" mkdir "%NUGET_PACKAGES%"
if not exist "%NUGET_HTTP_CACHE_PATH%" mkdir "%NUGET_HTTP_CACHE_PATH%"
if not exist "%NUGET_PLUGINS_CACHE_PATH%" mkdir "%NUGET_PLUGINS_CACHE_PATH%"
if not exist "%NUGET_SCRATCH%" mkdir "%NUGET_SCRATCH%"

set "PATH=%DOTNET_ROOT%;%PATH%"

REM ============================================================
REM Verify .NET SDK
REM ============================================================

echo [WinDev] Checking .NET SDK...
echo.

set "DOTNET_VERSION="
for /f "delims=" %%V in ('"%DOTNET_ROOT%\dotnet.exe" --version 2^>^&1') do (
    set "DOTNET_VERSION=%%V"
)

if not defined DOTNET_VERSION (
    echo.
    echo [WinDev] ERROR: .NET SDK verification failed.
    exit /b 1
)

echo .NET SDK %DOTNET_VERSION%

echo.
echo [WinDev] Portable NuGet environment enabled.
echo [WinDev] Packages     : %NUGET_PACKAGES%
echo [WinDev] HTTP cache   : %NUGET_HTTP_CACHE_PATH%
echo [WinDev] Plugins cache: %NUGET_PLUGINS_CACHE_PATH%

REM ============================================================
REM Export environment to the calling terminal
REM ============================================================

if not defined WINDEV_ENV set "WINDEV_ENV=DotNet"

endlocal & (
    set "WINDEV_DOTNET=%WINDEV_DOTNET%"
    set "WINDEV_ENV=%WINDEV_ENV%"
    set "DOTNET_ROOT=%DOTNET_ROOT%"
    set "DOTNET_ROOT_X64=%DOTNET_ROOT_X64%"
    set "DOTNET_MULTILEVEL_LOOKUP=%DOTNET_MULTILEVEL_LOOKUP%"
    set "DOTNET_CLI_TELEMETRY_OPTOUT=%DOTNET_CLI_TELEMETRY_OPTOUT%"
    set "DOTNET_NOLOGO=%DOTNET_NOLOGO%"
    set "DOTNET_SKIP_FIRST_TIME_EXPERIENCE=%DOTNET_SKIP_FIRST_TIME_EXPERIENCE%"
    set "NUGET_ROOT=%NUGET_ROOT%"
    set "NUGET_PACKAGES=%NUGET_PACKAGES%"
    set "NUGET_HTTP_CACHE_PATH=%NUGET_HTTP_CACHE_PATH%"
    set "NUGET_PLUGINS_CACHE_PATH=%NUGET_PLUGINS_CACHE_PATH%"
    set "NUGET_SCRATCH=%NUGET_SCRATCH%"
    set "PATH=%PATH%"
)

REM ============================================================
REM .NET command aliases
REM ============================================================

doskey dotnetinfo=dotnet --info
doskey dotnetsdks=dotnet --list-sdks
doskey dotnetruntimes=dotnet --list-runtimes

echo.
echo %CYAN%  --------------------------------------------------------------------%RESET%
echo.
echo %CYAN%                         WINDEV - %WINDEV_ENV%%RESET%
echo.
echo %WHITE%                         .NET SDK  : %DOTNET_ROOT%%RESET%
echo %WHITE%                         Version   : %DOTNET_VERSION%%RESET%
echo.
echo %GREEN%                       .NET environment ready%RESET%
echo.
echo %CYAN%  Location:%RESET% %WHITE%%DOTNET_ROOT%%RESET%
echo.
echo %CYAN%  --------------------------------------------------------------------%RESET%
echo.

exit /b 0
