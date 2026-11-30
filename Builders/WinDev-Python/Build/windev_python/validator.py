from __future__ import annotations

from pathlib import Path
import subprocess

REQUIRED_LAUNCHERS = [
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
REQUIRED_DIRECTORIES = ["notebooks", "python", "scripts", "t", "wheelhouse"]


def validate(module_root: Path, expected_python_minor: int = 14) -> dict:
    missing_files = [name for name in REQUIRED_LAUNCHERS if not (module_root / name).is_file()]
    missing_dirs = [name for name in REQUIRED_DIRECTORIES if not (module_root / name).is_dir()]
    python = module_root / "python" / "python.exe"
    if not python.is_file():
        missing_files.append("python/python.exe")
    env_bat = module_root / "scripts" / "env.bat"
    if not env_bat.is_file():
        missing_files.append("scripts/env.bat")
    if missing_files or missing_dirs:
        raise RuntimeError(
            "WinPython layout validation failed. Missing files: "
            + (", ".join(missing_files) or "none")
            + "; missing directories: "
            + (", ".join(missing_dirs) or "none")
        )
    version_text = subprocess.check_output(
        [str(python), "-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')"],
        text=True, stderr=subprocess.STDOUT,
    ).strip()
    major, minor, *_ = (int(part) for part in version_text.split("."))
    if major != 3 or minor != expected_python_minor:
        raise RuntimeError(
            f"Python runtime {version_text} is incompatible with the existing WinDev-Base launcher contract; "
            f"expected Python 3.{expected_python_minor}.x"
        )
    return {
        "python_executable": str(python),
        "python_version": version_text,
        "launchers": len(REQUIRED_LAUNCHERS),
        "directories": REQUIRED_DIRECTORIES,
    }
