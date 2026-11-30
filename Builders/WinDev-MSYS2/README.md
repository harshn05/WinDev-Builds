# WinDev-MSYS2 Builder

The independent MSYS2 builder currently performs a deliberately small smoke-test installation containing `axel` and `mingw-w64-ucrt-x86_64-ntldd`. It does not install the full scientific package inventory yet.

## Run

From the repository root:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd plan
Builders\WinDev-MSYS2\Build\Build.cmd build
```

The builder prefers the embedded Python runtime from `Builders\WinDev-Base\Build\runtime`. If absent, it falls back to `py -3` or `python` (Python 3.11+ required).

## Build lifecycle

Each build gets a timestamp-based ID. Persistent state records are stored in `Build-Output\Build-Status\WinDev-MSYS2-<build-id>.json`. Status values are `building`, `completed`, `failed`, `cancelled`, or `abandoned`.

Staging uses a hidden temporary folder:

```text
Build-Output\Staging\
├── .WinDev-MSYS2-<build-id>.building\  (temporary candidate)
└── WinDev-MSYS2-<build-id>\            (completed build only)
    ├── Build-Status.json
    └── WinDev-MSYS2\
        └── Build-Manifest.json
```

The candidate is copied and validated before a same-volume rename publishes the timestamped completed folder. A failed or Ctrl+C-cancelled build removes its temporary staging candidate automatically. The persistent status record is retained with the failure/cancellation reason.

The extracted work directory is removed after success, failure, or cancellation by default. Use `--keep-work` to retain it for debugging, including after a failed build:

```bat
Builders\WinDev-MSYS2\Build\Build.cmd build --keep-work
```

`--keep-work` does not preserve an incomplete staging candidate.

## Cleanup

```bat
Builders\WinDev-MSYS2\Build\Build.cmd clean
```

This removes the MSYS2 work directory and abandoned temporary `.building` staging folders, marking any `building` status records as `abandoned`. It preserves completed staging builds, downloads, logs, and status history. **Do not run `clean` while an MSYS2 build is active.**

## Tests

From the repository root, with Python 3.11+:

```bat
python -m unittest discover -s Builders\WinDev-MSYS2\Build\tests -v
```

Tests cover lifecycle state updates, cleanup, preservation of completed staging builds, `--keep-work`, and existing config/profile-loader behaviour. A real Windows MSYS2 build is still required to verify installer, update, package installation, and runtime integration.
