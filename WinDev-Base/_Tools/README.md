# Portable Development Tools

The `_Tools` directory contains portable Windows development tools, command-line utilities, editors, and helper launchers used by the WinDev environment.

It follows a simple layout:

- **Program folders:** Complete application distributions and their supporting files.
- **Command launchers:** Small `.cmd` scripts that provide convenient entry points to applications stored in program folders.
- **Standalone executables:** Portable tools that can run directly from `_Tools` without requiring a separate application directory.

The WinDev-Base Builder manages selected packages in this directory. Package definitions, download sources, installation rules, and destinations are maintained in:

`Builders/WinDev-Base/Build/config/packages.toml`

Existing files and configurations that do not have an automated package rule are preserved from the source module.

---

## Directory Architecture

```text
_Tools/
│
├── cmake/              # CMake distribution
├── conan/              # Conan package manager
├── Cppcheck/           # Cppcheck distribution
├── doxygen/            # Doxygen distribution
├── graphviz/           # Graphviz distribution
├── helix/              # Helix editor
├── notepad++/          # Notepad++ distribution
├── nvim/               # Neovim distribution
├── PortableGit/        # Portable Git distribution
├── swigwin/            # SWIG for Windows
├── vscode/             # Visual Studio Code portable distribution
│   └── frozen-extensions/
│
├── cmake.cmd           # Application launchers
├── cmake-gui.cmd
├── code.cmd
├── conan.cmd
├── cpack.cmd
├── cppcheck.cmd
├── cppcheck-gui.cmd
├── ctest.cmd
├── dot.cmd
├── doxygen.cmd
├── hx.cmd
├── npp.cmd
├── nvim.cmd
├── swig.cmd
├── yazi.cmd
│
└── *.exe               # Standalone command-line utilities
```

The actual directory contents depend on the packages installed and preserved by the Builder.

## Program Folders

These directories contain complete application distributions, including executables and any required supporting files.

| Directory | Tool | Purpose |
|---|---|---|
| `cmake/` | CMake | Cross-platform build system generator |
| `conan/` | Conan | C and C++ package manager |
| `Cppcheck/` | Cppcheck | Static analysis for C and C++ |
| `doxygen/` | Doxygen | Source-code documentation generator |
| `graphviz/` | Graphviz | Graph and diagram visualization |
| `helix/` | Helix | Modal text editor with language-server support |
| `notepad++/` | Notepad++ | Source-code and text editor |
| `nvim/` | Neovim | Extensible Vim-based editor |
| `PortableGit/` | Git for Windows | Portable Git distribution and shell utilities |
| `swigwin/` | SWIG | Connects C/C++ code with languages such as Python and Java |
| `vscode/` | Visual Studio Code | Portable code editor and development environment |

The Builder has package definitions for these applications. Some packages are optional, and their availability depends on successful upstream asset resolution and installation.

## Command Launchers

The `.cmd` scripts provide convenient command-line entry points. They forward arguments to the corresponding application executable.

| Launcher | Target |
|---|---|
| `cmake.cmd` | `cmake/bin/cmake.exe` |
| `cmake-gui.cmd` | `cmake/bin/cmake-gui.exe` |
| `code.cmd` | `vscode/Code.exe` |
| `conan.cmd` | `conan/conan.exe` |
| `cpack.cmd` | `cmake/bin/cpack.exe` |
| `cppcheck.cmd` | `Cppcheck/cppcheck.exe` |
| `cppcheck-gui.cmd` | `Cppcheck/cppcheckgui.exe` |
| `ctest.cmd` | `cmake/bin/ctest.exe` |
| `dot.cmd` | `graphviz/bin/dot.exe` |
| `doxygen.cmd` | `doxygen/doxygen.exe` |
| `hx.cmd` | `helix/hx.exe` |
| `npp.cmd` | `notepad++/notepad++.exe` |
| `nvim.cmd` | `nvim/bin/nvim.exe` |
| `swig.cmd` | `swigwin/swig.exe` |
| `yazi.cmd` | Yazi terminal file manager |

These launchers use paths relative to their own location, rather than relying on hardcoded installation paths.

### Visual Studio Code Launcher

`code.cmd` provides additional integration for the portable VS Code distribution.

It:

- Launches the local `Code.exe`.
- Uses a separate user-data directory under `%WINDEVTEMP%`.
- Uses the frozen extension collection.
- Disables automatic updates and telemetry.
- Keeps writable user data separate from the portable application payload.

See the `vscode/frozen-extensions/` directory for details about the frozen extension collection.

### Yazi Launcher Note

The current `yazi.cmd` launcher targets:

`_Tools/yazi/yazi.exe`

The Builder's current Yazi package configuration extracts `yazi.exe` and `ya.exe` directly into `_Tools/`.

These paths are not currently aligned. The launcher and package destination should be reconciled separately before relying on `yazi.cmd`.

## Standalone Executables

Standalone utilities are placed directly in `_Tools`. They can be invoked without navigating into a separate application directory.

### Build Systems and Package Management

| Executable | Purpose |
|---|---|
| `ccache.exe` | Compiler cache for faster C/C++ recompilation |
| `jom.exe` | Parallel alternative to `nmake`, useful for Qt and MSVC builds |
| `just.exe` | Command runner for project-specific recipes |
| `ninja.exe` | Small, fast build system commonly used with CMake |
| `uv.exe` | Python package and project manager |
| `uvx.exe` | Runs Python tools in temporary environments |
| `uvw.exe` | Additional executable distributed with uv |

### Code Analysis and Development

| Executable | Purpose |
|---|---|
| `clang-format.exe` | Automatic source-code formatting |
| `cppcheck.exe` | C/C++ static analysis executable, also available through the Cppcheck program folder |
| `cpldd.exe` | Windows deployment utility for resolving and copying non-system DLL dependencies |
| `ruff.exe` | Fast Python linter and formatter |
| `swig.exe` | SWIG interface generator, also available through `swigwin/` |

### Document Processing and Typesetting

| Executable | Purpose |
|---|---|
| `pandoc.exe` | Universal document converter |
| `typst.exe` | Modern markup-based typesetting system |
| `tokei.exe` | Source-code statistics and language-based line counting |

### Terminal, Search and File Management

| Executable | Purpose |
|---|---|
| `aria2c.exe` | Multi-protocol command-line download utility |
| `fd.exe` | Fast alternative to the traditional `find` command |
| `fs.exe` | Folder Size Explorer CLI |
| `fzf.exe` | Interactive command-line fuzzy finder |
| `hyperfine.exe` | Command-line benchmarking tool |
| `lazygit.exe` | Terminal UI for Git repositories |
| `nano.exe` | Lightweight terminal text editor |
| `nu.exe` | Nushell, a structured-data-oriented shell |
| `rg.exe` | ripgrep, fast recursive text search |
| `tinta.exe` | Terminal text color and styling utility |
| `yazi.exe` | Terminal file manager |
| `ya.exe` | Yazi companion executable |

### Compression and Archive Utilities

| Executable | Purpose |
|---|---|
| `7z.exe` | 7-Zip command-line archive utility |
| `zstd.exe` | Zstandard compression and decompression utility |

## cpldd: Windows DLL Deployment Utility

**cpldd** is a Windows deployment utility for Qt and non-Qt C/C++ applications.

It helps identify and collect non-system DLL dependencies required by an executable, making it useful when preparing portable application deployments.

Project repository:

https://github.com/harshn05/cpldd

The WinDev-Base Builder downloads the upstream `cpldd.zip` release asset and extracts only:

`cpldd.exe`

The Python source file (`cpldd.py`) and other archive contents are intentionally excluded from the automated WinDev-Base package.

## Frozen Visual Studio Code Extensions

The `vscode/frozen-extensions/` directory contains the frozen VS Code extension collection maintained by the WinDev-Base Builder.

The extension list is maintained separately:

https://github.com/harshn05/my_vscode_extensions_list/blob/main/extensions.txt

Use the Builder's explicit `freeze-vscode` command to refresh the collection.

The frozen extension directory is maintained separately from VS Code's writable user data and active extension configuration.

See:

`vscode/frozen-extensions/README.md`

## Package Management

The WinDev-Base Builder uses `config/packages.toml` as the authoritative source for automated package management.

It defines:

- Package enablement and required or optional status.
- Upstream repositories and direct download URLs.
- Release asset matching rules.
- Installation methods.
- Destination directories.
- Selected archive contents.
- Files and configurations that must be preserved.

The Builder supports GitHub releases, direct downloads, WinGet packages, MSI extraction, ZIP archives, and other configured package sources.

Not every tool in `_Tools` is automatically downloaded or updated. Files without a configured package rule are carried forward from the existing WinDev-Base source directory.

## Design Principles

- Keep application distributions self-contained and portable.
- Use lightweight launchers for convenient command-line access.
- Avoid unnecessary additions to the Windows system PATH.
- Keep writable application data separate from distributed application payloads where applicable.
- Preserve user-maintained configurations and custom files during package updates.
- Prefer official upstream releases and package sources.
- Keep package installation and maintenance rules in the Builder configuration.

---

**WinDev-Base | Portable Development Tools**
