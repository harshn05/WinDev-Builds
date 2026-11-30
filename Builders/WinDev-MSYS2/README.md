# WinDev-MSYS2 Builder

The independent WinDev-MSYS2 builder creates a fresh MSYS2 runtime for WinDev. The current configuration is a deliberately small smoke test containing:

- `axel`
- `mingw-w64-ucrt-x86_64-ntldd`

This is not yet the full scientific or development package inventory.

## Requirements

- Windows
- Python 3.11 or newer
- Internet access to download the MSYS2 installer and packages

The builder prefers the embedded Python runtime from `Builders\WinDev-Base\Build\runtime`. If it is unavailable, it falls back to `py -3` or `python`.

## Run

Run these commands from the repository root.

Preview the configured build:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd plan
```

Build a new MSYS2 runtime:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd build
```

Retain the extracted MSYS2 work directory for debugging:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd build --keep-work
```

The builder does not modify the source `WinDev-MSYS2` directory in the repository. It assembles the runtime in a separate work directory and publishes a completed build under `Build-Output\Staging`.

## What the build does

The current build process:

1. Downloads the configured MSYS2 Base SFX installer.
2. Extracts a fresh MSYS2 installation into a build-specific work directory.
3. Initializes the MSYS2 shell when configured.
4. Runs the configured full system update when enabled.
5. Installs the requested packages.
6. Queries the installed package inventory.
7. Installs the WinDev MSYS2 profile loader.
8. Validates the extracted runtime and requested packages.
9. Copies the validated runtime into a temporary staging candidate and writes its build manifest.
10. Validates the staged copy, then atomically publishes it as a timestamped completed build.

The package list is intentionally small for the current smoke test. The full package inventory will be added separately.

## Output layout

By default, output is written to `Build-Output` in the repository root:

```text
Build-Output/
├── Build-Status/
│   └── WinDev-MSYS2-<build-id>.json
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
│           └── Build-Manifest.json
└── Work/
    └── MSYS2/
        └── <build-id>/                      (removed by default)
```

Each build receives a timestamp-based ID. If an ID already exists, a numeric suffix is added.

## Build lifecycle

Persistent status records are stored in `Build-Output\Build-Status`. The status is updated as the build progresses. Possible values are:

- `building`
- `completed`
- `failed`
- `cancelled`
- `abandoned`

Staging first uses a hidden temporary directory named `.WinDev-MSYS2-<build-id>.building`. The candidate is copied and validated before a same-volume rename publishes the final timestamped directory. Only completed builds are published under the normal `WinDev-MSYS2-<build-id>` name.

If the build fails or is cancelled with Ctrl+C, the temporary staging candidate is removed and the status record is retained with the failure or cancellation reason. The extracted work directory is removed by default. Use `--keep-work` to retain it for debugging after a normally recorded success, failure, or cancellation.

## Build locking and concurrency

Build and cleanup operations share a cross-platform, non-blocking operating-system file lock:

```text
Build-Output\Locks\WinDev-MSYS2.lock
```

Only one MSYS2 build or cleanup operation can hold this lock at a time. A second build, or a cleanup attempt while a build is active, fails immediately instead of modifying active work files.

The lock file itself is intentionally persistent. Its presence does not mean a build is active. The operating system releases the lock when the owning process exits, including after an abnormal termination.

## Cleanup

Run:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd clean
```

Cleanup acquires the same lock before modifying build artifacts. It removes abandoned temporary `.building` staging candidates and individual abandoned or orphaned work directories. It does not recursively delete the entire `Work\MSYS2` tree.

Cleanup preserves:

- Completed staging builds
- Downloaded installer files
- Build logs
- Persistent build status history
- Work directories whose status records show a completed, failed, or cancelled build with `keep_work: true`

A work directory left behind by an abrupt process termination may still have status `building`. Cleanup treats that build as abandoned and removes its work directory, even when `--keep-work` had been requested, because the process did not record a terminal state.

Do not manually delete or replace the lock file while a build or cleanup operation may be running.

## Validation

The `validate` action currently validates the repository's `WinDev-MSYS2` source directory against the configured required paths and packages:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd validate
```

The build process separately validates both the extracted runtime and the staged runtime before publishing.

## Tests

From the repository root, run:

```bat
python -m unittest discover -s Builders\WinDev-MSYS2\Build\tests -v
```

The tests cover the deliberately small package configuration, profile-loader idempotency, atomic status updates, lock exclusion, cleanup behaviour, `--keep-work` preservation, staging completion markers, and protection of an already-published staging build.

A real Windows MSYS2 build is still required to verify installer extraction, system updates, package installation, and runtime integration.
