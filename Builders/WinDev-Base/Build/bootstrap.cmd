@echo off
setlocal EnableExtensions

rem No system Python, py.exe, pip or PowerShell required.
rem Pin this version and its pythonXY._pth filename together.
set "PYTHON_VERSION=3.14.9"
set "PYTHON_MM=314"
set "ARCHIVE_NAME=python-%PYTHON_VERSION%-embed-amd64.zip"
set "DOWNLOAD_URL=https://www.python.org/ftp/python/%PYTHON_VERSION%/%ARCHIVE_NAME%"

set "BUILD_DIR=%~dp0"
set "RUNTIME_DIR=%BUILD_DIR%runtime"
set "ARCHIVE=%RUNTIME_DIR%\%ARCHIVE_NAME%"
set "PTH_FILE=%RUNTIME_DIR%\python%PYTHON_MM%._pth"

echo [WinDev] Python version: %PYTHON_VERSION%
echo [WinDev] Runtime directory: %RUNTIME_DIR%

where curl.exe >nul 2>nul
if errorlevel 1 (
    echo [WinDev][ERROR] curl.exe is required.
    exit /b 10
)
where tar.exe >nul 2>nul
if errorlevel 1 (
    echo [WinDev][ERROR] tar.exe is required.
    exit /b 11
)

if not exist "%RUNTIME_DIR%" mkdir "%RUNTIME_DIR%"
curl.exe --fail --location --show-error --retry 3 --retry-delay 2 --connect-timeout 30 ^
    --output "%ARCHIVE%" "%DOWNLOAD_URL%"
if errorlevel 1 (
    echo [WinDev][ERROR] Python download failed.
    del /q "%ARCHIVE%" 2>nul
    exit /b 13
)

tar.exe -xf "%ARCHIVE%" -C "%RUNTIME_DIR%"
if errorlevel 1 (
    echo [WinDev][ERROR] Python extraction failed.
    exit /b 14
)
del /q "%ARCHIVE%" 2>nul

if not exist "%RUNTIME_DIR%\python.exe" exit /b 15
if not exist "%PTH_FILE%" (
    echo [WinDev][ERROR] Missing %PTH_FILE%.
    exit /b 16
)

findstr.exe /x /c:".." "%PTH_FILE%" >nul 2>nul
if errorlevel 1 >>"%PTH_FILE%" echo ..

"%RUNTIME_DIR%\python.exe" --version
if errorlevel 1 exit /b 17

echo [WinDev] Embedded Python %PYTHON_VERSION% installed successfully.
exit /b 0
