# WinDev-ToolChains Builder

The WinDev-ToolChains Builder creates an independently staged compiler module containing:

- LLVM/Clang for Windows x64 from official LLVM GitHub releases.
- MinGW-w64 UCRT, POSIX threads and SEH from WinLibs.
- Portable MSVC compiler/linker tools and Windows SDK using the upstream `portable-msvc.py` script.

The builder is separate from the runtime module. Its source, configuration, tests, download cache and working files are kept under `Builders/WinDev-ToolChains/Build` and `Build-Output`.

## Requirements

- Windows x64.
- Python 3.12 or later (required by the current upstream portable MSVC script). The builder prefers the embedded CPython runtime prepared by WinDev-Base, then falls back to `py.exe` or `python.exe` on PATH.
- Internet access.
- `zstd.exe`, `tar.exe` and 7-Zip. `zstd.exe` is searched in `WinDev-Base/_Tools`, the repository root and PATH. 7-Zip is searched in `WinDev-Base/_Tools` and PATH. Windows `tar.exe` is used for the LLVM stream extraction.
- Windows Installer (`msiexec.exe`) for the portable MSVC/SDK extraction performed by the upstream script.

Run the WinDev-Base Builder first if you want to use its portable 7-Zip and embedded Python tools.

## Commands

Run from the repository root:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd plan
Builders\WinDev-ToolChains\Build\Build.cmd build
Builders\WinDev-ToolChains\Build\Build.cmd validate
```

For a deliberately unattended build, an authorized operator can explicitly opt in to the upstream MSVC license switch:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd build --accept-msvc-license
```

The build discovers the latest stable compatible LLVM and WinLibs assets at build time. Their official SHA-256 digests are required and verified before extraction.

Optional MSVC version selection:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd build --vs 2026 --msvc-version 14.52 --sdk-version 28000
```

Omit `--msvc-version` and `--sdk-version` to let the upstream portable MSVC script select its latest stable versions. The `--vs` channel defaults to `latest`.

Validate another module directory:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd validate --module-dir "D:\WinDev\WinDev-ToolChains"
```

Keep temporary extraction work for diagnostics:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd build --keep-work
```

## MSVC license awareness

`WinDev-ToolChains/accept_license_for_msvc.txt` is copied into the runtime module solely as an informational notice. It is **not** an acceptance record, consent token, configuration file, or builder setting. Its contents are never read to infer acceptance.

By default, the builder runs the upstream `portable-msvc.py` script without `--accept-license`. The upstream script displays Microsoft's Visual Studio license URL and asks the user an interactive Y/N question. Answering No stops the build before the larger LLVM and MinGW archives are downloaded and does not publish an MSVC runtime.

For an unattended build, the person invoking the builder may explicitly supply `--accept-msvc-license`. This opt-in forwards `--accept-license` to the upstream script and bypasses its interactive question. Use this option only after reviewing the Microsoft terms and confirming that you are authorized to accept them for the intended installation. The builder cannot determine or grant that authority. The choice is recorded in `Build-Manifest.json`.

The builder checks that the downloaded upstream script still contains both the expected interactive prompt and the `--accept-license` option. If that interface changes or disappears, the MSVC step stops for manual review.

## Build output

```text
Build-Output/
├── Downloads/WinDev-ToolChains/
│   ├── LLVM/
│   ├── MinGW/
│   └── MSVC/
├── Logs/
├── Work/
└── Staging/
    └── WinDev-ToolChains-<timestamp>/
        ├── BUILD-STATUS.json
        └── WinDev-ToolChains/
            ├── clang/
            ├── mingw64/
            ├── msvc/
            ├── README.md
            ├── accept_license_for_msvc.txt
            └── Build-Manifest.json
```

The LLVM `.tar.zst` is decompressed as a stream into `tar.exe`; the builder does not create a full intermediate `.tar` file. MinGW and LLVM extracted payloads are moved into staging on the same output volume. The MSVC bootstrap keeps its own downloaded CAB/MSI cache under `Build-Output/Downloads/WinDev-ToolChains/MSVC/runner/downloads` and moves only the generated `msvc` directory into staging.

The source `WinDev-ToolChains` directory is not modified and its extracted toolchains are not copied. Only its README and informational MSVC license notice are carried into the staged module.

## Manifest

`Build-Manifest.json` records release tags, upstream URLs, archive SHA-256 hashes, downloaded versions, the hash of the portable MSVC bootstrap script, detected compiler versions, MSVC toolset versions, Windows SDK versions, and validation results.

The license-notice section records that the notice was not interpreted as acceptance, whether the explicit CLI opt-in was used, and whether the upstream `--accept-license` flag was passed. Without the explicit opt-in, the builder keeps the interactive prompt.

## Testing

```bat
python -m unittest discover -s Builders\WinDev-ToolChains\Build\tests -v
```

A unit-test pass validates builder logic and expected layouts. It does not replace a full Windows build and compiler smoke test.


**LLVM extraction memory:** The selected LLVM archive requires a 1 GiB Zstandard window. The builder invokes the decoder with `--long=30`; plan for approximately 1 GiB of decoder window memory during extraction.
