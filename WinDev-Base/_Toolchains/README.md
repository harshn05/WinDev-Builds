# WinDev Toolchain Helpers

This directory contains helper scripts and utilities for initializing and managing WinDev development environments.

## Contents

| Category | Files | Purpose |
|---|---|---|
| Compiler Environments | `loadenv_MSVC.cmd`, `loadenv_MinGW.cmd`, `loadenv_Clang.cmd`, `loadenv_ClangMSVC.cmd`, `loadenv_ClangMinGW.cmd` | Resolve and initialize compiler toolchains. |
| Runtime Environments | `loadenv_DotNet.cmd`, `loadenv_WinPython.cmd`, `login_MSYS2_UCRT64.bat`, `loadenv_Linux.cmd`, `loadenv_VCPKG.cmd` | Locate and initialize development environments. |
| Library Environments | `loadenv_MSVC_Libs.cmd`, `loadenv_MinGW_Libs.cmd`, `loadenv_Common_Libs.cmd` | Configure library paths and development dependencies. |
| MSYS2 Integration | `msys2-profile.sh` | Configure the MSYS2 shell, build helpers, Python integration, and Oh My Posh initialization. |
| Font Support | `loadMesloFonts.cmd` | Install and register selected Meslo fonts for the current Windows user. |
| WinDev Protocol | `RegisterWindevProtocol.cmd`, `WinDevTaskLink.cmd` | Register and handle `windev://` links for launching ConEmu tasks. |
| Compiler Diagnostics | `cl_color.exe`, `cl_color.cpp` | Colorize MSVC compiler diagnostics using ANSI escape sequences. |
| Utilities | `resolve_ToolChains.cmd` | Resolve the WinDev-ToolChains module location. |
| Icons | `_icons/` | Icons used by WinDev environments and integrations. |

## cl_color: Colored MSVC Diagnostics

MSVC's `cl.exe` does not provide native diagnostic colorization equivalent to GCC or Clang. WinDev includes **cl_color**, a lightweight wrapper that adds color to MSVC compiler output.

It highlights diagnostic components such as file paths, line and column numbers, severity levels, error codes, quoted names, source-code snippets, and diagnostic caret lines.

The wrapper runs the compiler as a child process and preserves its exit code, allowing it to be used with existing build workflows.

WinDev's MSVC environment configures it as a CMake compiler launcher:

- `CMAKE_C_COMPILER_LAUNCHER=cl_color.exe`
- `CMAKE_CXX_COMPILER_LAUNCHER=cl_color.exe`

The MSVC build helper also enables `/diagnostics:caret` to provide the source snippets and caret information used by `cl_color`.

**Project:** [harshn05/cl_color](https://github.com/harshn05/cl_color)

## Environment Resolution

Compiler loaders use `resolve_ToolChains.cmd` to locate the WinDev-ToolChains module. Other environment loaders use the WinDev environment-location mechanism and, where applicable, deployment-generated module paths.

## Notes

- These scripts configure the current terminal environment; they do not install the toolchains themselves.
- Environment variables and PATH entries are configured by the respective loader scripts.
- Some helpers depend on WinDev runtime variables and the corresponding modules being available.
