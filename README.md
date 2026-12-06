# WinDev

**Portable · Scientific · Development**

A Linux-inspired, modular Windows development environment for scientific computing, C/C++ development, Python, .NET, and general-purpose software engineering.

WinDev brings together development tools, compilers, scientific libraries, programming environments, terminals, and command-line utilities into one portable and integrated environment.

It is designed around independently maintained runtime modules. Each module can be built, validated, updated, and distributed separately, without maintaining one large monolithic installation.

> **Project status: Pre-alpha / Active Development**
>
> WinDev is actively evolving. Module contents, builder behaviour, deployment details, and launcher features may change between releases. The main branch may be ahead of the latest published release.
>
> Currently targeting **Windows x64**.

---

## WinDev Reference Manual

The complete WinDev documentation is also available as a single PDF for offline reading, printing, and reference.

**[Download the WinDev Reference Manual (PDF)](https://harshn05.github.io/WinDev-Builds/pdf/WinDev-Documentation.pdf)**

The PDF is regenerated and published automatically with the documentation website.

---

## The Story Behind WinDev

WinDev did not begin as a project to build a portable Windows development environment. Its origins go back to my personal development workflow and the practical requirements of my PhD research.

### 1. A Linux Guy on Windows: The Beginning

I have always been a Linux person.

I enjoy the Linux way of working: terminals, command-line utilities, shell-based workflows, keyboard-driven tools, and the flexibility of a development environment where most things are accessible directly from the command line.

However, Windows was also an important part of my research and development workflow.

I wanted to use Windows without giving up the development experience I was accustomed to on Linux.

That meant finding suitable terminals, collecting useful command-line tools, configuring shells, organizing portable applications, and writing scripts to make everything work together.

This is how **WinDev-Base** began.

Initially, it was only a small collection of terminals and useful utilities. Over more than a decade of manual setup, experimentation, and continuous use, the collection gradually expanded. The directory layout changed considerably, and more tools were incorporated as new requirements emerged.

WinDev-Base is the result of that long process.

### 2. Research and the Emergence of Specialized Environments

During my PhD, I developed **EvoSim**, a computational materials science software project focused on the mathematical modelling of microstructure and microtexture evolution.

Developing EvoSim involved extensive use of C++, Python, scientific libraries, numerical methods, visualization tools, and different development technologies.

Working on the project gave me practical experience with different programming languages, compilers, libraries, and development ecosystems. I learned their strengths through actual research and implementation work.

Two specialized environments emerged from these requirements.

**WinDev-MSYS2**

The computational requirements of EvoSim created a need for a substantial C++ development environment on Windows.

I wanted GCC, Fortran, OpenMP, scientific libraries, visualization frameworks, Qt, and the broader GNU development ecosystem.

MSYS2 UCRT64 provided a suitable foundation. What started as a manually configured MSYS2 installation gradually grew into a scientific computing and C/C++ development environment.

**WinDev-Python**

Python was another important part of my EvoSim and research workflow.

I needed a dedicated environment for scientific visualization, experimentation, scripting, application development, and documentation.

WinPython provided a portable foundation for this purpose. I deliberately kept it separate from MSYS2 Python to avoid mixing interpreters and package environments.

### 3. Expanding the Native Development Ecosystem

As development requirements expanded, I wanted access to multiple native compiler toolchains.

GCC and the MinGW-w64 ecosystem were useful, but I also wanted independent access to LLVM/Clang and Microsoft Visual C++.

This led to **WinDev-ToolChains**, bringing together LLVM/Clang, MinGW-w64, portable MSVC, and the Windows SDK.

The intention was to make different native development environments available through a common set of WinDev environment loaders.

### 4. The Latest Addition: WinDev-DotNet

**WinDev-DotNet is my most recent addition to the WinDev environment.**

It emerged from my work on [MicrostructureStudio](https://github.com/harshn05/MicrostructureStudio), an application built around an Avalonia/.NET interface and a native C++ core.

The requirement was to have a portable .NET SDK and a NuGet dependency environment that could live alongside the rest of WinDev.

The initial setup was manual: extract the official .NET SDK binary distribution and let normal project compilation populate a portable NuGet package cache.

The important part was keeping the SDK and the project's dependencies together, making it possible to build MicrostructureStudio without repeatedly downloading packages.

This later evolved into a dedicated builder with two build modes: a minimal SDK-only build and an optional full dependency workflow that restores project dependencies and maintains the portable NuGet package cache.

A particularly useful milestone was successfully building and running MicrostructureStudio with the internet deliberately disconnected.

### 5. From Individual Environments to WinDev

For years, these environments evolved independently in response to practical requirements.

Eventually, it made sense to bring them together into a coherent modular architecture.

The objective became larger than simply collecting software:

- Maintain independent development environments.
- Preserve custom terminal and shell configurations.
- Automate installation and maintenance.
- Keep build-time infrastructure separate from runtime payloads.
- Make builds reproducible and verifiable.
- Distribute the complete environment without requiring system-wide installations.

The WinDev Builder system and native launcher were developed as part of this effort.

The result is the current modular WinDev architecture.

For the detailed history of each module, see its individual **Evolution.md**.

---

## What WinDev Provides

- **Modular development environments:** Base utilities, MSYS2, WinPython, compiler toolchains, and .NET SDK.
- **Scientific computing:** Libraries and tools including CMake, Qt, VTK, ITK, Armadillo, OpenCV, Eigen, and related packages.
- **Multiple native toolchains:** MSYS2 UCRT64, MinGW-w64, MSVC, and LLVM/Clang.
- **Python integration:** Dedicated WinPython environment, kept separate from MSYS2 Python.
- **.NET integration:** Portable .NET SDK with a project-oriented NuGet package cache.
- **Multiple terminals:** Windows Terminal, ConEmu, and Alacritty with Zellij.
- **Developer utilities:** Git, CMake, Ninja, editors, code-analysis tools, documentation tools, and command-line utilities.
- **Native launcher:** Lightweight C++ Win32 executable with terminal launcher scripts and icon embedded as resources.
- **Independent builders:** Separate build, staging, validation, and maintenance workflows for each runtime module.

The exact tools and package versions depend on the selected module build mode. Every completed builder output includes a manifest describing the resulting payload.

---

## Architecture

WinDev separates its runtime modules from the infrastructure used to build them.

### Runtime modules

| Module | Purpose | Origin / Background |
|---|---|---|
| **WinDev-Base** | Shared terminals, utilities, configurations, environment loaders, and workflow helpers | More than a decade of personal manual development environment setup |
| **WinDev-MSYS2** | MSYS2 UCRT64, GNU toolchain, and scientific/development packages | C++ and scientific computing requirements during EvoSim development |
| **WinDev-Python** | Dedicated WinPython distribution and scientific Python packages | Python requirements from EvoSim and the research workflow |
| **WinDev-ToolChains** | LLVM/Clang, MinGW-w64, portable MSVC, and Windows SDK | Expansion towards multiple independently accessible native toolchains |
| **WinDev-DotNet** | Portable .NET SDK and NuGet dependency environment | Recent addition, developed primarily for MicrostructureStudio |

All five modules have independent builders maintained under the `Builders/` directory.

### Module documentation

Each module has two documentation layers:

| File | Purpose |
|---|---|
| `README.md` | What the module contains, technical details, setup, and usage instructions |
| `Evolution.md` | Origin, historical development, practical experiences, and important design decisions |

Read the individual module histories:

- [WinDev-Base Evolution](WinDev-Base/Evolution.md)
- [WinDev-MSYS2 Evolution](WinDev-MSYS2/Evolution.md)
- [WinDev-Python Evolution](WinDev-Python/Evolution.md)
- [WinDev-ToolChains Evolution](WinDev-ToolChains/Evolution.md)
- [WinDev-DotNet Evolution](WinDev-DotNet/Evolution.md)

Technical module documentation:

- [WinDev-Base](WinDev-Base/README.md)
- [WinDev-MSYS2](WinDev-MSYS2/README.md)
- [WinDev-Python](WinDev-Python/README.md)
- [WinDev-ToolChains](WinDev-ToolChains/README.md)
- [WinDev-DotNet](WinDev-DotNet/README.md)

---

## Development Environments

WinDev-Base provides common environment loaders that integrate the independent modules.

The launcher makes the following environments available, depending on the modules present:

| Environment | Description |
|---|---|
| MSYS2 | MSYS2 UCRT64 shell |
| Python | Dedicated WinPython environment |
| MinGW | MinGW-w64 GCC |
| MSVC | Microsoft C/C++ toolchain |
| ClangMinGW | Clang targeting MinGW |
| ClangMSVC | Clang targeting MSVC |
| Python + MSYS2 | WinPython integrated with MSYS2 |
| Python + MinGW | WinPython integrated with MinGW |
| Python + MSVC | WinPython integrated with MSVC |
| Python + ClangMinGW | WinPython integrated with Clang/MinGW |
| Python + ClangMSVC | WinPython integrated with Clang/MSVC |

The loaders configure the appropriate environment variables, include/library paths, and executable search paths.

The .NET environment can also be initialized from an open WinDev terminal:

```bat
call "%WINDEV_BASE%\_Toolchains\loadenv_DotNet.cmd"
```

---

## Getting Started

### Download a published build

Download available distribution assets from:

**[WinDev Releases](https://github.com/harshn05/WinDev-Builds/releases)**

The published distribution uses the WinDev launcher and compressed module images.

Check the release's `checksum.txt` before using the downloaded assets.

The module archives use the `.iso.zst` extension. Decompress them to their corresponding `.iso` files using Zstandard.

Place the launcher and module images together:

```text
WinDev/
├── WinDev.exe
├── WinDev-Base.iso
├── WinDev-MSYS2.iso
├── WinDev-Python.iso
├── WinDev-ToolChains.iso
└── WinDev-DotNet.iso
```

A module can also be supplied as an extracted directory instead of an ISO. The launcher retains the traditional directory and ISO discovery behaviour when a generated module map is not present.

Run `WinDev.exe` to open the launcher.

### Choose a terminal

| Option | Terminal |
|---|---|
| 1 | Windows Terminal |
| 2 | ConEmu |
| 3 | Alacritty + Zellij |
| Q | Exit |

Windows Terminal is selected automatically if no selection is made within three seconds.

---

## Build from Source

WinDev has independent builders for its five runtime modules.

### Build modes: Minimal and Full

**All five module builders use Minimal mode by default.** The `--full` flag explicitly opts into the complete package or toolchain workflow configured for that module.

| Module | Default / Minimal | Full (`--full`) |
|---|---|---|
| **WinDev-Base** | Installs packages marked both enabled and required | Includes all enabled packages |
| **WinDev-MSYS2** | Fresh MSYS2 installation, initialization, `/etc/profile` setup, and two system-update passes | Installs the configured package inventory and performs the additional full-mode integration and validation steps |
| **WinDev-Python** | Matching WinPython `dot` distribution and pip upgrade; no additional pip packages | Matching WinPython `slim` distribution, pip upgrade, and configured pip packages |
| **WinDev-ToolChains** | MinGW-w64, portable MSVC, and Windows SDK | Adds LLVM/Clang |
| **WinDev-DotNet** | .NET SDK only; creates the NuGet directory layout without restoring or installing NuGet packages | Runs the project dependency workflow and populates the portable NuGet package cache |

The meaning of **Full** is module-specific. It enables the additional components and operations defined by that module's builder; it does not mean that every module installs the same type or quantity of software.

Build commands without `--full` always select Minimal mode. Add `--full` to both `plan` and `build` when you want to preview and produce the full module.

### Requirements

- Windows x64.
- Internet connectivity for upstream downloads and package installation.
- Sufficient free disk space for downloads, extraction, caches, temporary work, staging, and completed modules.
- PowerShell for deployment and packaging.
- MSVC Build Tools and Windows SDK only when rebuilding the native launcher.

The builders prefer the embedded CPython runtime supplied by WinDev-Base where applicable. Individual builders may have additional requirements documented in their respective READMEs.

### 1. Build WinDev-Base

Build Base first. It supplies shared utilities used by the other builders, including the embedded Python runtime and portable build tools.

```bat
Builders\WinDev-Base\Build\Build.cmd plan
Builders\WinDev-Base\Build\Build.cmd build

Builders\WinDev-Base\Build\Build.cmd plan --full
Builders\WinDev-Base\Build\Build.cmd build --full
```

The default build installs packages marked both enabled and required in the package configuration. Use `--full` to include every enabled package.

### 2. Build WinDev-MSYS2

```bat
Builders\WinDev-MSYS2\Build\Build.cmd plan
Builders\WinDev-MSYS2\Build\Build.cmd build

Builders\WinDev-MSYS2\Build\Build.cmd plan --full
Builders\WinDev-MSYS2\Build\Build.cmd build --full
```

The default build creates a fresh MSYS2 UCRT64 installation, initializes it, configures `/etc/profile`, and performs two system-update passes. It does not install the configured development package inventory.

Full mode installs the configured package inventory and performs the additional integration and validation steps, including the documented ITK/HDF5 compatibility patches and MINC2 runtime DLL placement.

The pacman package archive cache is retained separately to allow reuse across builds when package versions match.

### 3. Build WinDev-Python

```bat
Builders\WinDev-Python\Build\Build.cmd plan
Builders\WinDev-Python\Build\Build.cmd build

Builders\WinDev-Python\Build\Build.cmd plan --full
Builders\WinDev-Python\Build\Build.cmd build --full
```

The builder discovers a compatible stable WinPython release and verifies its SHA-256 checksum.

The default build selects the matching WinPython `dot` archive and upgrades pip without installing additional pip packages. Full mode selects the matching `slim` archive, upgrades pip, and installs the configured packages.

It does not use MSYS2 Python for package installation.

### 4. Build WinDev-ToolChains

```bat
Builders\WinDev-ToolChains\Build\Build.cmd plan
Builders\WinDev-ToolChains\Build\Build.cmd build

Builders\WinDev-ToolChains\Build\Build.cmd plan --full
Builders\WinDev-ToolChains\Build\Build.cmd build --full
```

The default build assembles MinGW-w64 UCRT and portable MSVC with the Windows SDK. LLVM/Clang discovery, download, extraction, and validation are skipped in Minimal mode.

Full mode additionally discovers and installs LLVM/Clang. Upstream release archives are checksum-verified before extraction.

The builder retains the upstream interactive Microsoft license prompt by default. An authorized operator who has reviewed the applicable terms can explicitly opt into unattended acceptance:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd build --accept-msvc-license
```

To include LLVM/Clang as well:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd build --full --accept-msvc-license
```

This option should only be used when the operator is authorized to accept the applicable Microsoft terms. See the [ToolChains documentation](WinDev-ToolChains/README.md) and [Builder documentation](Builders/WinDev-ToolChains/README.md).

### 5. Build WinDev-DotNet

```bat
Builders\WinDev-DotNet\Build\Build.cmd plan
Builders\WinDev-DotNet\Build\Build.cmd build

Builders\WinDev-DotNet\Build\Build.cmd plan --full
Builders\WinDev-DotNet\Build\Build.cmd build --full
```

The builder derives the .NET SDK release channel from the MicrostructureStudio project target framework and selects the latest stable compatible SDK.

The default build installs only the .NET SDK. It creates the portable NuGet directory layout and configures the expected paths, but does not restore projects, update dependencies, or install NuGet packages. `NuGet/Packages` remains empty.

Full mode performs the baseline and latest-stable dependency workflow and populates the portable NuGet package cache. It prefers a sibling local MicrostructureStudio checkout; the project file can also be selected explicitly with `--project-file`.

### Builder documentation

Each builder has its own documentation covering configuration, requirements, commands, output layout, validation, and tests:

- [WinDev-Base Builder](Builders/WinDev-Base/README.md)
- [WinDev-MSYS2 Builder](Builders/WinDev-MSYS2/README.md)
- [WinDev-Python Builder](Builders/WinDev-Python/README.md)
- [WinDev-ToolChains Builder](Builders/WinDev-ToolChains/README.md)
- [WinDev-DotNet Builder](Builders/WinDev-DotNet/README.md)

### Builder tests

Run the unit tests independently:

```bat
python -m unittest discover -s Builders\WinDev-Base\Build\tests -v
python -m unittest discover -s Builders\WinDev-MSYS2\Build\tests -v
python -m unittest discover -s Builders\WinDev-Python\Build\tests -v
python -m unittest discover -s Builders\WinDev-ToolChains\Build\tests -v
python -m unittest discover -s Builders\WinDev-DotNet\Build\tests -v
```

Unit tests validate builder logic. They do not replace complete Windows builds, runtime checks, or compiler smoke tests.

---

## Builder Architecture

The build infrastructure is deliberately kept separate from runtime modules.

A successful build is published into a timestamped staging directory under `Build-Output/Staging`.

For example:

```text
Build-Output/
└── Staging/
    └── WinDev-Base-<timestamp>/
        ├── Build-Status.json
        └── WinDev-Base/
            └── Build-Manifest.json
```

Builds also maintain module-specific downloads, caches, logs, locks, and temporary work directories under `Build-Output`.

The original runtime source directory is not modified during a build.

The general build lifecycle is:

1. Resolve the upstream assets and components required by the selected build mode.
2. Download and cache the required assets.
3. Extract and assemble the runtime in an isolated work area.
4. Apply module-specific configuration and integration steps required by that mode.
5. Validate the resulting runtime against the selected mode's requirements.
6. Generate the build manifest and status information.
7. Publish the validated result into a timestamped staging directory.

Each module has its own implementation and validation rules. Minimal and Full builds may have different payloads and validation requirements.

`Build-Manifest.json` records relevant information about the resulting module, including package versions, upstream sources, checksums, selected build mode, and validation results where supported.

---

## Deploy the Staged Modules

After building `WinDev-Base` and any optional modules you want to use, run:

```bat
Deploy.cmd
```

This invokes `Deploy.PS1`, which:

1. Selects the latest staged build containing each module's payload directory.
2. Requires `WinDev-Base` and treats `WinDev-MSYS2`, `WinDev-Python`, `WinDev-ToolChains`, and `WinDev-DotNet` as optional.
3. Validates the selected module payloads and required files for every module that is present.
4. Copies `WinDevLauncherBuilder/WinDev.exe` into the deployment directory.
5. Generates `WinDev/WinDev-Modules.cmd` with the absolute paths of all five module slots. Missing optional modules receive empty paths.

The resulting local deployment is intentionally small:

```text
WinDev/
├── WinDev.exe
└── WinDev-Modules.cmd
```

The large modules remain in their timestamped staging directories. The launcher and environment scripts resolve module locations through the generated module map.

This is a **path-based, zero-copy deployment**. It does not copy the modules into `WinDev/`, and it does not create directory junctions or symbolic links.

**Important:** The generated module map contains absolute paths. Keep the staging directories at those locations while using this deployment. Run `Deploy.cmd` again after moving the repository, changing the output location, or rebuilding modules at new paths.

When the module map is absent, the launchers retain the traditional relative-directory and ISO discovery behaviour.

---

## Native Launcher

The WinDev launcher is implemented in C++ using native Win32 APIs.

Its source and build files are maintained separately under:

```text
WinDevLauncherBuilder/
├── WinDevLauncher.cpp
├── WinDevLauncher.rc
├── WinDev.ico
├── WinDev.cmd
├── WinDev-ConEmu.cmd
├── WinDev-Alacritty.cmd
├── WinDev.exe
└── build-msvc.cmd
```

Open an x64 MSVC Developer Command Prompt and run:

```bat
cd WinDevLauncherBuilder
build-msvc.cmd
```

The build requires `cl.exe`, `link.exe`, and `rc.exe`.

The launcher embeds the terminal launcher scripts and application icon as resources. The scripts are extracted beside the executable when it starts.

The generated executable remains in `WinDevLauncherBuilder/WinDev.exe`. Deployment copies it into the generated `WinDev/` directory.

See [WinDevLauncherBuilder](WinDevLauncherBuilder/README.md) for further details.

---

## Optional ISO Packaging

WinDev has a separate packaging workflow for preparing distribution images. Unlike path-based deployment, the Packager reads the timestamped module builds directly from `Build-Output/Staging/`. It does not use the module paths generated by `Deploy.PS1`.

### Packaging inputs and staged build selection

For each module, the Packager selects the lexicographically newest staging directory whose name begins with the module name followed by a hyphen. It does not validate the timestamp or inspect the staging build status.

```text
Build-Output/
└── Staging/
    ├── WinDev-Base-<timestamp>/
    │   ├── WinDev-Base/
    │   └── Build-Status.json
    ├── WinDev-MSYS2-<timestamp>/
    │   └── WinDev-MSYS2/
    └── ...
```

The ISO source is the module payload directory inside the selected staging wrapper. Wrapper-level files such as `Build-Status.json` are not included in the image.

`WinDev-Base` is required. The other four modules are optional:

- `WinDev-MSYS2`
- `WinDev-Python`
- `WinDev-ToolChains`
- `WinDev-DotNet`

If an optional module has no matching staging directory, it is skipped and any stale ISO, `.iso.zst`, and incremental manifest for that module are removed from the release output. If the newest matching staging directory exists but its module payload directory is missing, the Packager skips that optional module (or fails for Base). It does not fall back to an older staging directory.

### Create distribution images

From the repository root, run:

```bat
Packager\bootstrap.py
```

The bootstrap prepares the packaging tools and launches the PowerShell packager. If the tools are already available, the lower-level wrapper can also be run directly:

```bat
Packager\mkisozst-oscdimg.cmd
```

The script creates an ISO and a Zstandard-compressed `.iso.zst` for each available module. It uses OSCDIMG and Zstandard. The packager uses metadata-based incremental change detection (relative paths, file sizes, and last-write times in UTC), not full content hashing.

### Checksums

The normal packaging script automatically generates `Packager/release/checksum.txt`. It includes SHA-256 checksums for `WinDev.exe` and every module ISO and `.iso.zst` file present in the release directory. Missing optional modules are omitted.

You do not need to run a separate checksum command after normal packaging. The standalone `Packager\checkgen.cmd` helper is retained for manual, legacy use and expects both ISO and `.iso.zst` files for all five modules to be present. It is not part of the normal optional-module packaging workflow.

Only the `.iso.zst` files are intended as compressed GitHub release assets. The uncompressed ISO files are also retained in `Packager/release/`.

Keep `WinDev.exe` alongside the module images in the release payload. `WinDev-Base` is the launcher entry point and must be available.

**Deploy and Packager are independent workflows:** Deploy prepares a local path-based development environment; Packager creates distribution images directly from staged module payloads.

---

## Repository Layout

```text
WinDev-Builds/
│
├── Builders/
│   ├── WinDev-Base/Build/
│   ├── WinDev-MSYS2/Build/
│   ├── WinDev-Python/Build/
│   ├── WinDev-ToolChains/Build/
│   └── WinDev-DotNet/Build/
│
├── WinDev-Base/
│   ├── README.md
│   └── Evolution.md
│
├── WinDev-MSYS2/
│   ├── README.md
│   └── Evolution.md
│
├── WinDev-Python/
│   ├── README.md
│   └── Evolution.md
│
├── WinDev-ToolChains/
│   ├── README.md
│   └── Evolution.md
│
├── WinDev-DotNet/
│   ├── README.md
│   └── Evolution.md
│
├── WinDevLauncherBuilder/
│   ├── WinDevLauncher.cpp
│   ├── WinDevLauncher.rc
│   ├── WinDev.ico
│   ├── WinDev.cmd
│   ├── WinDev-ConEmu.cmd
│   ├── WinDev-Alacritty.cmd
│   ├── WinDev.exe
│   └── build-msvc.cmd
│
├── Packager/
│   ├── README.md
│   ├── bootstrap.py
│   ├── checkgen.cmd
│   ├── mkisozst-oscdimg.cmd
│   └── mkisozst-oscdimg.ps1
│
├── Deploy.cmd
├── Deploy.PS1
└── LICENSE
```

The `Builders/` directory contains build-time infrastructure. The module directories contain runtime payloads and module-specific documentation/configuration. `WinDevLauncherBuilder/` contains the native launcher source and build output. `Packager/` contains the independent distribution-image packaging scripts and bootstrap utility. External packaging tools are acquired separately and are not committed to the repository. Generated downloads, caches, logs, work directories, and staging outputs are kept under `Build-Output/` and are not part of the source repository.

---

## Design Principles

- **Independent modules:** Keep runtime environments separately maintainable.
- **Separation of concerns:** Keep build-time infrastructure outside runtime payloads.
- **Portable distributions:** Prefer portable upstream releases and avoid unnecessary system-wide installation.
- **Verified downloads:** Use official upstream sources and verify archive checksums where available.
- **Persistent caches:** Reuse downloaded assets and package archives across builds.
- **Safe builds:** Never modify the original runtime source while preparing a staged result.
- **Validation before publication:** Validate staged outputs before treating them as completed builds.
- **Explicit integration:** Resolve module paths through generated configuration rather than copying large runtimes.
- **Practical evolution:** Preserve useful configurations and accumulated development experience while allowing individual modules to evolve.

---

## Known Limitations

- WinDev is pre-alpha and active development continues.
- Some upstream package sources are rolling releases, so different builds may contain different versions. Check each module's `Build-Manifest.json`.
- The .NET builder derives its SDK release channel from the current MicrostructureStudio project target framework.
- Path-based deployment depends on the absolute staging paths written into `WinDev-Modules.cmd`.
- The optional ISO packager uses metadata-based change detection rather than content hashes.
- A source checkout alone is not a complete runnable distribution. Build the modules or use the published release assets.
- Unit-test success does not replace full runtime and application testing on Windows.

---

## Related Projects

- [EvoSim](https://github.com/harshn05) - Computational materials science research and software development background.
- [MicrostructureStudio](https://github.com/harshn05/MicrostructureStudio) - Avalonia/.NET application with a native C++ core.
- [cpldd](https://github.com/harshn05/cpldd) - Windows DLL dependency analysis and deployment utility.

---

## Contributing

Bug reports, suggestions, and contributions are welcome.

When reporting an issue, include:

- Windows version and architecture.
- WinDev release or module build ID.
- Selected terminal and development environment.
- Module format: path-based deployment, extracted directory, or ISO.
- Relevant error messages, build logs, and the module's build manifest where applicable.

---

## License

The WinDev-Builds repository is distributed under the [MIT License](LICENSE).

Third-party software included in a distribution remains subject to its respective licenses and redistribution requirements. In particular, review Microsoft's applicable terms before accepting and using the MSVC components.

## Author

**Harsh Kumar Narula**

[GitHub](https://github.com/harshn05)

---

*WinDev: One portable environment. Multiple development toolchains.*
