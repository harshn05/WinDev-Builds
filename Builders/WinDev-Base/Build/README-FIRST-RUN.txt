WINDEV-BASE BUILDER
FIRST-RUN INSTRUCTIONS
======================

1. EXTRACT THE BUILDER

Keep the complete builder inside the WinDev-Builds repository.

The expected directory structure is:

WinDev-Builds
|
+-- WinDev-Base
|
+-- Builders
    |
    +-- WinDev-Base
        |
        +-- README.md
        |
        +-- Build
            |
            +-- Build.cmd
            +-- bootstrap.cmd
            +-- bootstrap.py
            +-- build.py
            +-- config
            +-- runtime
            +-- windev_build
            +-- tests\

Do not extract the Build folder separately from the repository structure.

2. REQUIREMENTS

- Windows x64.
- Internet connectivity for package downloads.
- Windows curl.exe.
- Windows tar.exe.
- WinGet for packages configured to use WinGet.
- Windows Installer (msiexec) for MSI-based packages.

No system Python, py.exe, PowerShell, pip, WinPython, or MSYS2 Python is required.

The builder uses its own embedded CPython runtime.

3. FIRST RUN

Open Command Prompt at the WinDev-Builds repository root.

Check the package plan:

Builders\WinDev-Base\Build\Build.cmd plan --repo-root "%CD%"

Validate the existing WinDev-Base module:

Builders\WinDev-Base\Build\Build.cmd validate --repo-root "%CD%"

Build WinDev-Base:

Builders\WinDev-Base\Build\Build.cmd build --repo-root "%CD%"

To use six concurrent package downloads:

Builders\WinDev-Base\Build\Build.cmd build --jobs 6 --repo-root "%CD%"

4. EMBEDDED PYTHON BOOTSTRAP

If Builders\WinDev-Base\Build\runtime\python.exe is missing, Build.cmd invokes bootstrap.cmd.

The bootstrap script:

- Downloads the pinned CPython 3.14.9 Windows AMD64 embeddable distribution from python.org.
- Uses curl.exe to download the archive.
- Uses tar.exe to extract the runtime into Builders\WinDev-Base\Build\runtime.
- Configures the Python module search path.
- Verifies the embedded Python installation.

Subsequent executions use the embedded runtime directly.

5. BUILD OUTPUT

The builder creates its output directory at the repository root:

Build-Output
|
+-- Downloads\    Persistent package download cache
+-- Logs\         Build logs
+-- Staging\      Timestamped staged modules
+-- Work\         Temporary extraction and installation files

A successful build produces:

Build-Output
+-- Staging
    +-- WinDev-Base-<timestamp>
        +-- WinDev-Base\

Review the build log and Build-Manifest.json before packaging or distributing the staged module.

6. BUILD SAFETY

- The existing WinDev-Base directory is copied into a separate staging directory.
- The original WinDev-Base directory is never modified.
- Downloaded packages are cached and verified.
- Package downloads can run concurrently.
- The staged module is validated after installation.
- Build-Manifest.json records package versions, download URLs, checksums, and results.
- Required package failures return a non-zero exit code.

7. OPTIONAL MAINTENANCE

To freeze Visual Studio Code extensions:

Builders\WinDev-Base\Build\Build.cmd freeze-vscode --repo-root "%CD%"

This downloads the selected extension versions and generates the extension lock metadata.

Normal builds use the frozen extension metadata when available.

8. RUNNING UNIT TESTS

Unit tests can be run using a separate Python 3.11+ development interpreter:

python -m unittest discover -s Builders\WinDev-Base\Build\tests -v

The embedded runtime is used for normal builder execution. A separate development interpreter is only needed to run this test command.
