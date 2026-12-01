# WinDev Native C++ Launcher

This project builds a native Win32 launcher for WinDev.

The launcher embeds the following resources directly into `WinDev.exe`:

- `WinDev.cmd`
- `WinDev-ConEmu.cmd`
- `WinDev-Alacritty.cmd`
- `WinDev.ico`

The three CMD launchers are embedded as RCDATA resources and extracted beside the executable every time it starts, overwriting existing copies.

## Build

Open the WinDev MSVC x64 Developer Command Prompt where these tools are available in `PATH`:

- `cl.exe` (MSVC C++ compiler)
- `link.exe` (MSVC linker)
- `rc.exe` (Windows Resource Compiler)

Run:

```cmd
build-msvc.cmd
```

The build uses `/MT` to statically link the MSVC runtime. On success, `build-msvc.cmd` also copies the newly built executable to the repository root as `WinDev.exe`, which is the executable consumed by `Deploy.PS1`.

## Output

`WinDev.exe` is the only launcher file required for distribution. The executable contains the WinDev application icon and the three CMD scripts.

The executable directory must be writable because the CMD files are extracted beside it on every launch.

## Path-based module deployment

`Deploy.PS1` selects the latest valid staged builds of `WinDev-Base`, `WinDev-MSYS2`, and `WinDev-Python`. It writes a small `WinDev-Modules.cmd` configuration file beside `WinDev.exe` containing their absolute paths.

The launchers read this file and use the modules directly from their staging directories. They do not copy the modules, create directory junctions, or create symbolic links. This is suitable for locations such as Windows Sandbox mapped folders where junction creation may be denied.

The module map is optional. When it is absent, the launchers retain the original relative-directory and ISO discovery behaviour.

Because the CMD scripts are embedded in `WinDev.exe`, rebuild `WinDev.exe` after changing any file under `WinDevLauncherBuilder`:

```cmd
build-msvc.cmd
```

Then deploy with:

```cmd
Deploy.cmd
```

## Behaviour

- Displays the terminal selection menu once.
- Automatically selects Windows Terminal (option 1) if no input is received within 3 seconds.
- Supports Windows Terminal, ConEmu, and Alacritty + Zellij.
- Launches the selected batch script only once and exits afterward.
- `Q` exits without launching a terminal.
- Supports modules located in separate staging directories through `WinDev-Modules.cmd`.

## Notes

- This is a Windows x64 console application when built from an x64 MSVC toolchain.
- No Python runtime or PyInstaller bootloader is involved.
- The launcher uses native Win32 APIs and embeds its resources directly into the executable.
