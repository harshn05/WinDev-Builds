from __future__ import annotations

import json
import logging
import shutil
import subprocess
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from .archive import extract_7z, normalize_winpython
from .download import download_verified
from .manifest import write_manifest
from .release import discover_latest
from .validator import validate


def _logger(path: Path) -> logging.Logger:
    path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("windev_python")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler = logging.FileHandler(path, encoding="utf-8")
    stream_handler = logging.StreamHandler()
    file_handler.setFormatter(formatter)
    stream_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


def _load_config(build_dir: Path):
    with (build_dir / "config" / "runtime.toml").open("rb") as stream:
        runtime = tomllib.load(stream)
    with (build_dir / "config" / "packages.toml").open("rb") as stream:
        packages = tomllib.load(stream)["packages"]["required"]
    if not packages or len(packages) != len(set(packages)):
        raise ValueError("packages.required must contain unique package names")
    return runtime, packages


def run(args) -> int:
    build_dir = Path(__file__).resolve().parents[1]
    repo_root = args.repo_root.resolve()
    runtime_config, packages = _load_config(build_dir)
    source = repo_root / runtime_config["build"]["source_directory"]
    output_root = (args.output_root or (repo_root / runtime_config["build"]["output_directory"])).resolve()
    compatibility = runtime_config["compatibility"]
    release = discover_latest(
        runtime_config["discovery"]["api_url"],
        int(compatibility["python_major"]),
        int(compatibility["python_minor"]),
        runtime_config["discovery"].get("checksum_inventory_url"),
    )

    if args.action == "plan":
        print("WinDev-Python runtime plan (live upstream discovery)")
        print(f"  WinPython release : {release.name}")
        print(f"  Release tag       : {release.tag}")
        print(f"  WinPython build   : {release.version}")
        print(f"  Python runtime    : {'.'.join(map(str, release.python_version))}")
        print(f"  Archive           : {release.archive_name}")
        print(f"  SHA-256           : {release.sha256}")
        print(f"  Release URL       : {release.release_url}")
        print("  Required packages : " + ", ".join(packages))
        print("  Runtime version is discovered on every build; no patch release is pinned.")
        return 0

    if args.action == "validate":
        result = validate(source, int(compatibility["python_minor"]))
        print(json.dumps(result, indent=2))
        return 0

    if not source.is_dir():
        raise RuntimeError(f"WinDev-Python source directory not found: {source}")

    build_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    downloads = output_root / "Downloads" / "WinPython"
    work = output_root / "Work" / f"WinDev-Python-{build_id}"
    staging_root = output_root / "Staging" / f"WinDev-Python-{build_id}"
    module_stage = staging_root / "WinDev-Python"
    log_path = output_root / "Logs" / f"WinDev-Python-{build_id}.log"
    logger = _logger(log_path)
    published = False
    work.mkdir(parents=True, exist_ok=False)
    staging_root.mkdir(parents=True, exist_ok=False)
    try:
        logger.info("Starting WinDev-Python build %s", build_id)
        logger.info("Selected upstream release: %s (%s)", release.name, release.version)
        shutil.copytree(source, module_stage, dirs_exist_ok=True)

        archive = downloads / release.archive_name
        status, digest = download_verified(release.archive_url, archive, release.sha256, logger)
        extracted = work / "extracted"
        extract_7z(archive, extracted, repo_root, logger)
        python_exe = normalize_winpython(extracted, module_stage, logger)

        logger.info("Upgrading pip in the staged WinPython interpreter")
        subprocess.run([str(python_exe), "-m", "pip", "install", "--upgrade", "pip"], check=True)
        logger.info("Installing required WinDev-Python packages: %s", ", ".join(packages))
        subprocess.run([str(python_exe), "-m", "pip", "install", *packages], check=True)
        pip_version = subprocess.check_output(
            [str(python_exe), "-m", "pip", "--version"], text=True, stderr=subprocess.STDOUT
        ).strip()
        python_version = subprocess.check_output(
            [str(python_exe), "--version"], text=True, stderr=subprocess.STDOUT
        ).strip()
        logger.info("Runtime verification: %s", python_version)
        validate(module_stage, int(compatibility["python_minor"]))
        manifest = write_manifest(module_stage, build_id, release, status, packages, pip_version)
        (staging_root / "BUILD-STATUS.json").write_text(
            json.dumps({"build_id": build_id, "status": "completed", "module": str(module_stage), "manifest": str(manifest)}, indent=2) + "\n",
            encoding="utf-8",
        )
        logger.info("Staged module: %s", module_stage)
        logger.info("Manifest: %s", manifest)
        logger.info("Build completed. Source WinDev-Python was not modified.")
        published = True
        return 0
    except Exception:
        logger.exception("WinDev-Python build failed")
        raise
    finally:
        if not args.keep_work and work.exists():
            shutil.rmtree(work, ignore_errors=True)
        if not published and staging_root.exists():
            shutil.rmtree(staging_root, ignore_errors=True)
