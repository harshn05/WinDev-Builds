# WinDev-DotNet

**Portable .NET SDK and NuGet environment for Windows development.**

WinDev-DotNet is a self-contained, portable .NET SDK environment used primarily for developing and building [MicrostructureStudio](https://github.com/harshn05/MicrostructureStudio).

It consists of the official Windows x64 .NET SDK distribution and a project-specific NuGet global-packages cache. The SDK and its NuGet dependencies are kept together so that development can continue without repeatedly downloading packages or depending on a system-wide .NET installation.

This module was first created manually. The automated builder was introduced later to reproduce and maintain the same working environment.

---

## 1. Original Manual Setup

The first WinDev-DotNet module was assembled manually, before any builder scripts existed.

The initial setup was deliberately simple:

1. Download the official Windows x64 .NET SDK binary ZIP from Microsoft.
2. Extract the ZIP contents directly into the `WinDev-DotNet` directory.
3. Configure the portable .NET and NuGet environment through the existing WinDev loader.
4. Compile MicrostructureStudio using its normal build workflow.

The original manual installation used **.NET SDK 11.0.100**, downloaded on December 2, 2026.

[Original .NET SDK 11.0.100 Windows x64 binary ZIP](https://dotnet.microsoft.com/en-us/download/dotnet/thank-you/sdk-11.0.100-windows-x64-binaries-zip)

This version is recorded here as part of the module's history. It is not a version restriction for future builds.

The binary ZIP distribution was used instead of the Windows installer. No system-wide .NET installation or registry configuration was needed.

### 1.1 Original directory structure

The extracted SDK provides the usual .NET directory layout:

```text
WinDev-DotNet/
├── LICENSE.txt
├── ThirdPartyNotices.txt
├── dnx.cmd
├── dotnet.exe
│
├── host/
│   └── fxr/
│       └── 11.0.0/
│
├── packs/
│   ├── Microsoft.AspNetCore.App.Ref/
│   ├── Microsoft.NETCore.App.Host.win-x64/
│   ├── Microsoft.NETCore.App.Ref/
│   └── Microsoft.WindowsDesktop.App.Ref/
│
├── sdk/
│   └── 11.0.100/
│
├── sdk-manifests/
│   └── 11.0.100/
│
├── shared/
│   ├── Microsoft.AspNetCore.App/
│   ├── Microsoft.NETCore.App/
│   └── Microsoft.WindowsDesktop.App/
│
├── templates/
│   └── 11.0.0/
│
└── NuGet/
    ├── HttpCache/
    ├── Packages/
    └── PluginsCache/
```

The NuGet scratch directory is not stored here; it remains user-local at `%LOCALAPPDATA%\NuGet\Scratch`.

The `NuGet` directory is not part of the extracted SDK archive. It is the portable NuGet package environment created and populated through normal project compilation.

---

## 2. NuGet: The Key to Portability

The most important part of WinDev-DotNet, apart from the SDK itself, is its `NuGet/Packages` directory.

This is the NuGet global-packages cache used by MicrostructureStudio.

It was not populated by manually downloading individual packages or maintaining a separate package list. The normal .NET build process populated it automatically.

### 2.1 How the original workflow worked

Before compiling MicrostructureStudio, the .NET environment was initialized from an open WinDev terminal:

```bat
call "%WINDEV_BASE%\_Toolchains\loadenv_DotNet.cmd"
```

The loader locates the .NET SDK and configures the portable NuGet environment.

In particular, it sets:

```bat
set "NUGET_ROOT=%DOTNET_ROOT%\NuGet"

set "NUGET_PACKAGES=%NUGET_ROOT%\Packages"

set "NUGET_HTTP_CACHE_PATH=%NUGET_ROOT%\HttpCache"

set "NUGET_PLUGINS_CACHE_PATH=%NUGET_ROOT%\PluginsCache"

set "NUGET_SCRATCH=%LOCALAPPDATA%\NuGet\Scratch"
```

Consequently, the .NET SDK uses the `NuGet/Packages` directory inside WinDev-DotNet instead of the default user-profile NuGet package directory.

No special NuGet commands or CMake modifications are required. The environment is inherited by applications launched from the WinDev terminal.

### 2.2 First compilation

On the first MicrostructureStudio compilation, the normal .NET build process performs NuGet dependency restoration.

The SDK automatically resolves and downloads all required direct and transitive dependencies into:

```text
WinDev-DotNet/
└── NuGet/
    └── Packages/
        ├── avalonia/
        ├── avalonia.desktop/
        ├── avalonia.themes.fluent/
        ├── avalonia.skia/
        ├── harfbuzzsharp/
        ├── harfbuzzsharp.nativeassets.win32/
        ├── skiasharp/
        ├── skiasharp.nativeassets.win32/
        ├── microcom.runtime/
        └── ...
```

Each package is stored in its own package-ID and version directory. The package contents include NuGet metadata, package archives, libraries, reference assemblies, build files, analyzers and runtime-specific assets as supplied by the package.

The cache may contain dependencies for multiple platforms, such as Windows, Linux, macOS and WebAssembly, depending on the resolved project dependency graph.

There is no need to download these packages separately or copy them manually.

### 2.3 Subsequent compilations

Once the dependencies have been downloaded, subsequent compilations reuse the packages already present in `NuGet/Packages`.

The typical workflow becomes:

```text
First compilation:
    Restore dependencies from NuGet.org
                    |
                    v
    Store packages in NuGet/Packages
                    |
                    v
    Compile MicrostructureStudio

Subsequent compilations:
    Reuse NuGet/Packages
                    |
                    v
    Compile MicrostructureStudio
```

As long as the required package versions are present and the dependency configuration has not changed, the project can be restored and compiled without downloading the same dependencies again.

This was the original portability objective: keep the SDK and the project's required NuGet packages together.

An offline compilation is therefore possible once the required packages have been restored successfully. Adding or changing dependencies, package versions, target frameworks or runtime identifiers may require additional packages and an initial online restore.

### 2.4 NuGet directory policy

| Directory | Purpose | Treatment |
|---|---|---|
| `NuGet/Packages` | Direct and transitive project dependencies | **Preserve** |
| `NuGet/HttpCache` | Temporary HTTP and metadata cache | Disposable |
| `NuGet/PluginsCache` | NuGet plugin cache | Preserve or recreate as needed |
| `%LOCALAPPDATA%\NuGet\Scratch` | NuGet temporary scratch data | User-local |

**Important:** Do not confuse the HTTP cache with the global-packages cache.

`HttpCache` can be cleared after use. `Packages` is the important portable dependency store and must be retained.

---

## 3. Automated Builder (Added Later)

After the manual setup was working reliably, an independent builder was introduced to automate the creation and maintenance of WinDev-DotNet.

The builder supports two build modes:

- **Minimal mode (default):** Obtains and stages the official .NET SDK binary distribution. Creates the portable NuGet directory layout, but does not restore, update or install NuGet packages. `NuGet/Packages` remains empty.
- **Full mode (`--full`):** Performs the baseline and latest-stable dependency workflows for MicrostructureStudio and populates the portable NuGet package cache.

Both modes validate the SDK and publish a completed timestamped module.

The builder does not install .NET system-wide, modify the Windows registry, or modify the MicrostructureStudio source repository.

Documentation and implementation:

- [WinDev-DotNet Builder](../Builders/WinDev-DotNet/README.md)
- [Builder source code](../Builders/WinDev-DotNet/Build/)
- [MicrostructureStudio](https://github.com/harshn05/MicrostructureStudio)

### 3.1 SDK version selection

The builder reads the current `TargetFramework` or `TargetFrameworks` from MicrostructureStudio's project file.

For example:

```xml
<TargetFramework>net11.0</TargetFramework>
```

This determines the .NET SDK release channel.

The builder then discovers the latest stable SDK version from Microsoft's official release metadata, selects the Windows x64 binary ZIP and verifies its SHA-512 checksum before extraction.

SDK patch versions are not hardcoded in the builder configuration.

### 3.2 NuGet dependency handling

NuGet dependency restoration and updates are performed only in **full mode (`--full`)**.

The builder uses a temporary copy of the MicrostructureStudio project file and performs two dependency workflows:

1. **Baseline restore:** Restores the project exactly as authored, including its current direct and transitive dependencies and runtime-specific packages.
2. **Latest-stable update:** Updates direct package references and resolves the latest stable compatible transitive dependency versions.

The updated dependency graph is scanned repeatedly when new transitive dependencies are introduced.

Both dependency graphs are retained in the portable NuGet cache. Existing complete package versions from earlier module builds are also preserved.

The builder does not silently modify the original MicrostructureStudio `.csproj`.

This separation allows the existing project to continue using its current dependency versions while the module also carries the latest-stable dependency environment.

In minimal mode, none of these NuGet restore or update operations are performed.

### 3.3 Builder commands

Run from the WinDev-Builds repository root:

```bat
Builders\WinDev-DotNet\Build\Build.cmd plan

Builders\WinDev-DotNet\Build\Build.cmd build

Builders\WinDev-DotNet\Build\Build.cmd build --full

Builders\WinDev-DotNet\Build\Build.cmd validate

Builders\WinDev-DotNet\Build\Build.cmd clean
```

The builder produces timestamped staging directories under:

```text
Build-Output/
├── Cache/
│   └── WinDev-DotNet/
│       └── NuGet/
│           └── Packages/
│
├── Downloads/
│   └── WinDev-DotNet/
│
├── Logs/
│
├── Work/
│
└── Staging/
    └── WinDev-DotNet-<build-id>/
        ├── Build-Status.json
        └── WinDev-DotNet/
            ├── dotnet.exe
            ├── sdk/
            ├── packs/
            ├── shared/
            ├── host/
            ├── templates/
            ├── sdk-manifests/
            ├── NuGet/
            │   ├── Packages/
            │   ├── HttpCache/
            │   ├── PluginsCache/
            │   └── PackageInventory.json
            └── Build-Manifest.json
```

In minimal mode, `NuGet/Packages` is created but remains empty. In full mode, it contains the restored baseline and latest-stable package graphs, along with retained complete package versions.

The original runtime source directory is not modified by the builder.

---

## 4. Deployment and Environment Integration

WinDev uses path-based deployment for its runtime modules.

The deployment script writes the selected DotNet staging directory into:

```text
WinDev/WinDev-Modules.cmd
```

The generated configuration includes:

```bat
set "WINDEV_MODULE_DOTNET_DIR=<absolute path to WinDev-DotNet>"
```

The shared Base module's `loadenv_DotNet.cmd` uses this path to locate the selected SDK.

It also retains the traditional extracted-directory and ISO fallback mechanisms.

### Initialize .NET

From an open WinDev terminal:

```bat
call "%WINDEV_BASE%\_Toolchains\loadenv_DotNet.cmd"
```

The loader configures:

- `DOTNET_ROOT`
- `DOTNET_ROOT_X64`
- `DOTNET_MULTILEVEL_LOOKUP`
- `NUGET_ROOT`
- `NUGET_PACKAGES`
- `NUGET_HTTP_CACHE_PATH`
- `NUGET_PLUGINS_CACHE_PATH`
- `NUGET_SCRATCH`
- `PATH`

Once initialized, all child processes launched from that terminal inherit the portable .NET and NuGet environment.

This includes CMake, Ninja, MSBuild and the project's normal build commands.

No project-specific NuGet path configuration is required in MicrostructureStudio.

---

## 5. Offline Portability

The primary objective of the portable NuGet environment is to avoid repeated dependency downloads and permit development without an active internet connection.

The intended workflow is:

1. Initialize the .NET environment using `loadenv_DotNet.cmd`.
2. Perform the first online compilation to populate the portable NuGet package cache.
3. When using the automated builder, a minimal build does not include restored NuGet packages. Perform an online restore/build before attempting offline compilation. Alternatively, use `build --full` to populate the portable NuGet cache during module creation.
4. Retain `NuGet/Packages` with the WinDev-DotNet module.
5. Disconnect from the internet.
6. Compile MicrostructureStudio again using the same project dependency configuration.

If all required packages and SDK components are already available locally, the project can restore from the portable cache and compile without contacting NuGet.org.

This behaviour was verified by successfully building and running MicrostructureStudio with the internet deliberately disabled.

The offline test is important because it verifies the complete development workflow, rather than merely checking whether `dotnet.exe` starts.

---

## 6. Design Principles

- Keep the .NET SDK self-contained and portable.
- Use the official Windows x64 binary distribution.
- Keep NuGet packages alongside the SDK.
- Let normal project compilation populate the NuGet package cache.
- Preserve previously downloaded package versions.
- Treat the HTTP cache as disposable, not the global-packages cache.
- Avoid machine-wide installations and registry dependencies.
- Keep the original manual setup documented even after automating it.
- Validate actual offline project compilation, not only SDK availability.

---

## Related Projects

- [WinDev-Builds](https://github.com/harshn05/WinDev-Builds)
- [MicrostructureStudio](https://github.com/harshn05/MicrostructureStudio)

---

*WinDev-DotNet: A portable .NET SDK, a persistent NuGet cache, and an offline-capable development environment.*
