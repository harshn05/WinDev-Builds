# WinDev-ToolChains Builder

The WinDev-ToolChains Builder creates an independently staged Windows x64 compiler module containing:

- MinGW-w64 UCRT, POSIX threads and SEH from WinLibs.
- Portable MSVC compiler/linker tools and Windows SDK using the upstream `portable-msvc.py` script.
- Optional LLVM/Clang for Windows x64 from official LLVM GitHub releases.

The builder supports two build modes:

| Component | Default / Minimal | Full (`--full`) |
|---|:---:|:---:|
| MinGW-w64 | Yes | Yes |
| Portable MSVC | Yes | Yes |
| Windows SDK | Yes | Yes |
| LLVM/Clang | No | Yes |

The default build installs MinGW-w64 and MSVC with the Windows SDK. LLVM/Clang is not discovered, downloaded, extracted or validated in minimal mode. Use `--full` to include LLVM/Clang and build the complete toolchain set.

The builder is separate from the runtime module. Its source, configuration, tests, download cache and working files are kept under `Builders/WinDev-ToolChains/Build` and `Build-Output`.

## Requirements

- Windows x64.
- Python 3.12 or later (required by the current upstream portable MSVC script). The builder prefers the embedded CPython runtime prepared by WinDev-Base, then falls back to `py.exe` or `python.exe` on PATH.
- Internet access.
- `zstd.exe`, `tar.exe` and 7-Zip. `zstd.exe` is searched in `WinDev-Base/_Tools`, the repository root and PATH. 7-Zip is searched in `WinDev-Base/_Tools` and PATH. Windows `tar.exe` is used for LLVM stream extraction in full mode.
- Windows Installer (`msiexec.exe`) for the portable MSVC/SDK extraction performed by the upstream script.

Run the WinDev-Base Builder first if you want to use its portable 7-Zip and embedded Python tools.

## Commands

Run from the repository root:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd plan
Builders\WinDev-ToolChains\Build\Build.cmd plan --full

Builders\WinDev-ToolChains\Build\Build.cmd build
Builders\WinDev-ToolChains\Build\Build.cmd build --full

Builders\WinDev-ToolChains\Build\Build.cmd validate
Builders\WinDev-ToolChains\Build\Build.cmd validate --full

Builders\WinDev-ToolChains\Build\Build.cmd clean
```

`plan` discovers the releases required by the selected mode without downloading archives. Minimal mode discovers the current compatible WinLibs release for MinGW and skips LLVM release discovery. Full mode additionally discovers the current compatible LLVM release.

`build` stages a new runtime candidate, prepares MSVC, downloads and verifies the selected upstream assets, extracts the selected toolchains, validates the compiler environment, writes the manifest and publishes the candidate atomically. Minimal mode builds MinGW and MSVC; full mode also builds LLVM/Clang.

`validate` selects the newest structurally valid completed staged build. Candidate selection checks lifecycle records, staging metadata, manifest consistency and the presence of the module directory. It does not run compiler validation while searching for a candidate or fall back to an older candidate if compiler validation subsequently fails.

By default, `validate` checks the minimal toolchain set in the selected build. Use `validate --full` to require LLVM/Clang in that build; it does not search older builds for a full-mode candidate. Use `validate --module-dir "D:\path\to\WinDev-ToolChains"` to validate an explicitly selected directory without lifecycle discovery.

`clean` removes abandoned candidate and work artifacts only; it preserves downloads (including the persistent MSVC runner cache), logs, status history, completed staging builds and `--keep-work` directories.

For a deliberately unattended build, an authorized operator can explicitly opt in to the upstream MSVC license switch:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd build --accept-msvc-license
```

Add `--full` as well if LLVM/Clang is required:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd build --full --accept-msvc-license
```

The builder discovers the latest stable compatible WinLibs asset at build time. In full mode, it also discovers the latest stable compatible LLVM asset. Official SHA-256 digests are required and verified before extraction.

Optional MSVC version selection:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd build --vs 2026 --msvc-version 14.52 --sdk-version 28000
```

Omit `--msvc-version` and `--sdk-version` to let the upstream portable MSVC script select its latest stable versions. The `--vs` channel defaults to `latest`.

Keep temporary extraction work for diagnostics:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd build --keep-work
```

Combine with `--full` when diagnosing LLVM extraction:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd build --full --keep-work
```

## MSVC license awareness

`WinDev-ToolChains/accept_license_for_msvc.txt` is copied into the runtime module solely as an informational notice. It is **not** an acceptance record, consent token, configuration file, or builder setting. Its contents are never read to infer acceptance.

By default, the builder runs the upstream `portable-msvc.py` script without `--accept-license`. The upstream script displays Microsoft's Visual Studio license URL and asks the user an interactive Y/N question. Answering No stops the build and does not publish an MSVC runtime.

For an unattended build, the person invoking the builder may explicitly supply `--accept-msvc-license`. This opt-in forwards `--accept-license` to the upstream script and bypasses its interactive question. Use this option only after reviewing the Microsoft terms and confirming that you are authorized to accept them for the intended installation. The builder cannot determine or grant that authority. The choice is recorded in `Build-Manifest.json`.

The builder checks that the downloaded upstream script still contains both the expected interactive prompt and the `--accept-license` option. If that interface changes or disappears, the MSVC step stops for manual review.

## Build output

```text
Build-Output/
├── Downloads/WinDev-ToolChains/
│   ├── LLVM/                     # Used by full mode
│   ├── MinGW/
│   └── MSVC/                     # Persistent portable-msvc runner/download cache
├── Locks/WinDev-ToolChains.lock
├── Build-Status/                 # Per-build lifecycle history
├── Logs/
├── Work/WinDev-ToolChains-<build-id>/
└── Staging/
    ├── .WinDev-ToolChains-<build-id>.building/  # Private candidate
    └── WinDev-ToolChains-<build-id>/            # Atomically published
        ├── Build-Status.json
        └── WinDev-ToolChains/
            ├── clang/              # Present in full mode only
            ├── mingw64/
            ├── msvc/
            ├── ThirdPartyNotices/
            │   ├── component-inventory.json
            │   └── THIRD-PARTY-NOTICES.md
            ├── README.md
            ├── accept_license_for_msvc.txt
            └── Build-Manifest.json
```

The builder generates `ThirdPartyNotices/` inside the staged runtime candidate. It contains the component inventory and consolidated third-party notices for the components included in the selected build mode.

In full mode, the LLVM `.tar.zst` is decompressed as a stream into `tar.exe`; the builder does not create a full intermediate `.tar` file. MinGW and LLVM extracted payloads are moved into staging on the same output volume. In minimal mode, the LLVM download and extraction steps are skipped entirely.

The MSVC bootstrap keeps its own downloaded CAB/MSI cache under `Build-Output/Downloads/WinDev-ToolChains/MSVC/runner/downloads` and moves only the generated `msvc` directory into the candidate. The source `WinDev-ToolChains` directory is not modified and its extracted toolchains are not copied. Only its README and informational MSVC license notice are carried into the staged module.

## Manifest and lifecycle records

`Build-Manifest.json` records schema version, module identity, build ID/status, build mode, release tags, upstream URLs, archive SHA-256 hashes, downloaded versions, the hash of the portable MSVC bootstrap script, detected compiler versions, MSVC toolset versions, Windows SDK versions, validation results, and the licence-notice decision. LLVM release and compiler details are recorded only when LLVM/Clang is included in the build.

The staging root contains `Build-Status.json`; a matching history record is stored under `Build-Output/Build-Status`.

The builder uses a non-blocking per-module lock, unique UTC build IDs, isolated candidate staging, and an atomic directory rename for publication. Failed and cancelled builds are recorded in history and do not publish a completed staging directory.

## Testing

```bat
python -m unittest discover -s Builders\WinDev-ToolChains\Build\tests -v
```

Unit tests cover archive handling, download-script behaviour, MSVC consent and validation, plus lifecycle success, failure, cancellation, locking, cleanup and staged-build validation. They mock downloads and compiler extraction. A full Windows build and compiler smoke test remain separate integration checks.

**LLVM extraction memory:** In full mode, the selected LLVM archive requires a 1 GiB Zstandard window. The builder invokes the decoder with `--long=30`; plan for approximately 1 GiB of decoder window memory during extraction.
