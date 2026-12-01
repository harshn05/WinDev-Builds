@echo off
setlocal EnableExtensions
set "BUILD_DIR=%~dp0"
set "REPO_ROOT=%BUILD_DIR%..\..\.."
for %%I in ("%REPO_ROOT%") do set "REPO_ROOT=%%~fI"

rem Prefer the embedded CPython runtime prepared by WinDev-Base.
set "PYTHON=%REPO_ROOT%\Builders\WinDev-Base\Build\runtime\python.exe"
if exist "%PYTHON%" goto run_builder

rem Fall back to a Python 3.12+ launcher, then PATH Python.
where py.exe >nul 2>nul
if not errorlevel 1 (
    py.exe -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>nul
    if not errorlevel 1 goto run_py
)
where python.exe >nul 2>nul
if not errorlevel 1 (
    python.exe -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>nul
    if not errorlevel 1 goto run_python
)

echo [WinDev][ERROR] Python 3.12+ was not found.
echo [WinDev] Run the WinDev-Base builder once or install Python 3.12+.
exit /b 2

:run_py
py.exe -3 "%BUILD_DIR%build.py" --repo-root "%REPO_ROOT%" %*
exit /b %ERRORLEVEL%

:run_python
python.exe "%BUILD_DIR%build.py" --repo-root "%REPO_ROOT%" %*
exit /b %ERRORLEVEL%

:run_builder
"%PYTHON%" "%BUILD_DIR%build.py" --repo-root "%REPO_ROOT%" %*
exit /b %ERRORLEVEL%
