@echo off
setlocal EnableExtensions
set "BUILD_DIR=%~dp0"
set "REPO_ROOT=%BUILD_DIR%..\..\.."
for %%I in ("%REPO_ROOT%") do set "REPO_ROOT=%%~fI"

rem Prefer the same embedded CPython runtime used by WinDev-Base.
set "PYTHON=%REPO_ROOT%\Builders\WinDev-Base\Build\runtime\python.exe"
if exist "%PYTHON%" goto run_builder

rem Fall back to the Python launcher, then PATH Python.
where py.exe >nul 2>nul
if not errorlevel 1 (
    py.exe -3 "%BUILD_DIR%build.py" --repo-root "%REPO_ROOT%" %*
    exit /b %ERRORLEVEL%
)
where python.exe >nul 2>nul
if not errorlevel 1 (
    python.exe "%BUILD_DIR%build.py" --repo-root "%REPO_ROOT%" %*
    exit /b %ERRORLEVEL%
)

echo [WinDev][ERROR] Python 3.11+ was not found.
echo [WinDev] Run the WinDev-Base builder once to prepare its embedded Python runtime,
echo [WinDev] or install Python 3.11+ and add py.exe to PATH.
exit /b 2

:run_builder
"%PYTHON%" "%BUILD_DIR%build.py" --repo-root "%REPO_ROOT%" %*
exit /b %ERRORLEVEL%
