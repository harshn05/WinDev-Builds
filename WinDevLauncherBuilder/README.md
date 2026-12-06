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

The build uses `/MT` to statically link the MSVC runtime. On success, `build-msvc.cmd` creates `WinDev.exe` inside `WinDevLauncherBuilder/`. This executable is consumed by `Deploy.PS1`, which copies it into the deployment directory.

## Output

`WinDev.exe` is the only launcher file required for distribution. The executable contains the WinDev application icon and the three CMD scripts.

The executable directory must be writable because the CMD files are extracted beside it on every launch.

## Path-based module deployment

`Deploy.PS1` resolves five runtime module slots from `Build-Output/Staging/` and writes their absolute paths to `WinDev-Modules.cmd` beside `WinDev.exe`.

- `WinDev-Base` is required.
- `WinDev-MSYS2`, `WinDev-Python`, `WinDev-ToolChains`, and `WinDev-DotNet` are optional.

For each module, deployment selects the newest staging directory whose matching module payload directory exists, then validates the required files for that module. A selected payload that is incomplete causes deployment to fail; it does not fall back to an older build. Missing optional modules are allowed and their paths are written as empty values.

The generated module map defines these variables:

| Variable | Runtime module |
|---|---|
| `WINDEV_MODULE_BASE_DIR` | `WinDev-Base` |
| `WINDEV_MODULE_MSYS2_DIR` | `WinDev-MSYS2` |
| `WINDEV_MODULE_PYTHON_DIR` | `WinDev-Python` |
| `WINDEV_MODULE_TOOLCHAINS_DIR` | `WinDev-ToolChains` |
| `WINDEV_MODULE_DOTNET_DIR` | `WinDev-DotNet` |

The launcher and WinDev-Base environment loaders consume these paths directly. The Base module provides the common loaders; the optional modules supply the corresponding MSYS2, WinPython, compiler toolchain, and .NET runtime payloads.

The deployment copies only `WinDev.exe` and the small module-map file into `WinDev/`. Runtime modules remain in their staging directories. It does not copy module payloads, create directory junctions, or create symbolic links. This is suitable for locations such as Windows Sandbox mapped folders where junction creation may be denied.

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
