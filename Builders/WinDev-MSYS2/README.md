# WinDev-MSYS2 Builder

The WinDev-MSYS2 builder creates a fresh MSYS2 UCRT64 development environment for WinDev. The package inventory is based on the original `WinDev-MSYS2` setup instructions, expanded into concrete package names so the builder can verify every requested package.

The current manifest contains **96 explicit package targets**: 13 MSYS utilities and 83 UCRT64 packages.

## Requirements

- Windows
- Python 3.11 or newer
- Internet access to download the MSYS2 installer and packages
- Several gigabytes of free disk space for the complete runtime, temporary extraction, staging copy, and persistent package cache
- A Windows filesystem supporting directory junctions for the temporary cache link (NTFS is recommended)

The builder prefers the embedded Python runtime from `Builders\WinDev-Base\Build\runtime`. If it is unavailable, it falls back to `py -3` or `python`.

## Run

Run commands from the repository root.

Preview the default minimal build, or include `--full` to preview the complete build:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd plan
Builders\WinDev-MSYS2\Build\Build.cmd plan --full
```

Build a minimal MSYS2 runtime (base installation, initialization, and two system-update passes):

```bat
Builders\WinDev-MSYS2\Build\Build.cmd build
```

Build the complete WinDev MSYS2 environment with all 96 configured package targets and integrations:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd build --full
```

Retain the extracted MSYS2 work directory for debugging:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd build --keep-work
```

Minimal mode skips configured package installation, ITK/HDF5 patches, MINC2 runtime correction, ~~and the WinDev profile loader~~. Full mode performs the existing 96-package workflow and all integrations. Both modes run the existing two `pacman --noconfirm -Syuu` system-update passes. The builder does not modify the source `WinDev-MSYS2` directory in the repository. It assembles the runtime in a separate work directory and publishes a completed build under `Build-Output\Staging`.

## Package inventory

The package list is maintained in `Build\config\packages.toml`.

### MSYS utilities

`axel`, `make`, `tree`, `bc`, `bison`, `diffutils`, `dos2unix`, `flex`, `m4`, `patch`, `sharutils`, `zip`, and `unrar`.

### UCRT64 packages

Scientific and numerical libraries, visualization, image processing, development libraries, compilers, IDEs, and tooling include:

- VTK, ITK, muParser, Armadillo, Eigen3, OpenCV, OpenSlide, Octave
- ADIOS2, SEACAS, PROJ, gl2ps, ANARI SDK, OpenVR
- GCC, Fortran, Clang, LLVM OpenMP, UCRT64 toolchain components
- Qt6 modules, Qt Creator, CMake GUI, Code::Blocks, Graphviz, Doxygen
- Boost, CLI11, ExprTk, nlohmann/json, GoogleTest, UTF8-CPP
- Git GUI, wxWidgets, PuTTY, UPX, ntldd, and Ninja

The `mingw-w64-ucrt-x86_64-toolchain` group is expanded into its concrete package members. The Qt6 group is also expanded into explicit modules, excluding `mingw-w64-ucrt-x86_64-qt6-doc`. The docs package is intentionally omitted because it is very large and was explicitly removed in the previous manual setup. The `wxwidgets3.2` virtual target is represented by its concrete provider, `mingw-w64-ucrt-x86_64-wxwidgets3.2-msw`.

Ninja is included explicitly because the WinDev MSYS2 profile uses the `CodeBlocks - Ninja` CMake generator.

All package versions are taken from the current MSYS2 repositories at build time. The installer itself is pinned, but repository packages are rolling updates. Pacman also installs each requested package's dependencies, so the total installed package inventory will be larger than these 96 requested targets.

## Download tuning and persistent package cache

The builder uses a package cache shared across builds:

```text
Build-Output\Cache\MSYS2\pkg
```

The cache directory is derived from the selected `Build-Output` root and the relative `build.package_cache_dir` setting in `Build\config\packages.toml`. No repository path, drive letter, username, or absolute cache path is hardcoded. `--output-root` also relocates the cache under the selected output root.

At build time, the builder:

1. Creates the persistent cache directory if needed.
2. Creates a temporary Windows directory junction inside the extracted MSYS2 root. The junction points to the dynamically resolved cache directory, even when the repository or output path contains spaces.
3. Temporarily overrides `CacheDir`, `ParallelDownloads`, and `DisableDownloadTimeout` in the extracted MSYS2 `etc/pacman.conf`. `CacheDir` uses the stable, space-free MSYS2 path `/var/cache/windev-package-cache/pkg`; it never contains a Windows drive, username, or repository path.
4. Runs initialization, system updates, and package installation with that configuration and junction active.
5. Restores the original `pacman.conf` byte-for-byte and removes the temporary junction before proceeding with post-install integration.

The default tuning is `ParallelDownloads = 2` to reduce bursts against rate-limited mirrors, and `DisableDownloadTimeout` to avoid aborting a transfer solely because throughput remains below pacman's low-speed threshold. Disabling the low-speed timeout can make a genuinely stalled connection wait longer; it does not bypass HTTP 429 rate limits. The settings are configurable in `packages.toml`.

Downloaded package archives remain in the external cache after successful, failed, or cancelled builds. The cache is not copied into the completed MSYS2 runtime, and no machine-specific cache path is embedded in the staged `pacman.conf`.

Pacman can reuse cached archives when the exact package version required by the current repository metadata is already present. Because MSYS2 repositories are rolling, a later build may still need newer package versions. The cache is intentionally not pruned automatically.

## ITK/HDF5 CMake metadata patches

After pacman installs the package inventory, the builder automatically applies the three ITK/HDF5 compatibility patches documented in [`WinDev-MSYS2/ITK_MSYS2_HDF5_Patches_README.md`](../../WinDev-MSYS2/ITK_MSYS2_HDF5_Patches_README.md).

The patches update these installed files:

| Installed file | Replacement count |
|---|---:|
| `ucrt64/lib/cmake/ITK/ITKTargets-release.cmake` | 2 |
| `ucrt64/lib/cmake/ITK/ITKTargets.cmake` | 1 |
| `ucrt64/lib/cmake/ITK/Modules/ITKHDF5.cmake` | 1 |

They replace the exported HDF5 linker names `hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared` with the MSYS2 UCRT64 names `hdf5_cpp;hdf5;hdf5_hl`.

Before changing a file, the builder creates an adjacent `.bak` backup. Existing backups are never overwritten. The patcher preflights all three files before modifying any of them, checks the expected occurrence counts, and verifies the replacements. It is idempotent: a file already carrying the expected patch is accepted.

The detailed patch note was originally prepared against ITK `5.4.6-2`. The same three metadata fixes are still required for the current MSYS2 UCRT64 ITK package `5.4.8-1` (as of 2026-11-30). The builder is not pinned to either version: it detects the installed ITK package version for the manifest and applies the patches by matching the three expected CMake metadata signatures and occurrence counts. If a later package changes those signatures or counts, the builder fails with an actionable error rather than silently publishing a partially patched runtime. The installed ITK package version and patch results are recorded in `Build-Manifest.json`.

The patches are applied to the extracted MSYS2 runtime after package installation and before validation/staging. The `.bak` files are retained in the completed runtime for rollback. No project-specific `build.ninja` or generated response-file edits are required.

After changing installed ITK CMake metadata, existing project build directories must be discarded and CMake must be configured again. Re-running Ninja against a previously configured build tree is not sufficient.

## ITK MINC2 runtime DLL placement

The ITK package places `libitkminc2.dll` in `ucrt64/lib`, unlike the other ITK runtime DLLs, which are in `ucrt64/bin`. In the UCRT64 environment, `/ucrt64/bin` is on the runtime `PATH`, so the MINC2 DLL also needs to be available there.

The builder makes a byte-identical copy:

```text
ucrt64/lib/libitkminc2.dll       (original retained)
ucrt64/bin/libitkminc2.dll      (runtime copy)
ucrt64/lib/libitkminc2.dll.a    (link-time import library, unchanged)
```

Do **not** move or delete the original DLL in `ucrt64/lib`. ITK's exported CMake imported-target metadata can reference that exact file location, so removing it may break CMake's imported-target validation. The `.dll.a` import library also belongs in `ucrt64/lib` and is not a runtime DLL.

The builder performs this repair after the HDF5 metadata patches and before runtime validation. It verifies that the original DLL and import library exist, copies the DLL atomically, checks the copy byte-for-byte, and retains the original. Repeated runs are safe. If a different file already exists at the destination, the builder fails instead of overwriting it. The source path, destination path, copy status, and import-library path are recorded in `Build-Manifest.json`; the staged copy is verified again before publication.

## Build process

1. Download the configured official MSYS2 Base SFX installer.
2. Extract a fresh MSYS2 installation into a build-specific work directory.
3. Configure the temporary pacman download settings and persistent cache.
4. Initialize the MSYS2 shell.
5. Run two fresh-shell `pacman -Syuu` update passes.
6. Install all configured package targets in one pacman transaction.
7. Query the installed package inventory.
8. Restore the original `pacman.conf` byte-for-byte and remove the temporary cache junction when the pacman configuration context exits.
9. Apply and verify all three ITK/HDF5 CMake metadata patches, retaining `.bak` backups.
10. Copy `libitkminc2.dll` into `ucrt64/bin`, retaining the original DLL and `libitkminc2.dll.a` in `ucrt64/lib`.
11. Install the WinDev MSYS2 profile loader.
12. Validate the extracted runtime and verify all requested package targets against the pacman inventory.
13. Copy the runtime into a temporary staging candidate, verify the staged MINC2 DLL copy, and write its build manifest.
14. Validate the staged copy, then atomically publish it as a timestamped completed build.

The local pacman package database is retained in the staged runtime. The downloaded package archive cache is stored separately under `Build-Output`.

## Output layout

By default, output is written to `Build-Output` in the repository root:

```text
Build-Output/
├── Build-Status/
│   └── WinDev-MSYS2-<build-id>.json
├── Cache/
│   └── MSYS2/
│       └── pkg/                            (persistent pacman archives)
├── Downloads/
│   └── <MSYS2 installer>
├── Locks/
│   └── WinDev-MSYS2.lock
├── Logs/
│   └── WinDev-MSYS2-<build-id>.log
├── Staging/
│   ├── .WinDev-MSYS2-<build-id>.building/   (temporary candidate)
│   └── WinDev-MSYS2-<build-id>/             (completed build)
│       ├── Build-Status.json
│       └── WinDev-MSYS2/
│           ├── Build-Manifest.json
│           ├── ucrt64/bin/libitkminc2.dll                (runtime copy)
│           └── ucrt64/
│               └── lib/
│                   ├── libitkminc2.dll                   (original, retained)
│                   ├── libitkminc2.dll.a                 (import library)
│                   └── cmake/ITK/
│                       ├── ITKTargets-release.cmake.bak
│                       ├── ITKTargets.cmake.bak
│                       └── Modules/ITKHDF5.cmake.bak
└── Work/
    └── MSYS2/
        └── <build-id>/                      (removed by default)
```

Each build receives a timestamp-based ID. If an ID already exists, a numeric suffix is added.

## Build lifecycle

Persistent status records are stored in `Build-Output\Build-Status`. Possible values are `building`, `completed`, `failed`, `cancelled`, and `abandoned`.

Staging uses a hidden temporary directory named `.WinDev-MSYS2-<build-id>.building`. The candidate is copied and validated before a same-volume rename publishes the final timestamped directory. Only completed builds are published under the normal `WinDev-MSYS2-<build-id>` name.

If the build fails or is cancelled with Ctrl+C, the temporary staging candidate is removed and the status record is retained with the failure or cancellation reason. The extracted work directory is removed by default. Use `--keep-work` to retain it for debugging after a normally recorded success, failure, or cancellation. The persistent pacman cache is retained regardless of build outcome.

## Build locking and concurrency

Build and cleanup operations share a cross-platform, non-blocking operating-system file lock:

```text
Build-Output\Locks\WinDev-MSYS2.lock
```

A second build, or a cleanup attempt while a build is active, fails immediately instead of modifying active work files. The lock file itself is intentionally persistent; its presence does not mean a build is active. The operating system releases the lock when the owning process exits, including after abnormal termination.

## Cleanup

Run:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd clean
```

Cleanup acquires the same lock before modifying artifacts. It removes abandoned temporary `.building` staging candidates and individual abandoned or orphaned work directories. It preserves completed staging builds, the persistent pacman cache, downloads, logs, status history, and work directories retained with `--keep-work` after a recorded terminal build state.

The package cache is deliberately excluded from `clean`. Remove it manually only when you intentionally want to reclaim the space and accept that future builds may need to download those package archives again.

## Validation

The `validate` action currently validates the repository's `WinDev-MSYS2` source directory:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd validate
```

The build process separately validates both the extracted runtime and the staged runtime before publishing.

## Tests

From the repository root:

```bat
python -m unittest discover -s Builders\WinDev-MSYS2\Build\tests -v
```

The test suite covers the full configured package inventory, relative cache path validation, pacman configuration override and exact restoration, ITK/HDF5 patch occurrence checks and backup creation, MINC2 runtime DLL copying with source/import-library retention, idempotency and destination-collision handling, failure on missing runtime files, profile-loader idempotency, atomic status updates, lock exclusion, cleanup behaviour, `--keep-work` preservation, staging completion markers, and protection of an already-published staging build.

A full Windows MSYS2 build is still required to verify actual Windows directory-junction creation/removal, package-cache reuse, installer extraction, system updates, package installation, ITK patch application, MINC2 runtime DLL placement, and runtime integration.
