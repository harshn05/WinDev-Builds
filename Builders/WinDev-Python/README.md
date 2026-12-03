# WinDev-Python Builder

Build-time tooling for the `WinDev-Python` runtime module. The builder resolves its Python version from the MSYS2 UCRT64 repository and selects the matching WinPython distribution.

## Commands

Run from the repository root:

```bat
Builders\WinDev-Python\Build\Build.cmd plan
Builders\WinDev-Python\Build\Build.cmd plan --full
Builders\WinDev-Python\Build\Build.cmd build
Builders\WinDev-Python\Build\Build.cmd build --full
Builders\WinDev-Python\Build\Build.cmd validate
Builders\WinDev-Python\Build\Build.cmd clean
```

- Default `build` is **minimal**: matching WinPython `dot` archive, upgrade pip, install no additional pip packages.
- `build --full` selects the matching WinPython `slim` archive, upgrades pip, and installs every package in `Build/config/packages.toml`.
- `plan` performs live MSYS2 and WinPython release discovery without downloading the archive.
- `validate` validates the newest completed staged build using its recorded mode and exact Python version.
- `clean` removes abandoned temporary build artifacts while preserving completed staging builds, verified downloads, logs, status history and explicitly retained work directories.

Use `--output-root D:\WinDev-Build` to select a different output location, or `--keep-work` to retain extracted archive contents for diagnosis.

## Version and asset discovery

The builder reads the current package version for `mingw-w64-ucrt-x86_64-python` from the official MSYS2 UCRT64 package page. The MSYS2 package release suffix (for example, `-4`) is not part of the Python version.

It then queries the official WinPython GitHub releases API and requires an exact Python major/minor/micro match:

- Minimal: `WinPython64-<version>dot.zip`
- Full: `WinPython64-<version>slim.7z`

Drafts, prereleases, free-threaded variants, mismatched Python versions, and unsupported archive formats are excluded. The SHA-256 is read from WinPython's official checksum inventory and verified after download. If MSYS2's version cannot be read, or the matching WinPython variant/checksum is unavailable, the build fails rather than silently selecting a different Python version.

No Python patch version, WinPython release, URL or checksum is pinned in configuration. The resolved MSYS2 package version, WinPython version, variant, asset URL and checksum are recorded in `WinDev-Python/Build-Manifest.json`.

## Runtime contents and packages

The builder preserves the selected WinPython distribution's files and normalizes the interpreter directory to `python/`, matching the existing WinDev-Base launcher expectation.

The full package list remains in `Build/config/packages.toml`:

- `mayavi`
- `art`
- `pyvista`
- `mkdocs-material`
- `pyside6`
- `pyinstaller`
- `pytz`

Packages are installed using the staged WinPython interpreter, never the MSYS2 Python interpreter. Minimal mode does not install any of these packages.

## Output and lifecycle

```text
Build-Output/
├── Build-Status/
├── Downloads/WinPython/
├── Locks/
├── Logs/
├── Staging/
└── Work/WinPython/
```

Each build uses a unique UTC build ID and a hidden `.WinDev-Python-<build_id>.building` candidate. The candidate is validated before atomic publication to `Staging/WinDev-Python-<build_id>`. Canonical build status and manifest records identify the build mode and actual package installation list.

## Tests

Run from the repository root:

```bat
set "PYTHONPATH=%CD%\Builders\WinDev-Python\Build;%PYTHONPATH%"
python -m unittest discover -s Builders\WinDev-Python\Build\tests -v
```

Tests cover MSYS2 version parsing, WinPython asset selection/checksum parsing, and build lifecycle behavior. Lifecycle tests mock network access, downloads, extraction and pip operations.
