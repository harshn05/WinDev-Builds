# WinDev Packager

The WinDev Packager creates distribution images for the runtime modules produced by the WinDev builders. It selects the latest available staged build for each module, creates an ISO image and a Zstandard-compressed archive, and assembles the release payload.

The Packager is independent of the root-level `Deploy.ps1` workflow. `Deploy.ps1` prepares a local, path-based WinDev deployment; the Packager creates distributable release artifacts.

## Overview

The packaging workflow is:

1. Locate the latest staged build of each module under `Build-Output/Staging/`.
2. Require `WinDev-Base`; process the other modules when their staged builds are available.
3. Package only the module payload directory, excluding staging-level metadata such as `Build-Status.json`.
4. Create an ISO and a `.iso.zst` archive for each available module.
5. Copy `WinDev.exe` into the release directory.
6. Generate SHA-256 checksums for the launcher and all generated module archives.

## Repository layout

```text
WinDev-Builds/
├── Build-Output/
│   └── Staging/
│       ├── WinDev-Base-<timestamp>/
│       │   ├── WinDev-Base/
│       │   └── Build-Status.json
│       ├── WinDev-Python-<timestamp>/
│       │   └── WinDev-Python/
│       └── ...
│
├── WinDevLauncherBuilder/
│   └── WinDev.exe
│
└── Packager/
    ├── bootstrap.py
    ├── mkisozst-oscdimg.cmd
    ├── mkisozst-oscdimg.ps1
    ├── checkgen.cmd
    ├── .tools/                  # downloaded local tools; Git-ignored
    ├── .win-dev-manifests/      # incremental build metadata; Git-ignored
    └── release/                 # generated release payload; Git-ignored
```

Each timestamped staging directory is a build wrapper. The module payload is the child directory whose name matches the module name. The wrapper itself is not used as the ISO source.

## Requirements

- Windows
- Python 3.10 or later
- WinGet, supplied by Microsoft App Installer, when OSCDIMG is not already available
- PowerShell
- Access to download the required tools when they are not already installed

The bootstrap prepares the external packaging tools automatically:

| Tool | How it is obtained | Local handling |
|---|---|---|
| OSCDIMG | Installed through WinGet using package ID `Microsoft.OSCDIMG` | Uses the installed executable; it is not copied into the repository |
| Zstandard CLI | Downloaded from the official `facebook/zstd` GitHub release | Extracted under `Packager/.tools/zstd/` |

If OSCDIMG is already discoverable in `PATH`, a Windows ADK Deployment Tools location, or a common WinGet package location, the bootstrap reuses it. If WinGet is unavailable or installation fails, the bootstrap stops with an error.

The Packager does not commit these third-party executables. Its `.tools/` directory is local and ignored by Git.

## Run the Packager

From the repository root, run:

```cmd
python Packager\bootstrap.py
```

The bootstrap checks for the required tools, installs or downloads anything missing, verifies that the executables can be found, and launches `mkisozst-oscdimg.ps1`.

The lower-level command wrapper can also be used when the tools are already available:

```cmd
Packager\mkisozst-oscdimg.cmd
```

The PowerShell script accepts executable paths from the bootstrap through the `WINDEV_OSCDIMG` and `WINDEV_ZSTD` environment variables. It retains a local `Packager/oscdimg.exe` and `Packager/zstd.exe` fallback for manual use.

## Staged build selection

The Packager reads from:

```text
Build-Output/Staging/
```

For each module, it selects the lexicographically newest staging directory whose name begins with the module name followed by a hyphen. It does not validate the timestamp or inspect the staging build status.

```text
WinDev-Base-<timestamp>/
WinDev-MSYS2-<timestamp>/
WinDev-Python-<timestamp>/
WinDev-ToolChains-<timestamp>/
WinDev-DotNet-<timestamp>/
```

The selected build must contain its corresponding payload directory, for example:

```text
Build-Output/Staging/
└── WinDev-Base-20261203-205405-792824/
    ├── WinDev-Base/       # ISO source
    └── Build-Status.json  # not packaged
```

### Required and optional modules

`WinDev-Base` is mandatory. If no staged Base build or no `WinDev-Base` payload directory is found, packaging stops with an error.

The other modules are optional:

- `WinDev-MSYS2`
- `WinDev-Python`
- `WinDev-ToolChains`
- `WinDev-DotNet`

When an optional module is absent, the script reports it as `SKIPPED` and does not create its ISO or `.iso.zst` archive. Any stale ISO/ZST pair and metadata manifest for that missing module are removed so the release directory does not accidentally retain artifacts from an older build.

## Release output

All distributable files are written to:

```text
Packager/release/
├── WinDev.exe
├── WinDev-Base.iso
├── WinDev-Base.iso.zst
├── WinDev-Python.iso
├── WinDev-Python.iso.zst
└── checksum.txt
```

The example shows a run where only Base and Python are available. The actual contents depend on the staged modules.

For each available module, the Packager:

1. Creates an ISO using OSCDIMG.
2. Compresses the ISO using Zstandard level 3.
3. Tests the compressed archive using `zstd -t`.
4. Publishes the ISO and `.iso.zst` files only after the compressed archive passes the integrity test.

Both ISO and compressed outputs are retained in `release/`. The `.iso.zst` files are the compressed distribution artifacts intended for the GitHub Releases page. The ISO files are also retained for users who prefer an uncompressed image.

### Launcher

The Packager copies:

```text
WinDevLauncherBuilder/WinDev.exe
```

to:

```text
Packager/release/WinDev.exe
```

The launcher is refreshed on every packaging run, even when all module archives are unchanged. The launcher source must exist; otherwise, the packaging script stops with an explicit error.

`WinDev-Base` is the launcher entry point. Keep `WinDev.exe` alongside the module ISO files in the release payload.

### SHA-256 checksums

At the end of the packaging run, the script automatically creates:

```text
Packager/release/checksum.txt
```

The file contains a SHA-256 hash for:

- `WinDev.exe`
- Every module `.iso` file present in the release directory
- Every module `.iso.zst` file present in the release directory

Missing optional modules are simply absent from the checksum inventory. You do not need to run a separate checksum command after the normal bootstrap workflow.

The standalone `checkgen.cmd` helper is retained for manual checksum generation. It follows the legacy all-modules workflow and expects both ISO and `.iso.zst` files for all five modules to be present. For optional-module packaging, rely on the automatic checksum generation in `mkisozst-oscdimg.ps1`.

## Incremental packaging

The Packager maintains one metadata manifest per module in:

```text
Packager/.win-dev-manifests/
```

It compares the selected module payload with the previous manifest and rebuilds only when a change is detected or an expected output is missing.

Change detection uses:

- Relative file path
- File size
- Last-write time in UTC

It does not calculate content hashes for source files. A change that leaves all three metadata values unchanged may not be detected.

The manifest is updated only after the ISO has been created, compressed, verified, and published successfully. A failed module build is therefore eligible for retry on the next run.

### Existing archives without a manifest

If a module has no manifest but both its ISO and `.iso.zst` files already exist in `release/`, the script creates a baseline manifest and retains the existing archives, assuming they are current. It does not rebuild that module during that run.

To force a rebuild, remove that module's manifest from `.win-dev-manifests/` and remove its existing ISO and `.iso.zst` files from `release/` before running the Packager.

## Release checklist

Before publishing a release:

- [ ] Confirm that the intended staged `WinDev-Base` build exists.
- [ ] Confirm that any optional modules intended for this release have staged builds.
- [ ] Run `python Packager\bootstrap.py` and confirm it completes without errors.
- [ ] Confirm that `release/` contains `WinDev.exe`.
- [ ] Confirm that each intended module has both `.iso` and `.iso.zst` outputs.
- [ ] Confirm that `release/checksum.txt` was generated.
- [ ] Verify that the release assets and checksum file correspond to the same packaging run.
- [ ] Upload the intended `.iso.zst` files, `WinDev.exe`, and `checksum.txt` to the GitHub Release. Retain or publish the `.iso` files as appropriate.

## Separation of responsibilities

- **Builders** create the runtime module builds in `Build-Output/Staging/`.
- **Deploy** prepares a local path-based deployment by configuring references to staged modules.
- **Packager** converts staged module payloads into ISO and Zstandard distribution artifacts and assembles the release directory.

The Packager does not build the runtime modules and does not modify the staging directories.
