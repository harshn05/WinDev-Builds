@echo off
setlocal EnableExtensions

echo.
echo [WinDev] Locating ToolChains environment...
echo.

call "%~dp0resolve_ToolChains.cmd"
if errorlevel 1 exit /b 1

set "CLANG_ROOT=%WINDEV_TOOLCHAINS%\clang"

if not exist "%CLANG_ROOT%\bin\clang.exe" (
    echo.
    echo [WinDev] ERROR: Clang environment not found.
    echo [WinDev] Expected:
    echo          %CLANG_ROOT%\bin\clang.exe
    exit /b 1
)

echo [WinDev] ToolChains:
echo          %WINDEV_TOOLCHAINS%
echo [WinDev] Clang:
echo          %CLANG_ROOT%
echo.
echo [WinDev] Loading Clang environment...
echo.

set "PATH=%CLANG_ROOT%\bin;%PATH%"
set "CC=%CLANG_ROOT%\bin\clang.exe"
set "CXX=%CLANG_ROOT%\bin\clang++.exe"

echo [WinDev] Clang environment loaded.
echo.

endlocal & (
    set "WINDEV_TOOLCHAINS=%WINDEV_TOOLCHAINS%"
    set "CLANG_ROOT=%CLANG_ROOT%"
    set "PATH=%PATH%"
    set "CC=%CC%"
    set "CXX=%CXX%"
)
