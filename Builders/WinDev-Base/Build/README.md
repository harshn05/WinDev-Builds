# WinDev-Base Builder

A Python-standard-library build/update engine for the existing `WinDev-Base`
directory. `Build.cmd` is only the Windows entry point; package resolution,
parallel downloads, extraction, installation, validation and manifest creation
are handled by Python.

## Runtime

The builder uses the official Windows embeddable CPython distribution in
`Build\runtime`. On first run, `Build.cmd` uses an existing `py -3` or
`python.exe` only to run `bootstrap.py`. The bootstrap resolves the latest
stable Windows AMD64 embeddable package from python.org, downloads it and
installs it under `Build\runtime`.

After bootstrap, the builder uses only the embedded runtime. It does not use
WinPython, MSYS2 Python, pip, or third-party Python packages.

## Commands

From the repository root:

```bat
Builders\WinDev-Base\Build\Build.cmd plan --repo-root "%CD%"
Builders\WinDev-Base\Build\Build.cmd validate --repo-root "%CD%"
Builders\WinDev-Base\Build\Build.cmd build --repo-root "%CD%"
Builders\WinDev-Base\Build\Build.cmd build --jobs 6 --repo-root "%CD%"
```

`--jobs` controls concurrent package downloads. The default is 4.

## Build safety

- Existing `WinDev-Base` is copied into a timestamped staging directory.
- Package downloads are performed concurrently.
- Installation happens only after download completion.
- ZIP extraction rejects path traversal entries.
- Custom files listed in package configuration are preserved.
- The source `WinDev-Base` directory is never modified.
- `Build-Manifest.json` records resolved versions, URLs, SHA256 and outcomes.
- Failed optional packages are recorded without silently claiming success.
- Required package failures return a non-zero exit code.

## Current automated packages

- Oh My Posh: latest official `posh-windows-amd64.exe` URL.
- Meslo Nerd Fonts: latest Nerd Fonts release, four exact files from README.
- Windows Terminal: latest x64 ZIP, supplied settings directory preserved, `.portable` marker ensured.
- Alacritty: latest portable executable, supplied config/launch files preserved.
- Zellij: latest Windows MSVC x64 ZIP, `zellij.exe` and `zellij-terminal.exe`.
- Clink: latest portable ZIP, local `oh-my-posh.lua` preserved.
- ConEmu: latest `ConEmuPack.*.7z`, requires existing `_Tools\7z.exe`;
  optional because the upstream repository's release assets can change.
- BusyBox64u: README-described direct binary URL, optional; runs `busybox64u.exe --install .` inside the staged BusyBox folder.

## Preserved, not rebuilt

- `_GNU_Utils\\_MSYS2`: selected utilities are downloaded directly from the
  official MSYS2 `msys` and `ucrt64` binary repositories (`/msys/x86_64/`
  and `/mingw/ucrt64/`, respectively). The builder resolves latest package
  archives (including UCRT64's `-any.pkg.tar.zst` naming), caches and verifies downloads, decompresses
  `.pkg.tar.zst` archives with 7-Zip, and extracts only explicitly listed
  executable/DLL files. It does not install MSYS2 or run pacman.
- `_Toolchains`: helper programs, loader scripts, protocol integration, icons
  and custom executables are preserved.
- `_Tools`: all program folders, wrapper scripts and standalone binaries are
  preserved. The README documents many unrelated vendor distribution formats;
  they need dedicated, verified package rules before automatic replacement.
- Oh My Posh themes, Windows Terminal settings, Alacritty TOML/KDL files,
  Zellij layouts, Clink Lua integration, ConEmu.xml, custom launchers and icons
  are preserved.

## Test

On any Python 3.11+ development interpreter:

```bat
python -m unittest discover -s Builders\WinDev-Base\Build\tests -v
```

The embedded runtime is currently selected dynamically from python.org's
Windows downloads page. The build scripts have been syntax-checked and the
core tests can run cross-platform, but the first complete package build still
needs to be exercised on Windows.


## Optional `_Tools` package updates

The builder can also update these optional program folders when enabled in
`config/packages.toml`:

- Cppcheck: official x64 MSI release, extracted with 7-Zip into `_Tools/Cppcheck`.
- Graphviz: official GitLab generic-package 16.1.1 Windows x64 ZIP. The complete vendor tree is retained, including `bin` and runtime DLLs.
- Tinta: portable `tinta.exe` from the official `oipoistar/tinta` GitHub release; replaces the obsolete `MarkdownEditor.exe` inventory entry.
- Tokei: WinGet's `XAMPPRocky.Tokei` x64 portable package is downloaded (not installed) using `winget download`; the current community manifest declares version 12.1.2.
- Zstandard: official `meta/zstd` Windows x64 release ZIP (`zstd-v*-win64.zip`), extracted to the standalone `_Tools/zstd.exe`.
- SWIG: official `swigwin-4.5.1.zip` package from SourceForge.
- Neovim: latest stable `nvim-win64.zip` release.
- Visual Studio Code: official Microsoft Windows x64 ZIP archive, with local
  portable data preserved in `_Tools/vscode/data`.

`cpldd.exe` is downloaded from the latest `harshn05/cpldd` GitHub release.
The builder selects `cpldd.zip` and extracts only `cpldd.exe` into `_Tools`;
`cpldd.py` and all other archive contents are intentionally omitted.


## Frozen VS Code extensions

The extension source of truth is
`https://github.com/harshn05/my_vscode_extensions_list/blob/main/extensions.txt`.

Run this explicit maintenance command to resolve the latest compatible Windows
x64/universal Marketplace versions, download VSIX packages, and write SHA-256
metadata:

```bat
Builders\WinDev-Base\Build\Build.cmd freeze-vscode --repo-root "%CD%"
```

The command writes VSIX files, a copied `extensions.txt`, and
`extensions.lock.json` to:

`WinDev-Base\\_Tools\\vscode\\frozen-extensions`

Normal builds never contact the Marketplace for extensions. If a lock file is
present, the builder verifies each VSIX hash and installs the frozen packages
into VS Code's portable `data\\extensions` directory. If no lock file exists,
extension installation is skipped. Freeze is an explicit operation because it
updates versions and downloads potentially large files.

- Nano: WinGet's `GNU.Nano` manifest provides an architecture-neutral portable executable. The builder downloads it (without installing it) and copies it to `_Tools/nano.exe`.

- `fs.exe`: the GitHub release asset is already a standalone executable and is copied directly, never passed to archive extraction.

- cpldd: latest `cpldd.zip` release asset from `harshn05/cpldd`; extracts only `cpldd.exe` directly into `_Tools`.


## MSYS2 utility collection

The builder collects selected files into `_GNU_Utils\\_MSYS2` from nine
official MSYS2 packages: `axel`, `msys2-runtime`, `libopenssl`, `tree`,
`mingw-w64-ucrt-x86_64-upx`, `mingw-w64-ucrt-x86_64-ntldd`,
`mingw-w64-ucrt-x86_64-libstdc++`,
`mingw-w64-ucrt-x86_64-libwinpthread`, and
`mingw-w64-ucrt-x86_64-libgcc`. Only configured paths are copied; package
contents are not installed as a complete MSYS2 environment.
