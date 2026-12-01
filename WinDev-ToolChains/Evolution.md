# The Evolution of WinDev-ToolChains

WinDev-ToolChains is a later addition to the WinDev architecture. It grew from the need to maintain more than one native Windows compiler environment without tying those toolchains to a single runtime module.

## Why separate toolchains

WinDev-MSYS2 provides the GNU development environment used for much of the C++ and scientific-computing work. However, some projects need other compiler configurations, and it is useful to test software across different toolchains.

Rather than embedding every compiler distribution inside one module, WinDev-ToolChains gives the native toolchains their own independently maintained locations. WinDev-Base supplies the loader scripts that activate the selected environment.

## The three toolchain families

The current module brings together three distinct toolchain distributions:

### MinGW-w64

The MinGW-w64 environment is based on the WinLibs x86_64 POSIX/SEH/UCRT distribution. It provides a native Windows GCC toolchain and its associated development utilities.

### LLVM/Clang

The Clang environment uses the official LLVM Windows x64 archive targeting the MSVC-compatible Windows environment. It is kept separate from any Clang packages that may also be available through MSYS2. These are different distributions with different integration and runtime assumptions.

### Portable MSVC and Windows SDK

The MSVC environment is assembled using the upstream `portable-msvc.py` project. It obtains the compiler and linker tools together with the required Windows SDK components, without requiring a full Visual Studio installation. The resulting environment is configured through the supplied setup script.

## Integration through Base

The toolchains remain in their own module, while WinDev-Base provides the scripts used to load them. The available loaders cover MinGW, MSVC, Clang, Clang configured for MSVC, and Clang configured for MinGW, along with related library and vcpkg environment setup.

This design makes the selection explicit. It also avoids confusing the standalone toolchain distributions with the packages installed inside MSYS2.

## Builder automation and licensing

The WinDev-ToolChains Builder retrieves and stages each toolchain independently. It verifies official download hashes where available and records the completed module contents in its build manifest. The LLVM archive requires streaming Zstandard decompression with a sufficiently large window setting before extraction.

The portable MSVC workflow has an important licensing step. The Builder keeps the upstream licence prompt interactive by default. An explicit `--accept-msvc-license` option is available only when the user has reviewed and authorised the licence acceptance. The informational `accept_license_for_msvc.txt` file is not treated as proof of consent.

## What WinDev-ToolChains provides today

WinDev-ToolChains provides a common, portable location for native Windows compiler toolchains that can be activated from the WinDev terminal environment. It allows projects to use or compare GCC/MinGW, LLVM/Clang, and MSVC without bundling all of them into the same runtime module.

Its evolution reflects a broader WinDev principle: keep major components independently maintainable, but make them work together through a consistent Base layer.
