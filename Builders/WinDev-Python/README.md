# WinDev-Python Builder

Build-time tooling for the `WinDev-Python` runtime module. This builder is maintained separately from the runtime payload and follows the `Build.cmd` / `build.py` / `config` / Python package layout used by the other WinDev builders.

## Layout

```text
Builders/WinDev-Python/
├── README.md
└── Build/
    ├── Build.cmd
    ├── build.py
    ├── config/
    │   ├── runtime.toml
    │   └── packages.toml
    ├── tests/
    └── windev_python/
```

## Requirements

- Windows x64.
- Internet access to the official WinPython GitHub releases and asset URLs.
- `7z.exe`, normally provided by WinDev-Base under `WinDev-Base/_Tools` or available on `PATH`.
- The WinDev-Base embedded Python runtime, or Python 3.11+ available through `py.exe` / `python.exe`.

## Commands

Run from the repository root:

```bat
Builders\WinDev-Python\Build\Build.cmd plan
Builders\WinDev-Python\Build\Build.cmd build
Builders\WinDev-Python\Build\Build.cmd validate
Builders\WinDev-Python\Build\Build.cmd clean
```

- `plan` performs live release discovery and displays the selected runtime, checksum and required packages. It does not download the archive.
- `build` downloads and verifies the archive, extracts it into isolated work space, normalizes the WinPython layout, upgrades pip, installs required packages, validates the runtime and publishes a staged build.
- `validate` selects the newest internally consistent completed build from `Build-Output\Staging` and validates that staged runtime. It does not validate the source documentation directory and does not trigger a build. Invalid newer candidates are skipped in favor of the newest older valid candidate.
- `clean` removes abandoned temporary build artifacts while preserving completed staging builds, verified downloads, logs, status history and explicitly retained work directories.

Use `--output-root D:\WinDev-Build` to select a different output location, or `--keep-work` to retain extracted archive contents for diagnosis.

## Runtime discovery and compatibility

The builder queries the official `winpython/winpython` GitHub releases API on every invocation. It ignores drafts and prereleases, selects the newest stable standard x64 Slim `.7z` release in the configured Python compatibility line, reads that release's SHA-256 from the official global checksum inventory, and verifies the downloaded archive before extraction.

No WinPython patch/build version, tag, URL or checksum is pinned in configuration. The selected exact version, release tag, download URL and verified SHA-256 are recorded in `WinDev-Python/Build-Manifest.json` for each build.

The initial compatibility line is Python 3.14 because the existing Base launcher currently sets `PYTHON_VERSION=314` and links `python314.lib`. This preserves the existing launcher contract without changing Base. The patch/build release is discovered live.

## Runtime contents and packages

The builder preserves the WinPython distribution's launchers and support directories and normalizes the interpreter directory to `python/`, matching the existing Base loader expectation. It installs exactly the required packages listed in `Build/config/packages.toml`:

- `mayavi`
- `art`
- `pyvista`
- `mkdocs-material`
- `pyside6`
- `pyinstaller`
- `pytz`

Installation is performed using the staged WinPython interpreter, never the MSYS2 Python interpreter.

## Output and lifecycle

```text
Build-Output/
├── Build-Status/          # Per-build canonical history records
├── Downloads/WinPython/   # Verified upstream archive cache
├── Locks/                 # Per-module build/clean lock
├── Logs/                  # Timestamped build logs
├── Staging/               # Published completed module builds
└── Work/WinPython/        # Temporary extraction area
```

Each build uses a unique UTC build ID and a hidden `.WinDev-Python-<build_id>.building` candidate. The candidate is validated before atomic publication to `Staging/WinDev-Python-<build_id>`. Canonical `Build-Status.json` and `Build-Manifest.json` records carry the shared schema version, module and build identity. Build history is retained under `Build-Status/`.

## Tests

Run the unit tests with a development Python from the repository root:

```bat
set "PYTHONPATH=%CD%\Builders\WinDev-Python\Build;%PYTHONPATH%"
python -m unittest discover -s Builders\WinDev-Python\Build\tests -v
```

The tests cover release asset parsing, official SHA-256 inventory parsing, lifecycle success/failure/cancellation, locking, abandoned-build cleanup, and staged-runtime validation selection. Lifecycle tests mock downloads, extraction and package installation, so they do not download WinPython or install packages.

A full runtime build is still required on Windows to verify the current upstream archive, 7-Zip extraction and package installation.
