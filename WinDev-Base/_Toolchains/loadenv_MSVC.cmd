@echo off
setlocal EnableExtensions

echo.
echo [WinDev] Locating ToolChains environment...
echo.

call "%~dp0resolve_ToolChains.cmd"
if errorlevel 1 exit /b 1

set "MSVC_ROOT=%WINDEV_TOOLCHAINS%\msvc"

if not exist "%MSVC_ROOT%\setup_x64.bat" (
    echo.
    echo [WinDev] ERROR: MSVC environment not found.
    echo [WinDev] Expected:
    echo          %MSVC_ROOT%\setup_x64.bat
    exit /b 1
)

echo [WinDev] ToolChains:
echo          %WINDEV_TOOLCHAINS%
echo [WinDev] MSVC:
echo          %MSVC_ROOT%
echo.

REM ============================================================
REM Initialize MSVC
REM ============================================================

echo [WinDev] Loading MSVC x64 environment...
echo.

call "%MSVC_ROOT%\setup_x64.bat"

if errorlevel 1 (
    echo.
    echo [WinDev] ERROR: Failed to initialize MSVC.
    exit /b 1
)

REM Derive toolset version from VCToolsInstallDir when needed.
if not defined VCToolsVersion (
    if defined VCToolsInstallDir (
        for %%I in ("%VCToolsInstallDir:~0,-1%") do set "VCToolsVersion=%%~nxI"
    )
)

if not defined WindowsSdkDir set "WindowsSdkDir=%MSVC_ROOT%\Windows Kits\10\"
if not defined WindowsSDKVersion set "WindowsSDKVersion=Unknown\"
if not defined WINDEV_ENV set "WINDEV_ENV=MSVC"

echo.
echo %CYAN%  --------------------------------------------------------------------%RESET%
echo.
echo %CYAN%                              WINDEV - %WINDEV_ENV%%RESET%
echo.
echo %WHITE%                         MSVC Tools : %VCToolsVersion%%RESET%
echo %WHITE%                         Windows SDK: %WindowsSDKVersion%%RESET%
echo %WHITE%                         Host       : %VSCMD_ARG_HOST_ARCH%%RESET%
echo %WHITE%                         Target     : %VSCMD_ARG_TGT_ARCH%%RESET%
echo.
echo %GREEN%                       MSVC environment ready%RESET%
echo.
echo %CYAN%  Location:%RESET% %WHITE%%MSVC_ROOT%%RESET%
echo.
echo %CYAN%  --------------------------------------------------------------------%RESET%
echo.

endlocal & (
    set "WINDEV_TOOLCHAINS=%WINDEV_TOOLCHAINS%"
    set "MSVC_ROOT=%MSVC_ROOT%"
    set "PATH=%PATH%"
    set "INCLUDE=%INCLUDE%"
    set "LIB=%LIB%"
    set "LIBPATH=%LIBPATH%"
    set "VCINSTALLDIR=%VCINSTALLDIR%"
    set "VCToolsInstallDir=%VCToolsInstallDir%"
    set "VCToolsVersion=%VCToolsVersion%"
    set "WindowsSdkDir=%WindowsSdkDir%"
    set "WindowsSDKVersion=%WindowsSDKVersion%"
    set "VSCMD_ARG_HOST_ARCH=%VSCMD_ARG_HOST_ARCH%"
    set "VSCMD_ARG_TGT_ARCH=%VSCMD_ARG_TGT_ARCH%"
)

REM https://github.com/harshn05/cl_color
set CL_COLOR=always

REM MSVC command alias.
doskey build_msvc=cmake -G Ninja -S . -B build_msvc -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS="/nologo /W4 /FC /diagnostics:caret" -DCMAKE_C_COMPILER_LAUNCHER=cl_color.exe -DCMAKE_CXX_COMPILER_LAUNCHER=cl_color.exe -DCMAKE_WINDOWS_EXPORT_ALL_SYMBOLS=ON $*
