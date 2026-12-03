from __future__ import annotations

import subprocess
from pathlib import Path


def _require(path: Path, label: str) -> None:
    if not path.is_file() and not path.is_dir():
        raise RuntimeError(f"Missing {label}: {path}")


def _version(executable: Path, label: str) -> str:
    completed = subprocess.run(
        [str(executable), "--version"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=30,
        check=False,
    )
    output = (completed.stdout or "").strip()
    if completed.returncode != 0 or not output:
        raise RuntimeError(f"{label} version check failed (exit {completed.returncode}): {executable}\n{output}")
    return output.splitlines()[0]


def validate(module: Path, *, full: bool = False) -> dict:
    module = module.resolve()
    clang = module / "clang"
    mingw = module / "mingw64"
    msvc = module / "msvc"

    clang_exe = clang / "bin" / "clang.exe"
    clang_cl_exe = clang / "bin" / "clang-cl.exe"
    gcc_exe = mingw / "bin" / "gcc.exe"
    gxx_exe = mingw / "bin" / "g++.exe"

    required = [
        (gcc_exe, "MinGW GCC compiler"), (gxx_exe, "MinGW G++ compiler"),
        (mingw / "include", "MinGW headers"), (mingw / "lib", "MinGW libraries"),
        (mingw / "libexec", "MinGW libexec directory"), (mingw / "share", "MinGW shared data"),
        (mingw / "x86_64-w64-mingw32", "MinGW target directory"),
        (mingw / "version_info.txt", "MinGW version information"),
        (mingw / "mingwvars.bat", "MinGW environment script"),
        (msvc / "setup_x64.bat", "MSVC setup script"),
        (msvc / "VC" / "Tools" / "MSVC", "MSVC toolset directory"),
        (msvc / "Windows Kits" / "10" / "Include", "Windows SDK headers"),
        (msvc / "Windows Kits" / "10" / "Lib", "Windows SDK libraries"),
    ]
    if full:
        required.extend([(clang_exe, "Clang compiler"), (clang_cl_exe, "Clang-CL compiler"),
            (clang / "include", "Clang headers"), (clang / "lib", "Clang libraries"),
            (clang / "libexec", "Clang libexec directory"), (clang / "share", "Clang shared data"),
            (clang / "lib" / "libomp.lib", "LLVM OpenMP import library")])
    for path, label in required:
        _require(path, label)

    msvc_toolsets = sorted(path for path in (msvc / "VC" / "Tools" / "MSVC").iterdir() if path.is_dir())
    if not msvc_toolsets:
        raise RuntimeError("No MSVC toolset version directory was found")
    cl_candidates = [
        path / "bin" / "Hostx64" / "x64" / "cl.exe"
        for path in msvc_toolsets
    ]
    cl_exe = next((path for path in cl_candidates if path.is_file()), None)
    if cl_exe is None:
        raise RuntimeError("MSVC x64 compiler was not found under VC/Tools/MSVC/*/bin/Hostx64/x64")
    link_exe = cl_exe.with_name("link.exe")
    _require(link_exe, "MSVC linker")

    sdk_versions = sorted(
        path.name for path in (msvc / "Windows Kits" / "10" / "bin").iterdir()
        if path.is_dir()
    ) if (msvc / "Windows Kits" / "10" / "bin").is_dir() else []
    if not sdk_versions:
        raise RuntimeError("No Windows SDK binary version directory was found")

    result = {
        "module": str(module),
        "build_mode": "full" if full else "minimal",
        "mingw_gcc": _version(gcc_exe, "MinGW GCC"),
        "mingw_gxx": _version(gxx_exe, "MinGW G++"),
        "msvc_toolset_versions": [path.name for path in msvc_toolsets],
        "msvc_cl_executable": str(cl_exe),
        "windows_sdk_versions": sdk_versions,
        "validated": True,
    }
    if full:
        result["clang"] = _version(clang_exe, "Clang")
        result["clang_cl"] = _version(clang_cl_exe, "Clang-CL")
    return result
