# WinDev-Base Builder

The **WinDev-Base Builder** is the build and maintenance system for the [WinDev-Base](../../WinDev-Base) module of [WinDev-Builds](../../).

It automates downloading, caching, extracting, installing, and validating the tools and utilities that make up the shared WinDev development environment.

The builder is maintained separately from the runtime module. This keeps build scripts, Python runtime files, tests, and temporary build infrastructure out of the distributed WinDev-Base payload.

## Repository Structure

```text
WinDev-Builds/
│
├── Builders/
│   └── WinDev-Base/
│       ├── README.md
│       └── Build/
│           ├── Build.cmd
│           ├── bootstrap.cmd
│           ├── bootstrap.py
│           ├── runtime/
│           ├── config/
│           ├── windev_build/
│           └── tests/
│
├── WinDev-Base/        # Base module
├── WinDev-MSYS2/       # MSYS2 module
├── WinDev-Python/      # Python module
├── WinDev-ToolChains/  # Toolchain module
└── WinDev-DotNet/      # .NET module
```

## What It Does

The builder:

- Starts with the existing WinDev-Base directory and creates a timestamped staging copy.
- Resolves the latest available upstream package versions.
- Downloads packages concurrently.
- Maintains a persistent download cache with SHA-256 verification.
- Extracts and installs packages using package-specific installation rules.
- Preserves existing custom configurations, wrappers, launch scripts, and user-maintained files.
- Collects selected MSYS2 utilities from official MSYS2 package repositories into `_GNU_Utils/_MSYS2`.
- Manages frozen Visual Studio Code extensions.
- Validates the staged module and audits its tool inventory.
- Generates a build manifest recording package versions, download URLs, checksums, and installation results.

The original WinDev-Base directory is never modified by the builder.

## Requirements

- Windows x64.
- Internet connectivity for package resolution and downloads.
- The included embedded CPython runtime under `Build/runtime`.
- WinGet for packages configured to use WinGet.
- 7-Zip for supported archive extraction operations. The builder can bootstrap its portable command-line tools.
- Windows Installer (`msiexec`) for MSI-based packages.

The builder uses Python's standard library. It does not depend on WinPython, MSYS2 Python, pip, or third-party Python packages.

## Usage

Run the commands from the repository root.

### Show the package plan

```cmd
Builders\WinDev-Base\Build\Build.cmd plan --repo-root "%CD%"
```

### Validate the existing Base module

```cmd
Builders\WinDev-Base\Build\Build.cmd validate --repo-root "%CD%"
```

### Build WinDev-Base

```cmd
Builders\WinDev-Base\Build\Build.cmd build --repo-root "%CD%"
```

### Build with increased download concurrency

```cmd
Builders\WinDev-Base\Build\Build.cmd build --repo-root "%CD%" --jobs 6
```

The default download concurrency is four jobs.

### Freeze Visual Studio Code extensions

```cmd
Builders\WinDev-Base\Build\Build.cmd freeze-vscode --repo-root "%CD%"
```

This is an explicit maintenance operation that resolves compatible extension versions, downloads their VSIX packages, and updates the frozen extension lock metadata.

## Build Output

Generated files are stored in `Build-Output` at the repository root by default.

```text
Build-Output/
│
├── Downloads/    # Persistent package download cache
├── Logs/         # Build logs
├── Staging/      # Timestamped staged modules
└── Work/         # Temporary extraction and installation files
```

A build is assembled in a hidden sibling candidate directory named `.WinDev-Base-<build-id>.building`. It is atomically renamed only after validation succeeds. A successful build produces a staged module at:

```text
Build-Output/
└── Staging/
    └── WinDev-Base-<timestamp>/
        └── WinDev-Base/
```

Review the build log and `Build-Manifest.json` before packaging or distributing the resulting module.

The original WinDev-Base directory remains untouched.

## Embedded Python Runtime

The builder includes the official Windows embeddable CPython distribution under `Build/runtime`.

This provides a controlled and self-contained Python runtime for the builder.

- No separate Python installation is required for normal execution.
- No WinPython or MSYS2 Python dependency.
- No pip or third-party Python packages required.
- The runtime is used by the builder, not distributed as part of the WinDev-Base development environment.

The bootstrap scripts can prepare the embedded runtime when it is missing.

## Testing

Run the unit tests using a development Python interpreter:

```cmd
python -m unittest discover -s Builders\WinDev-Base\Build\tests -v
```

The tests cover package configuration, download caching, archive extraction, installation rules, inventory validation, and other build operations.

## Module Separation

WinDev is being developed as a modular development environment.

Each module has its own builder, maintained separately from its runtime payload.

| Builder | Runtime module | Purpose |
|---|---|---|
| `Builders/WinDev-Base/` | `WinDev-Base/` | Shared development utilities and configurations |
| `Builders/WinDev-MSYS2/` | `WinDev-MSYS2/` | MSYS2 environment |
| `Builders/WinDev-Python/` | `WinDev-Python/` | Python environment |
| `Builders/WinDev-ToolChains/` | `WinDev-ToolChains/` | Compiler toolchains |
| `Builders/WinDev-DotNet/` | `WinDev-DotNet/` | .NET environment |

This separation allows each module to evolve independently without disturbing the other modules.

## Design Principles

- Keep build-time infrastructure separate from runtime distributions.
- Keep modules independent and reproducible.
- Reuse verified downloads instead of downloading everything repeatedly.
- Preserve user-maintained configurations and custom files.
- Avoid modifying the source module during builds.
- Validate staged output before distribution.
- Prefer official upstream releases and package repositories.

---

**WinDev-Base Builder**

Part of the modular WinDev development environment.

[WinDev-Builds Repository](https://github.com/harshn05/WinDev-Builds)
