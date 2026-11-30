# WinDev-MSYS2 Builder (initial smoke-test implementation)

This is a first implementation of the independent MSYS2 builder for WinDev.
It deliberately installs only two small packages:

- `axel`
- `mingw-w64-ucrt-x86_64-ntldd`

It does **not** install the full package inventory yet.

## Install into the repository

Extract this ZIP at the root of `WinDev-Builds`, preserving folders. It adds:

```text
Builders/
└── WinDev-MSYS2/
    └── Build/
```

It does not overwrite or modify `WinDev-Base` or the existing `WinDev-MSYS2` runtime directory.

## Run

From the repository root:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd plan
Builders\WinDev-MSYS2\Build\Build.cmd build
```

The builder prefers the embedded Python runtime from `Builders\WinDev-Base\Build\runtime`.
If that runtime is absent, it falls back to `py -3` or `python` (Python 3.11+ required).

Optional commands:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd clean
```

Removes only the MSYS2 builder's temporary work directory. It does not remove downloads, logs, staging output, or the existing runtime module.

## What a build does

1. Downloads the pinned official MSYS2 Base SFX release dated `2026-11-20` (about 41 MiB).
2. Caches the installer under `Build-Output\Downloads`.
3. Extracts a fresh MSYS2 installation into an isolated timestamped work directory.
4. Runs an initial login shell to initialize the installation.
5. Performs two `pacman -Syuu` update passes when enabled in `config\packages.toml`.
6. Installs only `axel` and `mingw-w64-ucrt-x86_64-ntldd`.
7. Records the complete `pacman -Q` inventory.
8. Removes downloaded pacman package archives while preserving the local package database.
9. Adds an idempotent loader to `/etc/profile` that sources the existing
   `WinDev-Base/_Toolchains/msys2-profile.sh` at runtime when `WINDEV_BASE` is set.
10. Validates the package files and stages the resulting `WinDev-MSYS2` directory.

The existing source `WinDev-MSYS2` directory is never used as a build input and is never modified. Each build starts from the SFX installer.

## Build output

```text
Build-Output/
├── Downloads/
│   └── msys2-base-x86_64-20261120.sfx.exe
├── Logs/
│   └── WinDev-MSYS2-Build.log
├── Staging/
│   └── WinDev-MSYS2-<timestamp>/
│       └── WinDev-MSYS2/
│           └── Build-Manifest.json
└── Work/
    └── MSYS2/
        └── <timestamp>/     # removed after success unless --keep-work
```

## Configuration

Edit `Build/config/packages.toml`.

The test package list is intentionally short. Do not add the full scientific
stack until the SFX extraction, update, package installation, profile integration,
validation, and WinDev launcher tests pass.

`update_system = true` follows MSYS2's recommended full system update process.
This can download more than the two requested packages because the base
environment itself may need updating. Set it to `false` only for controlled
experiments; do not use `pacman -Sy` without a full upgrade as a substitute.

## Integrity and reproducibility notes

- Installer URL is pinned to the dated `20261120` release, not a moving `latest` URL.
- SHA-256 is computed and stored in the manifest for audit/cache identification.
- The current initial implementation does not verify the upstream detached
  `.sig` file. Do not treat the recorded SHA-256 as an independently trusted
  authenticity check.
- Package versions are whatever the official MSYS2 repositories resolve at
  build time. The complete installed package inventory is preserved in the
  manifest, but repository package versions are not yet lock-pinned.
- This initial version has not yet been run on Windows. Unit tests cover config
  and profile-loader idempotency only. A real Windows smoke build is required.

## Tests

From the repository root, with Python 3.11+:

```bat
python -m unittest discover -s Builders\WinDev-MSYS2\Build\tests -v
```
