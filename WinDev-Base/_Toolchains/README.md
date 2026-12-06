# WinDev Toolchain Helpers

This directory contains helper scripts, utilities, and integration files used to initialize and manage WinDev development environments.

## Contents

| Category | Files | Purpose |
|---|---|---|
| Compiler Environments | `loadenv_MSVC.cmd`, `loadenv_MinGW.cmd`, `loadenv_Clang.cmd`, `loadenv_ClangMSVC.cmd`, `loadenv_ClangMinGW.cmd` | Resolve and initialize compiler toolchains. |
| Runtime Environments | `loadenv_DotNet.cmd`, `loadenv_WinPython.cmd`, `login_MSYS2_UCRT64.bat`, `loadenv_Linux.cmd`, `loadenv_VCPKG.cmd` | Locate and initialize the corresponding development environments. |
| Library Environments | `loadenv_MSVC_Libs.cmd`, `loadenv_MinGW_Libs.cmd`, `loadenv_Common_Libs.cmd` | Configure library paths and development dependencies. |
| MSYS2 Integration | `msys2-profile.sh` | Configure the MSYS2 shell, build helpers, Python integration, and Oh My Posh initialization. |
| Font Support | `loadMesloFonts.cmd` | Install and register the selected Meslo fonts for the current Windows user. |
| WinDev Protocol | `RegisterWindevProtocol.cmd`, `WinDevTaskLink.cmd` | Register and handle `windev://` links for launching ConEmu tasks. |
| Utilities | `resolve_ToolChains.cmd`, `cl_color.cpp`, `cl_color.exe` | Toolchain path resolution and compiler diagnostic support. |
| Icons | `_icons/` | Icons used by WinDev environments and integrations. |

## Environment Resolution

Toolchain loaders use `resolve_ToolChains.cmd` to locate the WinDev-ToolChains module. Other environment loaders use the WinDev environment-location mechanism and, where applicable, deployment-generated module paths.

## Notes

- These scripts configure the current terminal environment; they do not install the toolchains themselves.
- Environment variables and PATH entries are configured by the respective loader scripts.
- Some helpers depend on WinDev runtime variables and the corresponding modules being available.

