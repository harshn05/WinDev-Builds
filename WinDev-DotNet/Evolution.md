# The Evolution of WinDev-DotNet

WinDev-DotNet is the newest module in the WinDev family. It emerged from my work on MicrostructureStudio, a desktop application built with an Avalonia/.NET managed interface and a native C++ core.

## The MicrostructureStudio requirement

MicrostructureStudio combines a managed application layer with native computational code. Developing it required a .NET SDK environment that could coexist with the existing WinDev tools and remain portable rather than depending on a conventional machine-wide SDK installation.

The first manual setup used the official Windows x64 binary ZIP distribution of the .NET SDK. The SDK was extracted directly into the `WinDev-DotNet` directory, and the WinDev-Base loader was configured to set `DOTNET_ROOT` and the related environment variables.

The initial SDK used for this setup was .NET SDK 11.0.100.

## Understanding the NuGet cache

The first normal MicrostructureStudio restore populated the NuGet global package cache automatically. There was no need to download each package manually. This clarified an important distinction in the portable environment: the package cache is part of what makes the setup useful offline, while some other caches are disposable and can be recreated.

The `Packages` cache is retained. The `HttpCache` is disposable, and transient scratch data can be recreated. Framework packs remain in the SDK's `packs` directory rather than being treated as ordinary NuGet packages.

## The offline test

A key test was to disconnect the machine from the internet and build and run MicrostructureStudio using the portable SDK and the populated package cache. The application built and ran successfully offline.

That test established that the module needed to preserve more than the SDK executable files. It also needed the package state required by the project so that a working development environment could be carried and reused without a network connection.

## From manual installation to a Builder

The WinDev-DotNet Builder automates SDK acquisition and package-cache preparation. It infers the SDK channel from the target framework used by the project, discovers the latest stable SDK in that channel, downloads the Windows x64 ZIP, and verifies it using Microsoft's release metadata.

For MicrostructureStudio, it can locate the neighbouring project file or accept an explicit project path. It captures the baseline dependency graph required by the project and also prepares a latest-stable package graph. Package resolution is processed iteratively, with a bounded number of passes, and the resulting package inventory is recorded.

The Builder does not rewrite the original project file. It builds the portable SDK and package cache in a timestamped staging directory. It also shuts down MSBuild servers and node reuse before staging operations that could otherwise encounter locked files.

## Integration with WinDev-Base

WinDev-Base provides the loader used to activate the .NET environment:

```bat
call "%WINDEV_BASE%\_Toolchains\loadenv_DotNet.cmd"
```

The loader configures the portable SDK location and NuGet package-cache location so that .NET tools can be used from the regular WinDev terminal environment.

## What WinDev-DotNet provides today

WinDev-DotNet provides a portable .NET SDK environment together with the NuGet package state needed by the targeted project workflows. Its development was driven directly by MicrostructureStudio, but the module follows the same architectural approach as the rest of WinDev: build independently, integrate through Base, retain the files needed for offline work, and avoid modifying the source project merely to accommodate the portable environment.
