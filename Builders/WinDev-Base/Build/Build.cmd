@echo off
setlocal EnableExtensions

set "BUILD_DIR=%~dp0"
set "PYTHON=%BUILD_DIR%runtime\python.exe"

if not exist "%PYTHON%" (
    echo [WinDev] Embedded Python runtime not found.
    echo [WinDev] Bootstrapping embedded Python without system Python...
    call "%BUILD_DIR%bootstrap.cmd"
    if errorlevel 1 (
        echo [WinDev][ERROR] Embedded Python bootstrap failed.
        exit /b 3
    )
)

if not exist "%PYTHON%" (
    echo [WinDev][ERROR] runtime\python.exe was not created.
    exit /b 4
)

if not exist "%BUILD_DIR%build.py" (
    echo [WinDev][ERROR] build.py is missing from the Build directory.
    echo [WinDev] Extract the complete Python builder package, not just the bootstrap patch.
    exit /b 5
)

"%PYTHON%" "%BUILD_DIR%build.py" %*
exit /b %ERRORLEVEL%
