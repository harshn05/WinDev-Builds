from __future__ import annotations

from pathlib import Path
import subprocess


FULL_REQUIRED_LAUNCHERS = [
    "IDLE (Python GUI).exe",
    "Jupyter Lab.exe",
    "Jupyter Notebook.exe",
    "Spyder reset.exe",
    "Spyder.exe",
    "VS Code.exe",
    "WinPython Command Prompt.exe",
    "WinPython Control Panel.exe",
    "WinPython Interpreter.exe",
    "WinPython Powershell Prompt.exe",
]
FULL_REQUIRED_DIRECTORIES = ["notebooks", "python", "scripts", "t", "wheelhouse"]
MINIMAL_REQUIRED_DIRECTORIES = ["python", "scripts"]


def validate(
    module_root: Path,
    expected_python_version: tuple[int, int, int] | str,
    build_mode: str = "full",
) -> dict:
    if build_mode not in {"minimal", "full"}:
        raise ValueError(f"Unknown WinDev-Python build mode: {build_mode!r}")

    required_files = FULL_REQUIRED_LAUNCHERS if build_mode == "full" else []
    required_dirs = FULL_REQUIRED_DIRECTORIES if build_mode == "full" else MINIMAL_REQUIRED_DIRECTORIES
    missing_files = [name for name in required_files if not (module_root / name).is_file()]
    missing_dirs = [name for name in required_dirs if not (module_root / name).is_dir()]
    python = module_root / "python" / "python.exe"
    if not python.is_file():
        missing_files.append("python/python.exe")
    env_bat = module_root / "scripts" / "env.bat"
    if not env_bat.is_file():
        missing_files.append("scripts/env.bat")
    if missing_files or missing_dirs:
        raise RuntimeError(
            f"WinPython {build_mode} layout validation failed. Missing files: "
            + (", ".join(missing_files) or "none")
            + "; missing directories: "
            + (", ".join(missing_dirs) or "none")
        )

    version_text = subprocess.check_output(
        [str(python), "-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')"],
        text=True, stderr=subprocess.STDOUT,
    ).strip()
    expected = (
        ".".join(map(str, expected_python_version))
        if not isinstance(expected_python_version, str)
        else expected_python_version
    )
    if version_text != expected:
        raise RuntimeError(
            f"WinPython runtime {version_text} does not match the MSYS2 UCRT64 Python version {expected}"
        )
    return {
        "build_mode": build_mode,
        "python_executable": str(python),
        "python_version": version_text,
        "launchers": len(required_files),
        "directories": required_dirs,
    }
