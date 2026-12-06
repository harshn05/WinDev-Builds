# WinDev-DotNet Builder

The WinDev-DotNet Builder produces an independently staged, portable Windows x64 .NET SDK module and a project-specific NuGet package cache for [MicrostructureStudio](https://github.com/harshn05/MicrostructureStudio).

The builder is maintained separately from the runtime module. It does not install .NET system-wide, change the registry, or modify the MicrostructureStudio repository.

## What it builds

- The latest stable .NET SDK binary ZIP for the channel inferred from MicrostructureStudio's current `TargetFramework` / `TargetFrameworks` property.
- A portable NuGet directory layout with `Packages`, `HttpCache`, and `PluginsCache` directories, plus `PackageInventory.json`.
- In **default/minimal mode**, only the .NET SDK is installed. No NuGet restore, package update, or package installation is performed, and `NuGet/Packages` remains empty.
- In **full mode** (`--full`), the builder performs the existing baseline and latest-stable dependency workflow and populates the portable NuGet package cache.
- A `Build-Manifest.json` with the selected SDK release, official archive hash, project file hash, build mode, package inventory, and validation results.

The SDK channel is derived from the downloaded project's `TargetFramework` / `TargetFrameworks` property. For example, `net11.0` selects the .NET `11.0` release channel. The exact SDK patch/build version is never pinned in builder configuration: the builder reads the channel's current `latest-sdk` value from Microsoft's official release index at build time. The official SDK metadata uses an unversioned asset `name` such as `dotnet-sdk-win-x64.zip`; the versioned archive filename is in the asset URL. The builder selects the Windows x64 ZIP by RID and URL/name pattern, then verifies its SHA-512 digest before extraction. It uses the binary ZIP, not the Windows installer.

## NuGet dependency update policy

The default build is minimal and does not run any NuGet operation that downloads or installs packages. The project file is still read to infer the .NET SDK channel from its target framework. NuGet directory paths are created so the portable loader has the expected layout.

The `--full` build retains the dependency-update workflow described below.

The source project is `managed/MicrostructureStudio.csproj`. By default, the builder first looks for a sibling local checkout at `../MicrostructureStudio/managed/MicrostructureStudio.csproj`; this makes the cache correspond to the same working tree that is normally compiled from beside WinDev-Builds. When no sibling checkout exists, it downloads the configured MicrostructureStudio branch (default: `main`). You can override the source explicitly with `--project-file`.

The builder uses a temporary copy of that project and performs two restore paths with the staged SDK:

1. **Baseline restore:** restore the project exactly as authored for `win-x64` with self-contained publishing enabled. This captures every package/version required by the actual project's current `PackageReference` versions, including RID-specific native asset packages.
2. **Latest-stable update:** run `dotnet package update` to move direct `PackageReference` entries to the highest stable versions available from NuGet.org.
3. Restore the updated project, promote resolved transitive packages into temporary `PackageReference` entries, and update those to their highest stable versions too.
4. Repeat the dependency graph scan if updated packages introduce new transitive dependencies. The builder stops after eight update passes rather than publishing a graph that has not converged.
5. Validate dependency ranges and conflicts. If NuGet reports a package downgrade or incompatible graph, the builder fails rather than publishing an inconsistent cache.

Both the baseline and latest-stable graphs are retained in the portable `NuGet/Packages` cache. The builder also merges complete package versions from the existing `WinDev-DotNet/NuGet/Packages` source cache and the newest completed staging module before restoring. This prevents packages required by the user's current project from disappearing merely because the builder's temporary latest-update graph selected different versions.

The temporary project file is never copied into or written back to MicrostructureStudio. The latest-stable update is recorded in `NuGet/PackageInventory.json`; the local application project remains under the user's control. To make an application compile against the newly updated direct package versions, update its project references separately. The baseline graph ensures the current unmodified project can still restore offline.

SDK-owned framework/runtime packs remain aligned with the selected .NET SDK. They are not independently upgraded as ordinary NuGet packages.

The builder uses NuGet.org explicitly for this operation. Prerelease package versions are not requested. This gives the build a clear and reproducible source for the latest stable package selection, while the exact resolved versions are recorded in `NuGet/PackageInventory.json`.

## NuGet folder policy

The module layout is:

```text
WinDev-DotNet/
├── dotnet.exe
├── LICENSE.txt
├── ThirdPartyNotices.txt
├── dnx.cmd
├── host/
├── packs/
├── sdk/
├── sdk-manifests/
├── shared/
├── templates/
├── NuGet/
│   ├── Packages/             # MicrostructureStudio dependency packages
│   ├── HttpCache/            # Empty/disposable; recreated by the loader
│   ├── PluginsCache/         # Empty initially; recreated by the loader
│   └── PackageInventory.json
└── Build-Manifest.json
```

In minimal mode, `NuGet/Packages` is created but remains empty. In full mode, it contains complete package versions from both the project-as-authored baseline graph and the latest-stable update graph. Existing complete package versions in the local `WinDev-DotNet/NuGet/Packages` source directory and the newest completed staging module are merged forward rather than discarded. A separate persistent cache under `Build-Output/Cache/WinDev-DotNet/NuGet/Packages` avoids repeat downloads between builds. The package inventory distinguishes the baseline graph, latest-stable graph, and actual package folders carried by the module. Framework/reference packs already supplied by the selected SDK remain under the SDK's `packs/` directory and are recorded separately; they are not copied into `NuGet/Packages` a second time.

The HTTP cache and NuGet scratch data are not copied into the runtime module. The loader places scratch data in the user's local NuGet scratch directory.

## Requirements

- Windows x64.
- Internet access to Microsoft's .NET release metadata and SDK archive.
- Internet access to the MicrostructureStudio GitHub project file. Full mode additionally requires NuGet.org access.
- Python 3.11 or later. The builder prefers the embedded CPython runtime from WinDev-Base, then `py -3.11`, then `python.exe` on PATH.
- Enough free disk space for the SDK archive, extraction, NuGet download cache, staging, and package-cache copy.

Build WinDev-Base first to use its embedded Python runtime.

## Commands

Run from the WinDev-Builds repository root:

```bat
Builders\WinDev-DotNet\Build\Build.cmd plan
Builders\WinDev-DotNet\Build\Build.cmd build
Builders\WinDev-DotNet\Build\Build.cmd build --full
Builders\WinDev-DotNet\Build\Build.cmd validate
Builders\WinDev-DotNet\Build\Build.cmd clean
```

When a sibling `MicrostructureStudio` checkout exists, the builder uses it automatically. Otherwise, use `--project-file` to select the local working copy explicitly. Its target framework also determines which .NET SDK channel is selected:

```bat
Builders\WinDev-DotNet\Build\Build.cmd build --project-file "D:\src\MicrostructureStudio\managed\MicrostructureStudio.csproj"
```

Use a different output root:

```bat
Builders\WinDev-DotNet\Build\Build.cmd build --output-root "D:\WinDev-Build-Output"
```

Keep the temporary project and NuGet HTTP cache for diagnostics:

```bat
Builders\WinDev-DotNet\Build\Build.cmd build --keep-work
```

`plan` downloads only the small project file, derives its .NET SDK channel, discovers the current stable SDK, and prints the selected archive and hash without downloading the SDK archive. It reports minimal mode by default; pass `--full` to inspect the full NuGet workflow. `validate` checks the latest completed staging build, or a directory supplied through `--module-dir`.

## Build output

```text
Build-Output/
├── Build-Status/
│   └── WinDev-DotNet-<build-id>.json
├── Cache/
│   └── WinDev-DotNet/
│       └── NuGet/Packages/       # Persistent NuGet global-packages cache
├── Downloads/
│   └── WinDev-DotNet/           # Verified SDK binary ZIP
├── Locks/
│   └── WinDev-DotNet.lock
├── Logs/
│   └── WinDev-DotNet-<build-id>.log
├── Staging/
│   ├── .WinDev-DotNet-<build-id>.building/
│   └── WinDev-DotNet-<build-id>/
│       ├── Build-Status.json
│       └── WinDev-DotNet/
└── Work/
    └── WinDev-DotNet-<build-id>/  # Removed after build unless --keep-work
```

The original `WinDev-DotNet` source directory is not modified. A build is first assembled in a temporary staging candidate, validated, and then published by a same-volume rename as a timestamped completed build.

## Deployment integration

`Deploy.PS1` selects the newest staging directory containing a `WinDev-DotNet` module directory and adds its path to `WinDev/WinDev-Modules.cmd` as:

```bat
set "WINDEV_MODULE_DOTNET_DIR=D:\...\Build-Output\Staging\WinDev-DotNet-<build-id>\WinDev-DotNet"
```

`WinDev-Base/_Toolchains/loadenv_DotNet.cmd` prefers this path-based entry. The traditional extracted-folder and ISO lookup paths remain available when no module map is present. Run the loader from an open WinDev terminal with:

```bat
call "%WINDEV_BASE%\_Toolchains\loadenv_DotNet.cmd"
```

The loader sets `DOTNET_ROOT`, `DOTNET_ROOT_X64`, disables multi-level lookup, adds the portable SDK to `PATH`, and points `NUGET_PACKAGES`, `NUGET_HTTP_CACHE_PATH`, and `NUGET_PLUGINS_CACHE_PATH` into the module's `NuGet` directory. NuGet scratch remains user-local. Applications launched from that WinDev terminal inherit the portable package path; no CMake-specific NuGet configuration is required.

## Validation and tests

Run the builder tests with a development Python interpreter:

```bat
python -m unittest discover -s Builders\WinDev-DotNet\Build\tests -v
```

The tests cover release selection, stable SDK asset selection, archive integrity/path safety, NuGet project-reference parsing, configuration validation, and runtime module validation.

A full Windows build is still required to verify the live SDK archive, `dotnet package update`, NuGet.org restore, runtime-specific package graph, and portable `dotnet.exe` execution on the target machine.

## Build-server lifecycle

For .NET 11, the builder disables persistent MSBuild server/node reuse in its process environment and explicitly runs `dotnet build-server shutdown` before publishing or removing the staged SDK. This prevents SDK processes from retaining handles to the temporary staging directory during the final rename.
