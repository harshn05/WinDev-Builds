# WinDev Packager

The WinDev Packager creates distributable ISO images and Zstandard-compressed ISO archives for the five WinDev runtime modules.

It is a standalone packaging step. It operates on the prepared module directories inside `Packager/` and does not use the root-level `Deploy.ps1` staging-path configuration.

## Contents

| File | Purpose |
|---|---|
| `mkisozst-oscdimg.cmd` | Command prompt entry point for ISO creation and compression |
| `mkisozst-oscdimg.ps1` | Packaging implementation, including incremental change detection |
| `checkgen.cmd` | Generates SHA-256 checksums for the complete set of ISO and Zstandard outputs |
| `oscdimg.exe` | Creates ISO images |
| `zstd.exe` | Compresses ISO images using Zstandard |

## Expected directory layout

Place the five prepared module directories directly inside `Packager/`:

```text
Packager/
├── WinDev-Base/
├── WinDev-MSYS2/
├── WinDev-Python/
├── WinDev-ToolChains/
├── WinDev-DotNet/
├── mkisozst-oscdimg.cmd
├── mkisozst-oscdimg.ps1
├── checkgen.cmd
├── oscdimg.exe
└── zstd.exe
```

The module directories must contain the completed runtime builds you intend to distribute. The packager reads these directories as its input; it does not build or assemble the modules.

## Create the distribution archives

Run the following from a Command Prompt:

```cmd
Packager\mkisozst-oscdimg.cmd
```

The command file launches the PowerShell implementation. For each module, the packager:

1. Creates an ISO image using `oscdimg.exe`.
2. Compresses the ISO using Zstandard level 3.
3. Tests the compressed archive with `zstd.exe -t`.
4. Publishes the new ISO and `.iso.zst` output after the compression test succeeds.

The output files are written beside the corresponding module directories:

```text
Packager/
├── WinDev-Base.iso
├── WinDev-Base.iso.zst
├── WinDev-MSYS2.iso
├── WinDev-MSYS2.iso.zst
├── WinDev-Python.iso
├── WinDev-Python.iso.zst
├── WinDev-ToolChains.iso
├── WinDev-ToolChains.iso.zst
├── WinDev-DotNet.iso
└── WinDev-DotNet.iso.zst
```

Both formats are generated. The compressed `.iso.zst` files are the distribution files intended for the GitHub release section.

## Incremental packaging

The packager keeps one metadata manifest per module in `.win-dev-manifests/`. It compares each source directory with its previous manifest and rebuilds only when a change is detected or an expected output is missing.

Change detection uses file metadata:

- Relative file path
- File size
- Last-write time in UTC

It does not calculate content hashes for source files. A file changed in a way that leaves all three metadata values unchanged may not be detected.

### First run with existing archives

When a module has no manifest but both its `.iso` and `.iso.zst` files already exist, the packager creates a baseline manifest and retains those archives, assuming they are current. It does not rebuild that module on that run.

Review this behavior before relying on pre-existing archives as release outputs. To force a fresh build, remove the relevant module manifest from `.win-dev-manifests/` and remove the corresponding existing ISO and `.iso.zst` files before running the packager.

## Generate SHA-256 checksums

After all five modules have been packaged successfully, run:

```cmd
Packager\checkgen.cmd
```

The script requires all ten output files: one `.iso` and one `.iso.zst` for each module. It computes their SHA-256 hashes and writes the results to:

```text
Packager\checksum.txt
```

The checksum file is generated in a simple filename/hash format. Run the script again whenever any packaged output changes.

## Run WinDev from the packaged distribution

`WinDev.exe` is the runtime launcher. Copy the launcher built from `WinDevLauncherBuilder/WinDev.exe` into the distribution location, beside the extracted module directories or the module ISO files.

`WinDev-Base` is the entry-point module and must be available as either an extracted directory or an ISO for the launcher to start. Keep the launcher and module payloads together in the expected layout when preparing the distribution.

## Requirements

- Windows
- `oscdimg.exe` and `zstd.exe` in the `Packager/` directory
- All five prepared WinDev module directories
- PowerShell available on the system

## Release checklist

Before publishing a distribution:

- [ ] Confirm all five module directories contain the intended builds.
- [ ] Run `mkisozst-oscdimg.cmd` and confirm it completes without errors.
- [ ] Confirm all five `.iso.zst` files exist.
- [ ] Run `checkgen.cmd` after packaging is complete.
- [ ] Include `checksum.txt` with the release files.
- [ ] Include `WinDev.exe` in the distribution layout.
- [ ] Ensure the `WinDev-Base` entry point is available.

---

The Packager is responsible only for creating distribution images and checksums. Building the runtime modules and preparing the local path-based deployment are separate steps.
