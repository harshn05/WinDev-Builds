from __future__ import annotations

from pathlib import Path

PROGRAM_FOLDERS = [
    "cmake", "conan", "Cppcheck", "doxygen", "graphviz", "helix",
    "notepad++", "nvim", "PortableGit", "swigwin", "vscode",
]

WRAPPERS = [
    "cmake-gui.cmd", "cmake.cmd", "code.cmd", "conan.cmd", "cpack.cmd",
    "cppcheck-gui.cmd", "cppcheck.cmd", "ctest.cmd", "dot.cmd",
    "doxygen.cmd", "hx.cmd", "npp.cmd", "nvim.cmd", "swig.cmd", "yazi.cmd",
]

MSYS2_FILES = [
    "axel.exe", "cygpath.exe", "ldd.exe", "strace.exe", "tree.exe",
    "msys-2.0.dll", "msys-crypto-4.dll", "msys-ssl-4.dll",
    "upx.exe", "ntldd.exe", "libstdc++-6.dll",
    "libwinpthread-1.dll", "libgcc_s_seh-1.dll",
]


STANDALONE_FILES = [
    "ccache.exe", "jom.exe", "just.exe", "ninja.exe", "ruff.exe",
    "uv.exe", "uvx.exe", "uvw.exe", "clang-format.exe",
    "pandoc.exe", "typst.exe",
    "fd.exe", "fs.exe", "fzf.exe", "hyperfine.exe", "lazygit.exe",
    "nano.exe", "nu.exe", "rg.exe", "tinta.exe", "tokei.exe",
    "yazi.exe", "7z.exe", "aria2c.exe", "zstd.exe", "cpldd.exe",
]


def validate_base(
    base_root: Path,
    required_directories: list[str],
    source_root: Path | None = None,
) -> list[str]:
    missing = [
        relative for relative in required_directories
        if not (base_root / relative).is_dir()
    ]
    if missing:
        raise RuntimeError("Missing required WinDev-Base directories: " + ", ".join(missing))

    documented_custom_files = [
        "_OhMyPosh/_themes/peru.omp.json",
        "_OhMyPosh/_themes/windev.omp.json",
        "alacritty/alacritty.toml",
        "alacritty/config.kdl",
        "alacritty/launch.bat",
        "alacritty/windev-layout.kdl",
        "clink/oh-my-posh.lua",
        "conemu/ConEmu.xml",
        "terminal/settings/settings.json",
    ]
    if source_root is not None:
        expected = [
            relative for relative in documented_custom_files
            if (source_root / relative).is_file()
        ]
    else:
        expected = documented_custom_files

    missing_files = [
        relative for relative in expected if not (base_root / relative).is_file()
    ]
    if missing_files:
        raise RuntimeError("Missing preserved custom file(s): " + ", ".join(missing_files))

    return []


def audit_tools_inventory(tools_root: Path) -> dict[str, list[str]]:
    """Report README inventory gaps. These are warnings, not build failures."""
    msys2_root = tools_root.parent / "_GNU_Utils" / "_MSYS2"
    return {
        "missing_msys2_files": [
            name for name in MSYS2_FILES if not (msys2_root / name).is_file()
        ],
        "missing_program_folders": [
            name for name in PROGRAM_FOLDERS if not (tools_root / name).is_dir()
        ],
        "missing_wrappers": [
            name for name in WRAPPERS if not (tools_root / name).is_file()
        ],
        "missing_standalone_files": [
            name for name in STANDALONE_FILES if not (tools_root / name).is_file()
        ],
    }
