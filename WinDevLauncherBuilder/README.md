# WinDev Native C++ Launcher

This project builds a native Win32 launcher for WinDev.

The launcher embeds the following resources directly into `WinDev.exe`:

- `WinDev.cmd`
- `WinDev-ConEmu.cmd`
- `WinDev-Alacritty.cmd`
- `WinDev.ico`

The three CMD launchers are embedded as RCDATA resources and extracted beside the executable every time it starts, overwriting existing copies.

The original batch logic is preserved. Since the files are extracted beside the EXE, their original `%~dp0` root detection continues to work naturally.

## Build

Open the WinDev MSVC environment where the following tools are available in `PATH`:

- `cl.exe` (MSVC C++ compiler)
- `link.exe` (MSVC linker)
- `rc.exe` (Windows Resource Compiler)

Run:

```cmd
build-msvc.cmd
```

The build uses `/MT` to statically link the MSVC runtime, avoiding a dependency on the MSVC runtime DLLs for the launcher itself.

## Output

`WinDev.exe` is the only launcher file required for distribution.

On every run, it extracts or overwrites the three CMD files in its own directory. The WinDev-Base directory or ISO and terminal modules remain separate, as before.

The executable also contains the WinDev application icon.

## Behaviour

- Displays the terminal selection menu once.
- Automatically selects Windows Terminal (option 1) if no input is received within 3 seconds.
- Supports Windows Terminal, ConEmu, and Alacritty + Zellij.
- Launches the selected batch script only once and exits afterward.
- `Q` exits without launching a terminal.

## Notes

- This is a Windows x64 console application when built from an x64 MSVC toolchain.
- The executable directory must be writable because the CMD files are extracted there.
- No Python runtime or PyInstaller bootloader is involved.
- The launcher uses native Win32 APIs and embeds its resources directly into the executable.