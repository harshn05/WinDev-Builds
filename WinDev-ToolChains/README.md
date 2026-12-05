# WinDev-ToolChains

## Overview

WinDev-ToolChains provides three compiler toolchain environments:

- **Clang / LLVM:** MSVC-compatible Clang toolchain. It can also be used with MinGW, using [loadenv_ClangMinGW.cmd](../WinDev-Base/_Toolchains/loadenv_ClangMinGW.cmd)
- **MinGW-w64:** GCC-based Windows toolchain using the UCRT runtime.
- **MSVC:** Portable Microsoft C/C++ compiler and Windows SDK.

The ToolChains Builder prepares these environments from their
respective upstream distributions and records release information
and SHA-256 hashes in `Build-Manifest.json`.

```text
WinDev-ToolChains/
├── accept_license_for_msvc.txt
├── clang/
│   ├── bin/
│   ├── include/
│   ├── lib/
│   ├── libexec/
│   └── share/
├── mingw64/
│   ├── bin/
│   ├── include/
│   ├── lib/
│   ├── libexec/
│   ├── mingwvars.bat
│   ├── share/
│   ├── version_info.txt
│   └── x86_64-w64-mingw32/
├── msvc/
│   ├── VC/
│   ├── Windows Kits/
│   └── setup_x64.bat
└── Build-Manifest.json
```

The builder also keeps the selected upstream release information and SHA-256 hashes in `Build-Manifest.json`.

## Toolchains

### Clang / LLVM

The `clang` directory is built from the official Windows x64 MSVC-compatible LLVM release archive:

https://github.com/llvm/llvm-project/releases/latest

The builder selects the latest stable `clang+llvm-*-x86_64-pc-windows-msvc.tar.zst` asset, verifies its SHA-256 digest from the GitHub release API, and extracts it into `clang/`.

### MinGW-w64

The `mingw64` directory is built from WinLibs:

https://github.com/brechtsanders/winlibs_mingw/releases/

The builder selects the latest stable x86_64 POSIX / SEH / UCRT `.7z` package and verifies its SHA-256 digest before extraction.

### Portable MSVC and Windows SDK

The `msvc` directory is generated using the upstream portable MSVC script:

https://gist.github.com/mmozeiko/7f3162ec2988e81e56d5c4e22cde9977

The script downloads the MSVC compiler/linker tools and Windows SDK without requiring the full Visual Studio installation. The output includes the relative `setup_x64.bat` environment initializer.

`portable-msvc.py` is a build-time tool and is kept in the ToolChains Builder's download cache. It is not required in the runtime module.

## MSVC license awareness

`accept_license_for_msvc.txt` is an informational notice for WinDev users. It is included to make users aware that using MSVC involves Microsoft's Visual Studio license terms and associated restrictions.

**This file is not a consent record and does not mean that a user has accepted the license.** The ToolChains Builder does not inspect this file to determine consent. By default, the upstream script displays the relevant Microsoft license URL and asks the user directly for an interactive Y/N decision.

For an unattended build, an operator may explicitly pass `--accept-msvc-license` to the ToolChains Builder. This forwards `--accept-license` to the upstream script and bypasses its prompt. Use this option only after reviewing the applicable terms and confirming that you are authorized to accept them for the intended installation. The builder cannot determine or grant that authority.

Users should review the applicable terms before accepting and using MSVC. The license terms are published by Microsoft:

https://go.microsoft.com/fwlink/?LinkId=2327714

## Loading environments

WinDev-Base provides the environment loaders:

- `loadenv_MSVC.cmd`
- `loadenv_MinGW.cmd`
- `loadenv_Clang.cmd`
- `loadenv_ClangMSVC.cmd`
- `loadenv_ClangMinGW.cmd`

The loaders resolve this module through `WinDev-Modules.cmd` in path-based deployments. Traditional `WinDev-ToolChains` folder and ISO layouts remain supported.
