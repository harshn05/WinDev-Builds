# WinDev-Base Builder

The **WinDev-Base Builder** is the build and maintenance system for the [WinDev-Base](../../WinDev-Base) module of [WinDev-Builds](../../).

It automates package resolution, downloading, caching, extraction, installation, validation, and build-manifest generation for the shared WinDev development environment.

The builder is maintained separately from the runtime module. This keeps build scripts, the embedded Python runtime, tests, and temporary build infrastructure out of the distributed WinDev-Base payload.

---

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
│           ├── build.py
│           ├── config/
│           ├── runtime/
│           ├── windev_build/
│           └── tests/
│
├── WinDev-Base/        # Base runtime module
├── WinDev-MSYS2/       # MSYS2 runtime module
├── WinDev-Python/      # Python runtime module
├── WinDev-ToolChains/  # Compiler toolchains
└── WinDev-DotNet/      # .NET runtime module
```

## Build Modes

The builder supports two modes.

| Mode | Command | Package selection |
|---|---|---|
| **Minimal** | `Build.cmd build` | Packages with both `enabled = true` and `required = true` |
| **Full** | `Build.cmd build --full` | All packages with `enabled = true` |

Minimal is the default. Full is opt-in.

Package selection is controlled by `Build/config/packages.toml`. The `enabled` flag controls whether a package is eligible for installation. The `required` flag determines whether it is included in the default Minimal build.

A package can therefore be enabled without being installed in Minimal mode. Such packages are included by `--full`.

## Minimal Build Inventory

The current Minimal build includes **17 required package entries**.

### Shell, terminal and core utilities

| Package ID | Installed content |
|---|---|
| `oh_my_posh` | Oh My Posh executable |
| `meslo_fonts` | Selected Meslo Nerd Font files |
| `windows_terminal` | Windows Terminal portable files |
| `alacritty` | Alacritty executable |
| `zellij` | Zellij and Zellij Terminal executables |
| `clink` | Clink files |
| `conemu` | ConEmu portable package |
| `busybox64u` | BusyBox64u executable |

### MSYS2 utility collection

The following nine package entries collect selected executables and runtime DLLs from official MSYS2 package repositories. They do not install a complete MSYS2 environment and do not run `pacman`.

| Package ID | Selected content |
|---|---|
| `msys2_axel` | `axel.exe` |
| `msys2_runtime` | `cygpath.exe`, `ldd.exe`, `strace.exe`, `msys-2.0.dll` |
| `msys2_libopenssl` | MSYS2 OpenSSL crypto and SSL DLLs |
| `msys2_tree` | `tree.exe` |
| `msys2_upx` | `upx.exe` |
| `msys2_ntldd` | `ntldd.exe` |
| `msys2_libstdcxx` | `libstdc++-6.dll` |
| `msys2_libwinpthread` | `libwinpthread-1.dll` |
| `msys2_libgcc` | `libgcc_s_seh-1.dll` |

The selected files are installed under:

```text
WinDev-Base/_GNU_Utils/_MSYS2/
```

### Minimal build behavior

- All 17 entries are selected by the default Minimal build.
- These entries are required. A failure in a required package causes the build to fail.
- The package inventory and selected files are defined in `Build/config/packages.toml`.
- The staged module is validated before publication.
- The original `WinDev-Base` directory is never modified.

## Full Build Inventory

Full mode includes every package with `enabled = true`, including the 17 Minimal packages and the additional optional utilities configured in `packages.toml`.

The current optional package entries include:

| Category | Package IDs |
|---|---|
| Build and development tools | `cmake`, `conan`, `doxygen`, `graphviz`, `cppcheck`, `swigwin`, `ninja`, `jom`, `seven_zip`, `clang_format` |
| Editors and developer environments | `helix`, `notepadpp`, `neovim`, `vscode`, `portable_git` |
| Command-line utilities | `ccache`, `typst`, `fd`, `ripgrep`, `fzf`, `hyperfine`, `lazygit`, `nushell`, `aria2`, `ruff`, `uv`, `just`, `pandoc`, `fs`, `nano`, `yazi`, `tinta`, `tokei`, `zstd`, `cpldd` |

This is the configured package inventory, not a guarantee that every upstream asset will always be available. Package resolution and installation results are recorded in the build manifest.

## What the Builder Does

The builder:

- Starts with the existing WinDev-Base directory and creates a timestamped staging copy.
- Resolves upstream package versions and downloadable assets.
- Downloads selected packages concurrently.
- Maintains a persistent download cache with SHA-256 verification where supported.
- Extracts and installs packages using package-specific installation rules.
- Preserves existing custom configurations, wrappers, launch scripts, and user-maintained files.
- Collects selected MSYS2 utilities into `_GNU_Utils/_MSYS2`.
- Manages frozen Visual Studio Code extensions.
- Validates the staged module and audits its tool inventory.
- Generates a build manifest recording package versions, download URLs, checksums, and installation results.

## Requirements

- Windows x64.
- Internet connectivity for package resolution and downloads.
- The included embedded CPython runtime under `Build/runtime`.
- WinGet for packages configured to use WinGet.
- 7-Zip for archive formats that require it. It is not a universal prerequisite for every build. The Full package workflow can obtain the configured portable 7-Zip tools when needed.
- Windows Installer (`msiexec`) for MSI-based package extraction.

The builder uses Python's standard library. It does not depend on WinPython, MSYS2 Python, pip, or third-party Python packages.

Some requirements apply only to particular packages and installation methods. They may therefore be needed only in Full mode or when a selected package requires them.

## Usage

Run the commands from the repository root.

### Show the package plan

```cmd
Builders\WinDev-Base\Build\Build.cmd plan --repo-root "%CD%"
```

The plan displays package enablement, required status, sources, and the selected build mode.

### Build WinDev-Base (Minimal)

```cmd
Builders\WinDev-Base\Build\Build.cmd build --repo-root "%CD%"
```

This is the default build mode. It installs only packages marked both enabled and required.

### Build WinDev-Base (Full)

```cmd
Builders\WinDev-Base\Build\Build.cmd build --repo-root "%CD%" --full
```

Full mode includes all enabled packages, including optional packages.

It also ensures that the configured frozen VS Code extensions are prepared and installed.

### Build with increased download concurrency

```cmd
Builders\WinDev-Base\Build\Build.cmd build --repo-root "%CD%" --jobs 6
```

The default download concurrency is four jobs. The `--jobs` option controls the maximum number of concurrent package downloads.

### Use a custom output directory

```cmd
Builders\WinDev-Base\Build\Build.cmd build --repo-root "%CD%" --output-root "D:\WinDev-Build-Output"
```

By default, generated build data is stored in `Build-Output` at the repository root. Use `--output-root` to place downloads, caches, logs, staging candidates, locks, and build-status history in another directory.

### Preserve failed staging work

```cmd
Builders\WinDev-Base\Build\Build.cmd build --repo-root "%CD%" --keep-work
```

By default, an unpublished staging candidate is removed after a failed or cancelled build. `--keep-work` preserves it for diagnostic inspection.

### Treat optional package failures as build failures

```cmd
Builders\WinDev-Base\Build\Build.cmd build --repo-root "%CD%" --full --include-optional
```

In Full mode, optional package failures are normally recorded in the manifest without making the entire build fail. `--include-optional` makes optional package failures affect the build exit status.

The VS Code frozen-extension workflow is an exception: in Full mode, failure to prepare, install, or verify the configured extensions causes the build to fail.

### Validate the existing Base module

```cmd
Builders\WinDev-Base\Build\Build.cmd validate --repo-root "%CD%"
```

### Freeze Visual Studio Code extensions

```cmd
Builders\WinDev-Base\Build\Build.cmd freeze-vscode --repo-root "%CD%"
```

This is an explicit maintenance operation that resolves compatible extension versions, downloads their VSIX packages, and updates the frozen extension lock metadata.

Use it when you deliberately want to refresh the frozen extension versions.

## Build Process

A normal build follows these stages:

1. **Source staging:** Copies the existing `WinDev-Base` directory into a timestamped staging candidate.
2. **Package selection:** Selects required enabled packages in Minimal mode, or all enabled packages in Full mode.
3. **Package resolution:** Resolves upstream package versions and downloadable assets.
4. **Concurrent downloads:** Downloads selected packages using the configured worker limit.
5. **Installation:** Extracts and installs packages into the staged module.
6. **VS Code extensions:** Applies the build-mode-specific frozen-extension workflow.
7. **Validation:** Validates the staged module and audits the tool inventory.
8. **Manifest generation:** Writes package versions, source URLs, SHA-256 information, installation outcomes, and inventory audit results.
9. **Third-party notices:** Generates the third-party component inventory and notice reports inside the candidate payload. Publication is blocked if notice generation fails.
10. **Publication:** Publishes the staged module only after all required operations succeed.

The original `WinDev-Base` directory is never modified.

## Publication and Failure Behaviour

The builder uses a candidate-based publication process. A build is prepared separately and becomes a published build only after the required operations have completed successfully.

### Staging and publication

Each build receives a unique UTC-based build ID. The builder creates two paths under `Build-Output/Staging`:

```text
Build-Output/
└── Staging/
    ├── .WinDev-Base-<build-id>.building/
    │   ├── Build-Status.json
    │   └── WinDev-Base/
    │
    └── WinDev-Base-<build-id>/
        ├── Build-Status.json
        └── WinDev-Base/
```

- The hidden `.building` directory is the unpublished candidate.
- The final `WinDev-Base-<build-id>` directory is the published build.
- The existing `WinDev-Base` source directory is copied into the candidate. Package installation and generated files are applied to this copy.
- The candidate is validated and its tool inventory is audited before publication.
- Third-party component inventory and notice reports are generated inside the candidate payload.
- The build manifest is updated to `completed` after successful notice generation.

### Atomic publication

Publication is performed by renaming the candidate directory to its final staging directory using `os.replace()`.

The publication operation:

- Requires the candidate and destination to be on the same filesystem.
- Refuses to publish if the destination already exists.
- Retries transient `PermissionError` failures using bounded delays.
- Surfaces other publication errors immediately.

This keeps an incomplete candidate separate from the final published build directory.

### Build failures and cleanup

- Required package failures prevent publication.
- In Full mode, the VS Code component and its frozen extensions are treated as one required unit.
- Optional package failures are recorded in the manifest. They do not normally prevent publication unless `--include-optional` is supplied.
- Failure to generate third-party notices also prevents publication.
- Failed or cancelled builds record their status in the build-status history.
- The unpublished candidate is removed by default after a failure or cancellation.
- Use `--keep-work` to preserve the candidate for diagnostic inspection.

If writing the final build-status history fails after directory publication, the builder removes the just-published directory and reports the error rather than leaving the build presented as successfully published.

## Package Configuration

Package definitions are maintained in:

```text
Builders/WinDev-Base/Build/config/packages.toml
```

This file is the authoritative source for:

- Package enablement and requirements.
- Upstream repositories and direct download URLs.
- Asset matching rules.
- Installation methods.
- Destination directories.
- Selected archive contents.
- Files and configurations that must be preserved.

To change the default Minimal inventory, update the `required` flag of the relevant package entry. To exclude a package from both modes, set `enabled = false`.

## Frozen Visual Studio Code Extensions

The extension source of truth is:

https://github.com/harshn05/my_vscode_extensions_list/blob/main/extensions.txt

The builder maintains a frozen set of VS Code extensions under:

```text
WinDev-Base/_Tools/vscode/frozen-extensions/
```

The frozen payload contains extracted extension directories, a copy of `extensions.txt`, and `extensions.lock.json` with version and SHA-256 metadata.

### Build-mode behaviour

**Minimal builds**

- Do not automatically freeze or download VS Code extensions.
- If a frozen lock file already exists, the builder validates and installs the frozen extension payload.
- Existing frozen extension data is reused. The Marketplace is not contacted to resolve new versions.

**Full builds**

- Treat Visual Studio Code and its configured frozen extensions as one complete component.
- If `extensions.lock.json` is missing, the builder automatically freezes the configured extension list before installing the extensions.
- If a lock file already exists, it is reused rather than refreshed.
- The frozen extension payload is installed and validated as part of the Full build.

**Failure handling**

- If Full mode cannot freeze, install, or verify the configured extension set, the VS Code component is recorded as failed.
- A Full build cannot be published with an incomplete or invalid VS Code extension set.
- Minimal build behaviour remains unchanged.

### Persistent cache

When extensions need to be frozen, the operation uses a persistent cache under:

```text
Build-Output/Cache/VSCode/
├── Marketplace/  # Cached Marketplace extension metadata
└── VSIX/         # Cached VSIX packages
```

Marketplace metadata is reused for six hours by default. The interval can be changed through the `WINDEV_VSCODE_METADATA_CACHE_TTL` environment variable, specified in seconds.

VSIX cache entries are specific to the extension version and target platform. Before reusing a cached VSIX, the builder verifies its file size and SHA-256 digest. Invalid or incomplete cache entries are downloaded again.

This cache is build-time data. It is separate from the frozen extension payload and can be deleted without deleting the installed frozen extensions. The cache will be recreated during a subsequent freeze operation.

### Explicit extension maintenance

The explicit maintenance command remains available:

```cmd
Builders\WinDev-Base\Build\Build.cmd freeze-vscode --repo-root "%CD%"
```

Use this command when you deliberately want to resolve newer compatible Marketplace versions and refresh the frozen extension set.

The automatic Full-build workflow only creates the frozen set when its lock file is missing. It does not automatically refresh an existing lock.

## Build Output

Generated files are stored in `Build-Output` at the repository root by default. A custom location can be supplied using `--output-root`.

```text
Build-Output/
│
├── Build-Status/  # Per-build status history
├── Cache/         # Persistent caches, including VS Code Marketplace metadata and VSIX files
├── Downloads/     # Persistent package download cache
├── Locks/         # Module-scoped build and cleanup locks
├── Logs/          # Build logs
├── Staging/       # Timestamped staged modules and unpublished candidates
└── Work/          # Temporary extraction and installation files
```

A successful build produces a staged module at:

```text
Build-Output/
└── Staging/
    └── WinDev-Base-<build-id>/
        └── WinDev-Base/
            └── Build-Manifest.json
```

Review the build log and `Build-Manifest.json` before packaging or distributing the resulting module.

The original WinDev-Base directory remains untouched.

## Embedded Python Runtime

The builder includes the official Windows embeddable CPython distribution under `Build/runtime`.

- No separate Python installation is required for normal execution.
- No WinPython or MSYS2 Python dependency.
- No pip or third-party Python packages required.
- The runtime is used by the builder and is not distributed as part of the WinDev-Base development environment.

The bootstrap scripts can prepare the embedded runtime when it is missing.

## Testing

Run the unit tests using a development Python interpreter:

```cmd
python -m unittest discover -s Builders\WinDev-Base\Build\tests -v
```

The tests cover package configuration, download caching, archive extraction, installation rules, inventory validation, VS Code extension parsing, Marketplace resolution, and other build operations.

The normal builder execution uses the embedded CPython runtime. A separate development interpreter is needed only when running the test suite through this command.

## Module Separation

Each WinDev runtime module has its own builder, maintained separately from its runtime payload.

| Builder | Runtime module | Purpose |
|---|---|---|
| `Builders/WinDev-Base/` | `WinDev-Base/` | Shared development utilities and configurations |
| `Builders/WinDev-MSYS2/` | `WinDev-MSYS2/` | MSYS2 environment |
| `Builders/WinDev-Python/` | `WinDev-Python/` | Python runtime module |
| `Builders/WinDev-ToolChains/` | `WinDev-ToolChains/` | Compiler toolchains |
| `Builders/WinDev-DotNet/` | `WinDev-DotNet/` | .NET runtime module |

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
