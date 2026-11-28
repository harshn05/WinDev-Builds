# WinDev Native C++ Launcher

This project builds a native Win32 launcher. The three CMD launchers are embedded
as RCDATA resources inside `WinDev.exe` and extracted beside the executable each
time it starts:

- `WinDev.cmd`
- `WinDev-ConEmu.cmd`
- `WinDev-Alacritty.cmd`

The CMD payloads are taken from the currently working `WinDev-embedded.py`.
Their batch logic is preserved. Since the files are extracted beside the EXE,
their original `%~dp0` root detection works naturally.

## Build

Open the WinDev MSVC/LLVM environment where `clang-cl.exe` and Windows SDK
`rc.exe` are available, then run:

```cmd
build.cmd
```

The build uses `/MT` to avoid a dependency on the MSVC runtime DLL.

## Output

`WinDev.exe` is the only launcher file required for distribution. On first run
and every subsequent run, it extracts/overwrites the three CMD files in its
own directory. The WinDev-Base directory or ISO and terminal modules remain
separate, as before.

## Notes

- This is a Windows x64 console application when built from an x64 toolchain.
- The executable directory must be writable because the CMD files are extracted
  there.
- The launcher waits for the selected batch process to exit, then returns to
  the menu.
- No Python runtime or PyInstaller bootloader is involved.
