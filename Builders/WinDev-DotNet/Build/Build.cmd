@echo off
setlocal EnableExtensions

set "BUILD_DIR=%~dp0"
set "REPO_ROOT=%BUILD_DIR%..\..\.."
set "PYTHON=%BUILD_DIR%..\..\WinDev-Base\Build\runtime\python.exe"

if exist "%PYTHON%" goto :run_embedded

where py.exe >nul 2>nul
if not errorlevel 1 (
    py.exe -3.11 --version >nul 2>nul
    if not errorlevel 1 goto :run_python_launcher
)

where python.exe >nul 2>nul
if not errorlevel 1 goto :run_python_path

echo [WinDev][ERROR] Python 3.11 or newer was not found.
echo [WinDev] Run the WinDev-Base Builder first, or install Python 3.11+.
exit /b 2

:run_embedded
"%PYTHON%" "%BUILD_DIR%build.py" --repo-root "%REPO_ROOT%" %*
exit /b %ERRORLEVEL%

:run_python_launcher
py.exe -3.11 "%BUILD_DIR%build.py" --repo-root "%REPO_ROOT%" %*
exit /b %ERRORLEVEL%

:run_python_path
python.exe "%BUILD_DIR%build.py" --repo-root "%REPO_ROOT%" %*
exit /b %ERRORLEVEL%
