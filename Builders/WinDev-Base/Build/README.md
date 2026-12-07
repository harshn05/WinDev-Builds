# WinDev-Base Build Implementation

The **WinDev-Base Builder** is a Python-standard-library build and maintenance system for the `WinDev-Base` module.

It automates package resolution, downloading, caching, extraction, installation, validation, and build manifest generation.

The builder is maintained separately from the runtime module. This keeps build scripts, the embedded Python runtime, tests, and temporary build infrastructure out of the distributed `WinDev-Base` payload.

## Repository Layout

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
│           ├── build.py
│           ├── config/
│           ├── runtime/
│           ├── tests/
│           └── windev_build/
│
└── WinDev-Base/
```

## Runtime

The builder uses the official Windows AMD64 embeddable CPython distribution stored in `Build/runtime`.

### Normal builder bootstrap

When `Build/runtime/python.exe` is missing, `Build.cmd` invokes `bootstrap.cmd`. This is the normal and authoritative bootstrap path used by the builder.

`bootstrap.cmd` pins CPython **3.14.9** and downloads the matching Windows AMD64 embeddable archive directly from python.org:

```text
https://www.python.org/ftp/python/3.14.9/python-3.14.9-embed-amd64.zip
```

The script:

- Uses `curl.exe` to download the pinned archive.
- Uses `tar.exe` to extract the runtime into `Build/runtime`.
- Configures the matching `python314._pth` module search path.
- Verifies the embedded Python installation.

Once the runtime is available, `Build.cmd` executes `build.py` using the embedded Python interpreter. The normal builder workflow does not require a system Python installation, `py.exe`, PowerShell, pip, WinPython, or MSYS2 Python.

### Separate dynamic bootstrap helper

`bootstrap.py` is a separate, manually invoked helper. `Build.cmd` does **not** call it.

It can be run explicitly with a Python interpreter:

```bat
python Builders\WinDev-Base\Build\bootstrap.py --install-runtime
```

Unlike the pinned `bootstrap.cmd` path, `bootstrap.py` fetches the Python for Windows downloads page, parses its AMD64 embeddable archive links, and selects the first eligible link in the page's published order after filtering a limited set of prerelease labels in the link text. It does not numerically compare version numbers or use a fixed version pin. The version it selects therefore depends on the ordering and contents of the upstream downloads page at the time it runs.

Treat these as two distinct workflows: use `Build.cmd` and its pinned `bootstrap.cmd` for the reproducible normal builder path; use `bootstrap.py` only when deliberately choosing its dynamic, page-driven behaviour.

## Requirements

- Windows x64.
- Internet connectivity for package resolution and downloads.
- Windows `curl.exe` and `tar.exe` for the initial runtime bootstrap.
- WinGet for packages configured to use WinGet.
- Windows Installer (`msiexec`) for MSI-based package extraction.
- 7-Zip for supported archive extraction operations.

Some requirements apply only to specific package installation rules. For example, packages using WinGet or MSI extraction need their corresponding system utilities.

## Commands

Run these commands from the repository root.

### Show the minimal package plan

```bat
Builders\WinDev-Base\Build\Build.cmd plan
```

Displays configured packages, their enabled status, requirements, and sources. The default plan selects enabled required packages.

### Show the full package plan

```bat
Builders\WinDev-Base\Build\Build.cmd plan --full
```

Displays the full package selection, including all enabled optional packages.

### Validate the existing Base module

```bat
Builders\WinDev-Base\Build\Build.cmd validate
```

Checks the existing `WinDev-Base` directory against the configured validation requirements.

### Build WinDev-Base

```bat
Builders\WinDev-Base\Build\Build.cmd build
```

Creates a staged copy of the existing module and applies the enabled required package updates. This is the default **minimal build**.

### Build the full package set

```bat
Builders\WinDev-Base\Build\Build.cmd build --full
```

Selects all enabled packages, including optional packages. Full mode also requires the frozen VS Code extension set when the VS Code package is selected. If its lock file is missing, the builder attempts to freeze the extensions automatically.

### Build with increased download concurrency

```bat
Builders\WinDev-Base\Build\Build.cmd build --jobs 6
```

The `--jobs` option controls the maximum number of concurrent package downloads. The default is four.

### Explicitly specify the repository root

The builder automatically resolves the repository root from its location. An explicit path can also be supplied:

```bat
Builders\WinDev-Base\Build\Build.cmd build --repo-root "%CD%"
```

### Custom output directory

```bat
Builders\WinDev-Base\Build\Build.cmd build --output-root "D:\WinDev-Build"
```

### Treat optional package failures as build failures

```bat
Builders\WinDev-Base\Build\Build.cmd build --full --include-optional
```

By default, optional package failures are recorded in the manifest without making the entire build fail. This option makes all package failures affect the build exit status.

### Preserve a failed staging candidate

```bat
Builders\WinDev-Base\Build\Build.cmd build --keep-work
```

By default, a failed or cancelled build removes its temporary staging candidate. `--keep-work` preserves that candidate for diagnostics. It does not publish a failed candidate as a completed module.

### Freeze Visual Studio Code extensions

```bat
Builders\WinDev-Base\Build\Build.cmd freeze-vscode
```

This is an explicit maintenance operation that resolves compatible extension versions, downloads their VSIX packages, and generates frozen extension metadata.

## Build Process

A build follows these stages:

1. **Source staging:** Copies the existing `WinDev-Base` directory into a timestamped staging candidate.
2. **Package selection:** Selects enabled required packages in minimal mode, or all enabled packages in full mode.
3. **Package resolution and downloads:** Resolves configured upstream packages and downloads their assets concurrently, reusing verified cache entries where possible.
4. **Installation:** Extracts and installs the downloaded packages into the staged module.
5. **VS Code extensions:** Prepares and installs the frozen extension set. Full mode attempts to freeze extensions automatically when the VS Code package is selected and no lock file exists.
6. **Validation:** Validates the staged module and audits the tool inventory.
7. **Manifest generation:** Writes the build manifest containing package versions, URLs, checksums, and installation results.
8. **Third-party notices:** Discovers installed builder-managed packages from the candidate payload, collects candidate legal files byte-for-byte, and generates `ThirdPartyNotices/component-inventory.json` plus `ThirdPartyNotices/THIRD-PARTY-NOTICES.md`. These reports are created before publication; a notice-generation failure prevents publication.

The third-party notices engine uses the repository's `ThirdPartyNotices` foundation. It uses `jsonschema` when available and a standard-library fallback otherwise, so the embedded builder runtime does not need pip-installed packages.

A successful candidate is published only after the build and notice generation complete. The original `WinDev-Base` directory is never modified.

## Build Safety

- The existing module is copied into a separate timestamped staging directory.
- A module-scoped build lock prevents overlapping build or cleanup operations.
- Package downloads are performed concurrently.
- Downloads are cached to avoid unnecessary repeated transfers.
- Downloaded files are verified using SHA-256 metadata where supported.
- Archive extraction uses package-specific installation rules.
- ZIP extraction rejects path traversal entries.
- Existing custom configurations and files are preserved according to package configuration.
- Failed optional packages are recorded in the manifest.
- Required package failures return a non-zero exit code.
- Failed candidates are not published as completed builds.
- The original module remains untouched throughout the build.

## Package Configuration

Package definitions are maintained in:

```text
Build/config/packages.toml
```

This file is the authoritative source for:

- Package enablement and requirements.
- Upstream repositories and direct download URLs.
- Asset matching rules.
- Installation methods.
- Destination directories.
- Selected archive contents.
- Files and configurations that must be preserved.

The builder supports multiple package sources and installation formats, including GitHub releases, direct downloads, WinGet packages, MSI packages, ZIP archives, and MSYS2 binary packages.

Not every utility listed in the `WinDev-Base` inventory is automatically updated. Existing files without a configured package update rule are carried forward from the source module.

## Managed Tool Categories

The configured package rules cover several groups of tools.

### Shell and Terminal Utilities

- Oh My Posh and Meslo Nerd Fonts.
- Windows Terminal.
- Alacritty and Zellij.
- Clink.
- ConEmu.
- BusyBox64u.

### Development Utilities

The builder includes package rules for selected tools under `_Tools`, such as:

- CMake, Conan, Doxygen, and Graphviz.
- Cppcheck and SWIG.
- Neovim, Helix, and Visual Studio Code.
- Git, Ninja, JOM, and other build utilities.
- ripgrep, fd, fzf, lazygit, Nushell, and Yazi.
- Pandoc, Typst, Zstandard, and other standalone utilities.
- cpldd and other configured executables.

Availability and update behaviour depend on the package definitions in `config/packages.toml`.

## MSYS2 Utility Collection

The builder collects selected files from nine official MSYS2 binary packages into:

```text
WinDev-Base/_GNU_Utils/_MSYS2
```

The collection includes selected executables and DLLs from the MSYS and UCRT64 repositories.

The builder:

- Resolves package archives from the official MSYS2 binary repositories.
- Supports the repository-specific package archive naming conventions.
- Downloads and caches package archives.
- Uses 7-Zip to decompress and extract selected package contents.
- Copies only explicitly configured files into the destination.

It does not install a complete MSYS2 environment and does not run `pacman`.

## Frozen Visual Studio Code Extensions

The extension source of truth is:

https://github.com/harshn05/my_vscode_extensions_list/blob/main/extensions.txt

Run the explicit maintenance command:

```bat
Builders\WinDev-Base\Build\Build.cmd freeze-vscode
```

The command resolves compatible Windows x64 or universal Marketplace versions, downloads the VSIX packages, and generates SHA-256 metadata.

The frozen files are stored under:

```text
WinDev-Base/_Tools/vscode/frozen-extensions/
```

The directory contains:

- Extracted extension directories.
- A copied `extensions.txt`.
- `extensions.lock.json`, including version and SHA-256 metadata.

### Extension behaviour during builds

- **Minimal build:** Does not automatically freeze extensions. If a lock file is present, the builder validates and installs the frozen extension set. Without a lock file, extension installation is skipped.
- **Full build:** When the VS Code package is selected and the lock file is absent, the builder attempts to freeze extensions automatically. This operation contacts the extension list source and Visual Studio Marketplace.
- **Existing lock file:** The builder uses the frozen extension metadata and cached VSIX downloads where applicable. It does not need to resolve extension versions again merely to install an existing frozen set.

The builder validates extracted extension directories against the recorded extension identifiers and versions. It also handles legacy VSIX-based layouts, verifies their hashes when migrating, and removes leftover VSIX installer files.

The frozen extension payload remains under `frozen-extensions`. VS Code portable user data and its active extension directory are managed separately by the WinDev launch configuration.

Freezing extensions is a maintenance operation because it updates versions and downloads potentially large files. In full mode, this operation may happen automatically when the required lock file is absent.

## Build Output

By default, generated files are stored in `Build-Output` at the repository root. A custom location can be selected with `--output-root`.

```text
Build-Output/
│
├── Build-Status/    # Latest module build status
├── Cache/
│   └── VSCode/      # VS Code Marketplace metadata and VSIX download cache
├── Downloads/       # Persistent package download cache
├── Locks/           # Module-scoped build locks
├── Logs/            # Build logs
├── Staging/         # Timestamped staged modules and temporary candidates
└── Work/            # Temporary extraction and installation files
```

A successful build produces a published staged module at:

```text
Build-Output/
└── Staging/
    └── WinDev-Base-<build-id>/
        └── WinDev-Base/
            ├── Build-Manifest.json
            └── ThirdPartyNotices/
                ├── component-inventory.json
                └── THIRD-PARTY-NOTICES.md
```

The manifest records package versions, source URLs, SHA-256 information, installation outcomes, and inventory audit results.

Temporary candidates use a `.WinDev-Base-<build-id>.building` directory name while a build is in progress. Failed candidates are removed by default; use `--keep-work` to preserve them for diagnostics.

Review the build log and manifest before packaging or distributing the staged module.

## Testing

Unit tests can be executed using a separate Python 3.11+ development interpreter:

```bat
python -m unittest discover -s Builders\WinDev-Base\Build\tests -v
```

The normal builder execution uses the embedded CPython runtime. A separate development interpreter is needed only when running the test suite through this command.

The tests cover package configuration and selection, downloading and caching, archive extraction, installation rules, VS Code extension handling, validation, and related build operations.

A successful unit-test run does not replace testing a complete package build on Windows.

## Module Separation

WinDev is organized into independently maintained runtime modules.

Each module can have its own builder, kept separate from the runtime payload.

| Builder | Runtime module | Purpose |
|---|---|---|
| `Builders/WinDev-Base/` | `WinDev-Base/` | Shared development tools and configurations |
| `Builders/WinDev-MSYS2/` | `WinDev-MSYS2/` | MSYS2 environment |
| `Builders/WinDev-Python/` | `WinDev-Python/` | Python environment |
| `Builders/WinDev-ToolChains/` | `WinDev-ToolChains/` | Compiler toolchains |
| `Builders/WinDev-DotNet/` | `WinDev-DotNet/` | .NET environment |

This separation allows each module to evolve independently without disturbing the others.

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
