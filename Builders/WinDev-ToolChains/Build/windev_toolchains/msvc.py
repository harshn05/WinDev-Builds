from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def build_portable_msvc(
    script: Path,
    runner_dir: Path,
    destination: Path,
    *,
    host: str,
    target: str,
    vs: str,
    msvc_version: str,
    sdk_version: str,
    accept_license: bool = False,
    logger,
) -> dict[str, str | bool]:
    """Run the upstream portable MSVC bootstrap.

    By default, the upstream script displays its own interactive Y/N prompt.
    The --accept-license argument is forwarded only when the caller explicitly
    supplies the builder's --accept-msvc-license opt-in.

    The downloads directory stays in runner_dir so verified upstream downloads
    can be reused between builds. Only the generated msvc directory is moved
    into the staged runtime module.
    """
    if not script.is_file():
        raise RuntimeError(f"portable-msvc.py not found: {script}")
    runner_dir.mkdir(parents=True, exist_ok=True)
    output = runner_dir / "msvc"
    if output.exists():
        shutil.rmtree(output)

    command = [
        str(Path(sys.executable)),
        str(script),
        f"--host={host}",
        f"--target={target}",
        f"--vs={vs}",
    ]
    if msvc_version:
        command.append(f"--msvc-version={msvc_version}")
    if sdk_version:
        command.append(f"--sdk-version={sdk_version}")

    if accept_license:
        command.append("--accept-license")
        logger.warning(
            "Explicit --accept-msvc-license opt-in detected. Forwarding --accept-license "
            "to portable-msvc.py. Confirm that you have reviewed the Microsoft terms "
            "and are authorized to accept them."
        )
    else:
        logger.info(
            "Starting portable MSVC bootstrap. The upstream Microsoft license question "
            "will be shown interactively; no acceptance flag is passed."
        )

    completed = subprocess.run(command, cwd=runner_dir, check=False)
    if completed.returncode != 0:
        raise RuntimeError(f"portable-msvc.py failed with exit code {completed.returncode}")

    # The upstream script exits successfully when the user answers N. Requiring
    # fresh output distinguishes that case from an actual completed install.
    if not (output / "VC" / "Tools" / "MSVC").is_dir():
        raise RuntimeError(
            "The MSVC bootstrap did not produce a toolset. The license may have been declined, "
            "or the upstream installation was incomplete. No staged MSVC environment was published."
        )
    if not (output / "Windows Kits" / "10" / "Include").is_dir():
        raise RuntimeError("The MSVC bootstrap did not produce Windows SDK headers")
    if not (output / "setup_x64.bat").is_file():
        raise RuntimeError("The MSVC bootstrap did not generate setup_x64.bat")

    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        shutil.rmtree(destination)
    shutil.move(str(output), str(destination))

    msvc_versions = sorted(
        path.name for path in (destination / "VC" / "Tools" / "MSVC").iterdir() if path.is_dir()
    )
    sdk_versions = sorted(
        path.name for path in (destination / "Windows Kits" / "10" / "bin").iterdir() if path.is_dir()
    )
    return {
        "msvc_toolset_versions": ", ".join(msvc_versions),
        "windows_sdk_versions": ", ".join(sdk_versions),
        "license_acceptance_mode": "explicit_cli_opt_in" if accept_license else "interactive_prompt",
        "accept_license_flag_passed": bool(accept_license),
    }
