@echo off
setlocal
cd /d "%~dp0"

REM ------------------------------------------------------------
REM WinDev Launcher build using Microsoft Visual C++
REM ------------------------------------------------------------

where cl.exe >nul 2>nul
if errorlevel 1 (
    echo ERROR: cl.exe not found in PATH.
    echo Open an MSVC Developer Command Prompt.
    pause
    exit /b 1
)

where link.exe >nul 2>nul
if errorlevel 1 (
    echo ERROR: link.exe not found in PATH.
    pause
    exit /b 1
)

where rc.exe >nul 2>nul
if errorlevel 1 (
    echo ERROR: rc.exe not found in PATH.
    pause
    exit /b 1
)

REM Remove previous build outputs.
if exist WinDevLauncher.obj del /q WinDevLauncher.obj
if exist WinDevLauncher.res del /q WinDevLauncher.res
if exist WinDev.exe del /q WinDev.exe

echo.
echo [1/4] Compiling embedded resources...
rc.exe /nologo /fo WinDevLauncher.res WinDevLauncher.rc
if errorlevel 1 goto :failed

echo.
echo [2/4] Compiling C++ launcher with MSVC...
cl.exe /nologo /utf-8 /std:c++17 /O2 /MT /EHsc /W4 /DUNICODE /D_UNICODE ^
    /c WinDevLauncher.cpp /Fo:WinDevLauncher.obj
if errorlevel 1 goto :failed

echo.
echo [3/4] Linking WinDev.exe...
link.exe /NOLOGO /OUT:WinDev.exe /SUBSYSTEM:CONSOLE /MACHINE:X64 /INCREMENTAL:NO ^
    WinDevLauncher.obj WinDevLauncher.res
if errorlevel 1 goto :failed

echo.
echo [4/4] Updating repository-root WinDev.exe...
copy /y "WinDev.exe" "..\WinDev.exe" >nul
if errorlevel 1 goto :failed

echo.
echo SUCCESS: %CD%\WinDev.exe
for %%I in (WinDev.exe) do echo Size: %%~zI bytes
echo Updated: %CD%\..\WinDev.exe
exit /b 0

:failed
echo.
echo BUILD FAILED.
pause
exit /b 1
