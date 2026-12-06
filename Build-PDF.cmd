@echo off
setlocal
cd /d "%~dp0"

echo.
echo ==========================================
echo       WinDev Documentation PDF
echo ==========================================
echo.

echo [1/4] Installing documentation dependencies...
python -m pip install -r requirements-docs.txt
if errorlevel 1 goto :error

python -m pip install -r requirements-docs-pdf.txt
if errorlevel 1 goto :error

echo.
echo [2/4] Ensuring Playwright Chromium is installed...
python -m playwright install chromium
if errorlevel 1 goto :error

echo.
echo [3/4] Staging documentation...
python tools/docs/build_docs.py
if errorlevel 1 goto :error

python tools/docs/generate_pdf_timestamp.py
if errorlevel 1 goto :error

echo.
echo [4/4] Generating consolidated PDF...
set "MKDOCS_EXPORTER_PDF=true"

python -m mkdocs build --strict
if errorlevel 1 goto :error

if not exist "site\pdf\WinDev-Documentation.pdf" goto :missing

echo.
echo ==========================================
echo SUCCESS: PDF generated.
echo ==========================================
echo.
echo Output:
echo site\pdf\WinDev-Documentation.pdf
echo.
exit /b 0

:missing
echo.
echo ERROR: PDF build completed but expected output was not found:
echo site\pdf\WinDev-Documentation.pdf
echo.
exit /b 1

:error
echo.
echo ERROR: Documentation PDF generation failed.
echo.
exit /b 1
