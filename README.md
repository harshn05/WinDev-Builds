# WinDev

**Portable · Scientific · Development**

WinDev is a modular Windows development environment for scientific computing, C/C++ development, and general-purpose software engineering.

It brings together compilers, development libraries, Python, command-line utilities, editors, and terminal workflows. The project is designed around independently maintained modules so that each environment can be built, validated, updated, and distributed without rebuilding one monolithic installation.

> **Project status: Pre-alpha / Active Development**
>
> WinDev is evolving rapidly. Module contents, builder behaviour, deployment details, and launcher features may change between releases. The main branch may be ahead of the latest published release.

Currently targeting **Windows x64**.

## What WinDev provides

- **Modular environments:** shared Base utilities, MSYS2, WinPython, .NET SDK, and compiler toolchains.
- **Scientific computing:** a development stack built around tools and libraries such as CMake, Qt, VTK, ITK, Armadillo, OpenCV, and related packages.
- **Multiple native toolchains:** MSYS2 UCRT64, MinGW-w64, MSVC, and LLVM/Clang.
- **Python integration:** a dedicated WinPython environment, kept separate from MSYS2 Python.
- **.NET integration:** a portable .NET SDK with a project-oriented NuGet package cache.
- **Multiple terminals:** Windows Terminal, ConEmu, and Alacritty with Zellij.
- **Developer utilities:** Git, CMake, Ninja, editors, code-analysis tools, documentation tools, and command-line utilities.
- **Native launcher:** a lightweight C++ Win32 executable with the terminal launch scripts and icon embedded as resources.
- **Independent builders:** each runtime module has its own build, staging, validation, and maintenance workflow.

The exact tools and package versions depend on the selected module build. Each completed builder output includes a manifest describing the resulting payload.

## Architecture

WinDev separates its runtime modules from the infrastructure used to build them.

### Runtime modules

| Module | Purpose | Current status |
|---|---|---|
| **WinDev-Base** | Shared tools, terminal configuration, fonts, environment scripts, and common utilities | Builder available |
| **WinDev-MSYS2** | MSYS2 UCRT64 environment and scientific/development packages | Builder available |
| **WinDev-Python** | Dedicated WinPython distribution and selected Python packages | Builder available |
| **WinDev-ToolChains** | LLVM/Clang, MinGW-w64, portable MSVC, and Windows SDK | Builder available |
| **WinDev-DotNet** | Portable .NET SDK and MicrostructureStudio NuGet dependency cache | Builder available |

The five builders are maintained under the **Builders/** directory. Their build scripts, configuration, tests, download caches, and temporary work files are kept separate from the runtime payloads.

### Builder output

A successful module build is published into a timestamped directory under **Build-Output/Staging**. For example:

```text
Build-Output/
└── Staging/
    └── WinDev-Base-<timestamp>/
        ├── Build-Status.json
        └── WinDev-Base/
            └── Build-Manifest.json
```

The builder does not modify the original runtime source directory. It prepares and validates a separate staged result before publishing it as a completed build.

Builds also maintain module-specific downloads, logs, work directories, and caches under **Build-Output**. This directory is generated locally and is excluded from Git.

## Getting started

### Download a published build

Download the available distribution assets from:

**[WinDev Releases](https://github.com/harshn05/WinDev-Builds/releases)**

The published distribution uses a launcher executable and compressed module images. Check the release's **checksum.txt** before using the downloaded assets.

The module archives use the **.iso.zst** extension. Decompress the modules to their corresponding **.iso** files with Zstandard, then place the launcher and the ISO files together:

```text
WinDev/
├── WinDev.exe
├── WinDev-Base.iso
├── WinDev-MSYS2.iso
├── WinDev-Python.iso
├── WinDev-ToolChains.iso
└── WinDev-DotNet.iso
```

A module can also be supplied as an extracted directory instead of an ISO. The launcher retains the traditional directory and ISO discovery behaviour for deployments that do not use the generated module map.

Run **WinDev.exe** to open the launcher.

### Choose a terminal

| Option | Terminal |
|---|---|
| 1 | Windows Terminal |
| 2 | ConEmu |
| 3 | Alacritty + Zellij |
| Q | Exit |

Windows Terminal is selected automatically if no selection is made within three seconds.

## Development environments

The launcher provides environment profiles through the shared scripts in WinDev-Base.

| Environment | Description |
|---|---|
| MSYS2 | MSYS2 UCRT64 shell |
| Python | WinPython |
| MinGW | MinGW-w64 GCC |
| MSVC | Microsoft C/C++ toolchain |
| ClangMinGW | Clang targeting MinGW |
| ClangMSVC | Clang targeting MSVC |
| Python + MSYS2 | WinPython integrated with MSYS2 |
| Python + MinGW | WinPython integrated with MinGW |
| Python + MSVC | WinPython integrated with MSVC |
| Python + ClangMinGW | WinPython integrated with Clang/MinGW |
| Python + ClangMSVC | WinPython integrated with Clang/MSVC |

The availability of a profile depends on the modules present in the deployment.

To initialize the .NET environment in an open WinDev terminal, run:

```bat
call "%WINDEV_BASE%\_Toolchains\loadenv_DotNet.cmd"
```

The .NET loader reads `WINDEV_MODULE_DOTNET_DIR` from the generated module map and retains the extracted-folder and ISO fallback paths.

## Build from source

The following workflow builds the five modules currently supported by the automated builder system.

### Requirements

- Windows x64.
- Internet access for upstream downloads and package installation.
- Sufficient free disk space for downloads, temporary extraction, staging, and the completed modules.
- PowerShell for deployment and packaging.
- MSVC Build Tools and the Windows SDK only when rebuilding the native launcher.

The builders use the embedded CPython runtime where available and have documented fallbacks to a Python installation on PATH. Individual builders may have additional requirements; see their README files.

### 1. Build WinDev-Base

Build Base first. It supplies shared utilities used by the other builders, including the embedded Python runtime and portable build tools.

```bat
Builders\WinDev-Base\Build\Build.cmd plan
Builders\WinDev-Base\Build\Build.cmd build
```

### 2. Build WinDev-MSYS2

```bat
Builders\WinDev-MSYS2\Build\Build.cmd plan
Builders\WinDev-MSYS2\Build\Build.cmd build
```

The builder creates a fresh MSYS2 installation, installs the configured package inventory, applies the documented ITK/HDF5 compatibility fixes, validates the runtime, and stages the completed module. The pacman package archive cache is retained separately so later builds can reuse downloads when package versions still match.

### 3. Build WinDev-Python

```bat
Builders\WinDev-Python\Build\Build.cmd plan
Builders\WinDev-Python\Build\Build.cmd build
```

The builder discovers a compatible stable WinPython release, verifies its SHA-256 checksum, installs the configured packages using the staged WinPython interpreter, and validates the resulting module. It does not use MSYS2 Python for package installation.

### 4. Build WinDev-ToolChains

```bat
Builders\WinDev-ToolChains\Build\Build.cmd plan
Builders\WinDev-ToolChains\Build\Build.cmd build
```

The builder assembles LLVM/Clang, MinGW-w64 UCRT, and portable MSVC with the Windows SDK. Upstream release archives are checksum-verified before extraction.

By default, the MSVC setup retains the upstream interactive license prompt. For a deliberately unattended build, the operator can explicitly pass:

```bat
Builders\WinDev-ToolChains\Build\Build.cmd build --accept-msvc-license
```

Use this option only after reviewing the applicable Microsoft terms and confirming that you are authorized to accept them. The file **WinDev-ToolChains/accept_license_for_msvc.txt** is an informational notice, not an acceptance record or consent token.

### 5. Build WinDev-DotNet

~~~bat
Builders\WinDev-DotNet\Build\Build.cmd plan
Builders\WinDev-DotNet\Build\Build.cmd build
~~~

The builder prefers a sibling local MicrostructureStudio checkout and derives its .NET SDK release channel from that project's target framework. It selects the latest stable SDK in that channel from Microsoft's release metadata. For NuGet, it restores the project as authored (so the current checkout can build offline), then resolves a second latest-stable direct/transitive dependency graph. Both graphs and existing package-cache contents are carried into the portable module.

The builder does not pin a specific SDK patch version or maintain a hardcoded Avalonia/dependency inventory. The project file determines the target framework; NuGet.org determines the latest compatible stable package versions at build time. The builder does not silently modify the MicrostructureStudio source project file.

### Builder documentation and tests

Each builder has its own README with its configuration, requirements, commands, output layout, and validation details:

- [WinDev-Base Builder](Builders/WinDev-Base/README.md)
- [WinDev-MSYS2 Builder](Builders/WinDev-MSYS2/README.md)
- [WinDev-Python Builder](Builders/WinDev-Python/README.md)
- [WinDev-ToolChains Builder](Builders/WinDev-ToolChains/README.md)
- [WinDev-DotNet Builder](Builders/WinDev-DotNet/README.md)

Unit tests can be run independently. For example:

```bat
python -m unittest discover -s Builders\WinDev-Base\Build\tests -v
python -m unittest discover -s Builders\WinDev-MSYS2\Build\tests -v
python -m unittest discover -s Builders\WinDev-Python\Build\tests -v
python -m unittest discover -s Builders\WinDev-ToolChains\Build\tests -v
python -m unittest discover -s Builders\WinDev-DotNet\Build\tests -v
```

Unit tests validate builder logic. They do not replace a complete Windows build or runtime/compiler smoke test.

## Build the native launcher

The launcher is implemented in C++ using native Win32 APIs. Its source and build files are maintained in **WinDevLauncherBuilder/**.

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

Open an **x64 MSVC Developer Command Prompt** and run:

```bat
cd WinDevLauncherBuilder
build-msvc.cmd
```

The build requires **cl.exe**, **link.exe**, and **rc.exe**. It uses C++17, optimization, and **/MT** to statically link the MSVC runtime.

The generated executable remains in **WinDevLauncherBuilder/WinDev.exe**. It embeds the three terminal launcher scripts and the application icon. The scripts are extracted beside the executable when it starts.

The build script does not create a duplicate executable in the repository root. Deployment copies the launcher into the generated deployment directory.

See [WinDevLauncherBuilder](WinDevLauncherBuilder/README.md) for further details.

## Deploy the staged modules

After successfully building Base, MSYS2, Python, ToolChains, and DotNet, run:

```bat
Deploy.cmd
```

This invokes **Deploy.PS1**, which:

1. Selects the latest completed staging build for each of the five modules.
2. Checks that required runtime files and toolchain components are present.
3. Copies **WinDevLauncherBuilder/WinDev.exe** into the **WinDev/** deployment directory.
4. Generates **WinDev/WinDev-Modules.cmd** with the absolute paths of all five staged modules.

The resulting layout is intentionally small:

```text
WinDev/
├── WinDev.exe
└── WinDev-Modules.cmd
```

The large modules remain in their timestamped staging directories. The launcher and environment scripts resolve them through the generated module map. This is a **path-based, zero-copy deployment**: it does not copy the modules into WinDev/, and it does not create directory junctions or symbolic links.

**Important:** the generated module map contains absolute paths. Keep the staging directories at those locations while using this deployment. Run **Deploy.cmd** again after moving the repository, changing the output location, or rebuilding modules at new paths.

When the module map is absent, the launchers retain the traditional relative-directory and ISO discovery behaviour.

## Optional ISO packaging

The repository also contains a folder-to-ISO packaging workflow:

```bat
mkisozst-oscdimg.cmd
```

It uses **oscdimg.exe** to create ISO images and **zstd.exe** to compress them. The workflow operates on the module directories at the repository root; it is separate from the timestamped builder staging and path-based deployment workflow.

The packager uses metadata-based incremental change detection (relative paths, file sizes, and modification times), not full content hashing. Review its source and the module contents before using it to prepare release images.

## Repository layout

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
├── WinDev-MSYS2/
├── WinDev-Python/
├── WinDev-ToolChains/
├── WinDev-DotNet/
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
├── Deploy.cmd
├── Deploy.PS1
├── mkisozst-oscdimg.cmd
├── mkisozst-oscdimg.ps1
├── oscdimg.exe
└── LICENSE
```

**Builders/** contains build-time infrastructure. The module directories contain runtime payloads or module-specific source/configuration. **WinDevLauncherBuilder/** contains the native launcher source and its build output. Generated build caches, logs, work directories, and staging outputs are kept under **Build-Output/** and are not part of the source repository.

## Design principles

- Keep runtime modules independent.
- Separate build-time infrastructure from runtime payloads.
- Prefer official upstream sources and verify downloaded archives.
- Cache downloads to avoid unnecessary repeated transfers.
- Never modify the source module while building a staged result.
- Validate staged outputs before deployment or distribution.
- Keep module paths explicit rather than copying large runtimes during local deployment.
- Keep user and machine-specific configuration out of the shared runtime wherever practical.

## Known limitations

- WinDev is pre-alpha and active development continues.
- Some upstream package sources are rolling releases, so different builds may contain different versions. Check each module's **Build-Manifest.json**.
- The .NET builder derives its SDK release channel from the current MicrostructureStudio project target framework. SDK patch/build versions and NuGet package versions are discovered dynamically at build time.
- Path-based deployment depends on the absolute staging paths written into **WinDev-Modules.cmd**.
- The optional ISO packager uses metadata-based change detection rather than content hashes.
- A source checkout alone is not a complete runnable distribution; build the modules or use the published release assets.

## Contributing

Bug reports, suggestions, and contributions are welcome.

When reporting an issue, include:

- Windows version and architecture.
- WinDev release or module build ID.
- Selected terminal and development environment.
- Module format (path-based deployment, extracted directory, or ISO).
- Relevant error messages, build logs, and the module's build manifest where applicable.

## License

The WinDev-Builds repository is distributed under the [MIT License](LICENSE).

Third-party software included in a distribution remains subject to its respective licenses and redistribution requirements. In particular, review Microsoft's applicable terms before accepting and using the MSVC components.

## Author

**Harsh Kumar Narula**

[GitHub](https://github.com/harshn05)

---

*WinDev: One portable environment. Multiple development toolchains.*
