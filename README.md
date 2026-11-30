# WinDev

**Portable · Scientific · Development**

A portable, modular Windows development environment for scientific computing, C/C++ development, and general-purpose software engineering.

WinDev brings compilers, toolchains, libraries, developer utilities, Python, and terminal workflows together in a relocatable environment. It is designed to keep development tools self-contained without requiring permanent system-wide installations.

> **Status: Pre-alpha / Active Development**
>
> WinDev is under active development. Features, module layouts, and launcher behaviour may change between builds.

## Overview

WinDev is built around a modular architecture. Instead of maintaining one large monolithic installation, it separates shared tools and configurations from individual development environments.

Modules can be used either as extracted directories or as mountable ISO images. The launcher automatically locates the required modules and initializes the selected development environment.

Currently targeting Windows x64.

## Features

- **Modular architecture:** Independent Base, MSYS2, Python, ToolChains and .NET modules.
- **Portable-first:** Tools and configurations organized within the WinDev directory structure.
- **ISO-based distribution:** Modules can be distributed as compressed ISO images.
- **Multiple toolchains:** MSYS2/UCRT64, MinGW, MSVC and LLVM/Clang environments.
- **Python integration:** Dedicated WinPython environment with native build integration.
- **Multiple terminals:** Windows Terminal, ConEmu and Alacritty + Zellij.
- **Developer utilities:** CMake, Ninja, Git, VS Code, Neovim, Cppcheck, Doxygen and more.
- **Native launcher:** Lightweight Win32 C++ executable with embedded launcher scripts.
- **Custom shell experience:** Clink, Oh My Posh, custom themes and compiler diagnostics.

## Architecture

WinDev is organized into independently maintained modules.

| Module | Description |
|---|---|
| `WinDev.exe` | Native launcher |
| `WinDev-Base` | Common tools, configurations, fonts and environment scripts |
| `WinDev-MSYS2` | MSYS2 distribution and development packages |
| `WinDev-Python` | WinPython distribution and Python packages |
| `WinDev-ToolChains` | Additional compiler and toolchain components |
| `WinDev-DotNet` | .NET environment module |

Each module can exist as a directory or an ISO image.

### Module resolution

WinDev uses the following resolution order:

1. Existing extracted module directory.
2. Already-mounted volume with the expected volume label.
3. Local ISO image, mounted automatically when required.

This allows development using ordinary directories while retaining the ability to distribute immutable, independently packaged ISO modules.

## Getting Started

### Download

Download the latest available build from:

**[WinDev Releases](https://github.com/harshn05/WinDev-Builds/releases)**

Extract the downloaded distribution while preserving its directory structure.

Keep `WinDev.exe` alongside the module directories or ISO images.

### Launch

Run:

```cmd
WinDev.exe
```

Select your preferred terminal:

| Option | Terminal |
|---|---|
| 1 | Windows Terminal |
| 2 | ConEmu |
| 3 | Alacritty + Zellij |
| Q | Exit |

Windows Terminal is selected automatically if no input is received within three seconds.

## Development Environments

WinDev currently supports the following environment profiles:

| Environment | Description |
|---|---|
| MSYS2 | MSYS2 UCRT64 environment |
| Python | WinPython |
| MinGW | MinGW GCC |
| MSVC | Microsoft Visual C++ |
| ClangMinGW | Clang targeting MinGW |
| ClangMSVC | Clang targeting MSVC |
| Python + MSYS2 | Python integrated with MSYS2 |
| Python + MinGW | Python with MinGW |
| Python + MSVC | Python with MSVC |
| Python + ClangMinGW | Python with Clang/MinGW |
| Python + ClangMSVC | Python with Clang/MSVC |

The actual availability of an environment depends on the modules included in the distribution.

## Developer Tooling

WinDev-Base provides a shared collection of portable development utilities.

Some of the included tools are:

**Build systems:** CMake, Ninja, JOM, Conan, ccache.

**Compilers:** GCC, MinGW, MSVC and LLVM/Clang.

**Editors:** Visual Studio Code, Neovim, Helix and Notepad++.

**Code analysis:** Cppcheck, clang-format and Ruff.

**Documentation:** Doxygen, Graphviz, Pandoc and Typst.

**Terminal utilities:** ripgrep, fd, fzf, lazygit, Yazi and Nushell.

**Python ecosystem:** WinPython, pip and additional scientific Python packages.

Tool availability depends on the installed modules.

## Building the Native Launcher

The launcher is implemented in native C++ using Win32 APIs.

Source files are located in:

```text
WinDevLauncherBuilder/
├── WinDevLauncher.cpp
├── WinDevLauncher.rc
├── WinDev.ico
├── WinDev.cmd
├── WinDev-ConEmu.cmd
├── WinDev-Alacritty.cmd
└── build-msvc.cmd
```

### Requirements

- Windows x64
- MSVC C++ compiler
- Windows SDK
- Resource Compiler (`rc.exe`)
- MSVC linker (`link.exe`)

### Build

Open an MSVC Developer Command Prompt and execute:

```cmd
cd WinDevLauncherBuilder
build-msvc.cmd
```

The resulting `WinDev.exe` contains the three CMD launcher scripts and application icon as embedded resources.

At runtime, the scripts are extracted beside the executable.

The launcher uses `/MT` to statically link the MSVC runtime.

See [WinDevLauncherBuilder](WinDevLauncherBuilder/README.md) for additional details.

## Building ISO Modules

WinDev includes an incremental ISO and Zstandard packaging workflow.

Run:

```cmd
mkisozst-oscdimg.cmd
```

The packaging scripts use:

- `oscdimg.exe` for ISO generation.
- `zstd.exe` for compression.

The packaging workflow:

1. Scans module files and their metadata.
2. Detects changes using relative paths, file sizes and modification times.
3. Skips unchanged modules.
4. Creates temporary ISO images.
5. Compresses ISO images using Zstandard.
6. Verifies compressed archives.
7. Publishes the new outputs only after successful verification.

Example outputs:

```text
WinDev-Base.iso
WinDev-Base.iso.zst

WinDev-MSYS2.iso
WinDev-MSYS2.iso.zst
```

The packaging script maintains manifests under `.win-dev-manifests`.

Note that change detection is metadata-based rather than content-hash-based.

## Repository Structure

```text
WinDev-Builds/
│
├── WinDev.exe
│
├── WinDevLauncherBuilder/
│   ├── WinDevLauncher.cpp
│   ├── WinDevLauncher.rc
│   ├── WinDev.ico
│   ├── WinDev.cmd
│   ├── WinDev-ConEmu.cmd
│   ├── WinDev-Alacritty.cmd
│   └── build-msvc.cmd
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
├── WinDev-Base/
│   ├── _GNU_Utils/
│   ├── _OhMyPosh/
│   ├── _Toolchains/
│   ├── _Tools/
│   ├── alacritty/
│   ├── clink/
│   ├── conemu/
│   └── terminal/
│
├── WinDev-MSYS2/
├── WinDev-Python/
├── WinDev-ToolChains/
├── WinDev-DotNet/
│
├── mkisozst-oscdimg.cmd
├── mkisozst-oscdimg.ps1
└── LICENSE
```

The `Builders/` directory contains module-specific build and maintenance infrastructure. These tools are maintained separately from the runtime modules and are not part of the distributed WinDev environment.

Some third-party binary distributions are maintained separately from the launcher and configuration source.

## Requirements

- Windows x64.
- Windows PowerShell for ISO mounting and packaging.
- Windows SDK and MSVC Build Tools for rebuilding the launcher.
- `oscdimg.exe` and `zstd.exe` for packaging ISO images.
- Sufficient writable disk space for temporary extraction and runtime data.

Individual tools may have additional requirements.

## Design Philosophy

WinDev follows a few simple principles:

- Keep development environments modular.
- Avoid unnecessary machine-wide configuration.
- Separate shared utilities from compiler-specific environments.
- Keep runtime data outside read-only ISO modules.
- Prefer reproducible and portable configurations.
- Make the environment useful for scientific computing as well as general software development.

## Known Limitations

WinDev is still evolving.

- Not all modules have complete setup documentation.
- Some modules may require manual preparation.
- A cloned repository is not necessarily a complete runnable binary distribution.
- Certain tools depend on Windows system components and external dependencies.
- The incremental packaging workflow uses metadata-based change detection.

## Contributing

Bug reports, suggestions and contributions are welcome.

When reporting an issue, include:

- Windows version and architecture.
- WinDev build or release version.
- Selected terminal.
- Module format (directory or ISO).
- Selected development environment.
- Relevant error messages or logs.

## License

The WinDev-Builds repository is distributed under the [MIT License](LICENSE).

Third-party software included in the distribution remains subject to its respective licenses and redistribution requirements.

## Author

**Harsh Kumar Narula**

[GitHub](https://github.com/harshn05)

---

*WinDev: One portable environment. Multiple development toolchains.*
