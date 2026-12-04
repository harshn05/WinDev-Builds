from __future__ import annotations

import json
import logging
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from .archive import extract_archive, normalize_winpython
from .build_state import (
    BuildLock, cleanup_build_artifacts, clean_incomplete_builds,
    write_build_status, write_staging_status,
)
from .download import download_verified
from .manifest import write_manifest
from .msys2 import discover_python_package
from .release import discover_latest
from .validator import validate

MODULE = "WinDev-Python"


def _write_third_party_notices(
    *, repo_root: Path, candidate_python: Path, build_id: str,
    manifest_path: Path, logger,
) -> None:
    """Generate third-party notices inside the unpublished Python candidate."""
    notices_source = repo_root / "ThirdPartyNotices"
    if not notices_source.is_dir():
        raise FileNotFoundError(f"ThirdPartyNotices foundation not found: {notices_source}")

    notices_path = str(notices_source.resolve())
    if notices_path not in sys.path:
        sys.path.insert(0, notices_path)

    from adapters.python import discover as discover_python
    from engine.license_discovery import collect_legal_files
    from engine.models import ComponentInventory
    from engine.report import write_inventory_reports

    with manifest_path.open("r", encoding="utf-8") as stream:
        manifest = json.load(stream)
    build_mode = manifest.get("build_mode")
    if build_mode not in ("minimal", "full"):
        raise ValueError(f"Invalid WinDev-Python manifest build_mode: {build_mode!r}")

    components = discover_python(candidate_python, manifest_path)
    output_dir = candidate_python / "ThirdPartyNotices"
    collected = collect_legal_files(candidate_python, output_dir)
    inventory = ComponentInventory(
        module=MODULE,
        build_id=build_id,
        build_mode=build_mode,
        generated_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        components=tuple(components),
        inventory_source="staged-payload",
    )
    json_path, markdown_path = write_inventory_reports(
        inventory, output_dir, collected_legal_files=collected,
        schema_path=notices_source / "schemas" / "component-inventory.schema.json",
    )
    logger.info(
        "Third-party notices generated: %d component(s), %d legal file(s)",
        len(components), len(collected),
    )
    logger.info("Inventory: %s", json_path)
    logger.info("Notices: %s", markdown_path)


def _logger(path: Path) -> logging.Logger:
    path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("windev_python")
    logger.setLevel(logging.INFO)
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler = logging.FileHandler(path, encoding="utf-8")
    stream_handler = logging.StreamHandler()
    file_handler.setFormatter(formatter)
    stream_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


def _close_logger(logger: logging.Logger) -> None:
    for handler in logger.handlers[:]:
        try:
            handler.flush()
            handler.close()
        finally:
            logger.removeHandler(handler)


def _load_config(build_dir: Path):
    import tomllib
    with (build_dir / "config" / "runtime.toml").open("rb") as stream:
        runtime = tomllib.load(stream)
    with (build_dir / "config" / "packages.toml").open("rb") as stream:
        packages = tomllib.load(stream)["packages"]["required"]
    if not packages or len(packages) != len(set(packages)):
        raise ValueError("packages.required must contain unique package names")
    return runtime, packages


def _new_build_id(output_root: Path) -> str:
    # UTC timestamp with microseconds prevents collisions between rapid builds.
    base = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    candidate, suffix = base, 1
    while (
        (output_root / "Staging" / f"{MODULE}-{candidate}").exists()
        or (output_root / "Build-Status" / f"{MODULE}-{candidate}.json").exists()
    ):
        candidate = f"{base}-{suffix:02d}"
        suffix += 1
    return candidate


def _discover(runtime_config, build_mode: str):
    discovery = runtime_config["discovery"]
    msys2_config = runtime_config["msys2"]
    msys2_package = discover_python_package(
        msys2_config["package_name"], msys2_config["package_url"]
    )
    variant = "slim" if build_mode == "full" else "dot"
    release = discover_latest(
        discovery["api_url"],
        msys2_package.python_version,
        variant,
        discovery.get("checksum_inventory_url"),
    )
    return msys2_package, release


def _safe_relative_path(output_root: Path, value: str) -> Path:
    """Resolve a canonical output-root-relative POSIX path without traversal."""
    rel = PurePosixPath(value)
    if rel.is_absolute() or not rel.parts or any(part in ("", ".", "..") for part in rel.parts):
        raise ValueError(f"Unsafe build metadata path: {value!r}")
    candidate = output_root.joinpath(*rel.parts).resolve()
    try:
        candidate.relative_to(output_root.resolve())
    except ValueError as exc:
        raise ValueError(f"Build metadata path escapes output root: {value!r}") from exc
    return candidate


def get_latest_valid_build(output_root: Path) -> tuple[str, Path]:
    """Return newest completed, internally consistent staged Python module."""
    history_root = output_root / "Build-Status"
    if not history_root.is_dir():
        raise RuntimeError(
            f"No completed WinDev-Python build history found under {history_root}. Run Build.cmd build first."
        )

    records = sorted(
        history_root.glob(f"{MODULE}-*.json"),
        key=lambda p: p.name,
        reverse=True,
    )
    rejected: list[str] = []
    for history_file in records:
        try:
            history = json.loads(history_file.read_text(encoding="utf-8"))
            build_id = str(history.get("build_id", ""))
            if history.get("schema_version") != 1 or history.get("module") != MODULE:
                raise ValueError("history schema/module mismatch")
            if history.get("status") != "completed":
                raise ValueError(f"build status is {history.get('status')!r}")
            if (history.get("validation") or {}).get("status") != "passed":
                raise ValueError("history validation is not passed")
            if not build_id or history_file.name != f"{MODULE}-{build_id}.json":
                raise ValueError("history filename/build ID mismatch")

            expected_stage = f"Staging/{MODULE}-{build_id}"
            expected_module = f"{expected_stage}/{MODULE}"
            expected_manifest = f"{expected_module}/Build-Manifest.json"
            if history.get("staging_path") != expected_stage:
                raise ValueError("history staging_path mismatch")
            if history.get("module_path") != expected_module:
                raise ValueError("history module_path mismatch")
            if history.get("manifest_path") != expected_manifest:
                raise ValueError("history manifest_path mismatch")

            stage_root = _safe_relative_path(output_root, expected_stage)
            module_root = _safe_relative_path(output_root, expected_module)
            manifest_path = _safe_relative_path(output_root, expected_manifest)
            marker = json.loads((stage_root / "Build-Status.json").read_text(encoding="utf-8"))
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for item, label in ((marker, "staging marker"), (manifest, "manifest")):
                if item.get("schema_version") != 1 or item.get("module") != MODULE:
                    raise ValueError(f"{label} schema/module mismatch")
                if item.get("build_id") != build_id:
                    raise ValueError(f"{label} build ID mismatch")
            if marker.get("status") != "completed":
                raise ValueError("staging marker is not completed")
            if (marker.get("validation") or {}).get("status") != "passed":
                raise ValueError("staging marker validation is not passed")
            if manifest.get("build_status") != "completed":
                raise ValueError("manifest build_status is not completed")
            if not module_root.is_dir():
                raise ValueError("staged module directory is missing")
            return build_id, module_root
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            rejected.append(f"{history_file.name}: {exc}")

    detail = "\n  ".join(rejected[:8])
    raise RuntimeError(
        "No valid completed WinDev-Python build was found. Run Build.cmd build first."
        + (f"\nRejected candidates:\n  {detail}" if detail else "")
    )


def run(args) -> int:
    build_dir = Path(__file__).resolve().parents[1]
    repo_root = args.repo_root.resolve()
    runtime_config, packages = _load_config(build_dir)
    source = repo_root / runtime_config["build"]["source_directory"]
    output_root = (args.output_root or (repo_root / runtime_config["build"]["output_directory"])).resolve()

    if args.action == "plan":
        build_mode = "full" if getattr(args, "full", False) else "minimal"
        msys2_package, release = _discover(runtime_config, build_mode)
        print("WinDev-Python runtime plan (live MSYS2 + WinPython discovery)")
        print(f"  Build mode        : {build_mode}")
        print(f"  MSYS2 package     : {runtime_config['msys2']['package_name']}")
        print(f"  MSYS2 Python      : {'.'.join(map(str, msys2_package.python_version))} (package {msys2_package.package_version})")
        print(f"  WinPython release : {release.name}")
        print(f"  WinPython build   : {release.version}")
        print(f"  Variant           : {release.variant}")
        print(f"  Archive           : {release.archive_name}")
        print(f"  SHA-256           : {release.sha256}")
        print(f"  Release URL       : {release.release_url}")
        if build_mode == "full":
            print("  Pip packages      : " + ", ".join(packages))
        else:
            print("  Pip packages      : none (pip upgrade only)")
        print("  Python version is resolved from the current MSYS2 UCRT64 repository.")
        return 0

    if args.action == "validate":
        build_id, module_root = get_latest_valid_build(output_root)
        manifest = json.loads((module_root / "Build-Manifest.json").read_text(encoding="utf-8"))
        build_mode = manifest.get("build_mode", "full")
        expected_version = manifest["runtime"]["python_version"]
        result = validate(module_root, expected_version, build_mode)
        result["build_id"] = build_id
        result["module_root"] = str(module_root)
        print(json.dumps(result, indent=2))
        return 0

    if args.action == "clean":
        with BuildLock(output_root):
            print("[WinDev] Cleaning abandoned WinDev-Python build artifacts.")
            removed = clean_incomplete_builds(output_root)
            for path in removed:
                print(f"[WinDev] Removed: {path}")
            if not removed:
                print("[WinDev] No abandoned WinDev-Python build artifacts found.")
            print("[WinDev] Completed staging builds, verified downloads, logs, status history and --keep-work directories were preserved.")
        return 0

    if not source.is_dir():
        raise RuntimeError(f"WinDev-Python source directory not found: {source}")

    with BuildLock(output_root):
        return _run_build(args, repo_root, source, output_root, runtime_config, packages)


def _run_build(args, repo_root: Path, source: Path, output_root: Path,
               runtime_config: dict, packages: list[str]) -> int:
    build_mode = "full" if getattr(args, "full", False) else "minimal"
    selected_packages = packages if build_mode == "full" else []
    build_id = _new_build_id(output_root)
    started_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    downloads = output_root / "Downloads" / "WinPython"
    work_parent = output_root / "Work" / "WinPython" / build_id
    staging_parent = output_root / "Staging"
    final_stage = staging_parent / f"{MODULE}-{build_id}"
    temporary_stage = staging_parent / f".{MODULE}-{build_id}.building"
    module_stage = temporary_stage / MODULE
    log_path = output_root / "Logs" / f"{MODULE}-{build_id}.log"
    logger = _logger(log_path)
    published = False

    try:
        write_build_status(
            output_root, build_id, "building", started_at_utc=started_at,
            staging_path=final_stage, work_path=work_parent,
            log_path=log_path, keep_work=args.keep_work,
        )
        downloads.mkdir(parents=True, exist_ok=True)
        work_parent.mkdir(parents=True, exist_ok=False)
        staging_parent.mkdir(parents=True, exist_ok=True)
        logger.info("Starting %s build %s", MODULE, build_id)
        logger.info("Repository: %s", repo_root)
        logger.info("Temporary staging: %s", temporary_stage)
        logger.info("Final staging: %s", final_stage)

        msys2_package, release = _discover(runtime_config, build_mode)
        logger.info("MSYS2 UCRT64 Python package: %s %s", msys2_package.name, msys2_package.package_version)
        logger.info("Selected WinPython %s release: %s (%s)", release.variant, release.name, release.version)
        archive = downloads / release.archive_name
        download_status, _digest = download_verified(release.archive_url, archive, release.sha256, logger)
        extracted = work_parent / "extracted"
        extract_archive(archive, extracted, repo_root, logger)

        temporary_stage.mkdir(parents=True, exist_ok=False)
        shutil.copytree(source, module_stage)
        python_exe = normalize_winpython(extracted, module_stage, logger)

        logger.info("Upgrading pip in the staged WinPython interpreter")
        subprocess.run([str(python_exe), "-m", "pip", "install", "--upgrade", "pip"], check=True)
        if selected_packages:
            logger.info("Installing required WinDev-Python packages: %s", ", ".join(selected_packages))
            subprocess.run([str(python_exe), "-m", "pip", "install", *selected_packages], check=True)
        else:
            logger.info("Minimal mode: skipping all additional pip package installations")
        pip_version = subprocess.check_output(
            [str(python_exe), "-m", "pip", "--version"], text=True, stderr=subprocess.STDOUT
        ).strip()
        python_version = subprocess.check_output(
            [str(python_exe), "--version"], text=True, stderr=subprocess.STDOUT
        ).strip()
        logger.info("Runtime verification: %s", python_version)
        validate(module_stage, msys2_package.python_version, build_mode)
        manifest = write_manifest(
            module_stage, build_id, msys2_package, release, download_status,
            build_mode, selected_packages, pip_version,
        )
        logger.info("Manifest: %s", manifest)
        logger.info("Generating third-party notices in candidate payload")
        _write_third_party_notices(
            repo_root=repo_root, candidate_python=module_stage,
            build_id=build_id, manifest_path=manifest, logger=logger,
        )

        write_staging_status(temporary_stage, build_id)
        temporary_stage.replace(final_stage)
        published = True
        write_build_status(
            output_root, build_id, "completed", started_at_utc=started_at,
            staging_path=final_stage, work_path=work_parent,
            log_path=log_path, keep_work=args.keep_work,
        )
        logger.info("Staged module: %s", final_stage / MODULE)
        logger.info("Build completed. Source WinDev-Python was not modified.")
        return 0

    except KeyboardInterrupt:
        logger.warning("Build cancelled by user.")
        cleanup_build_artifacts(temporary_stage, final_stage, work_parent,
                                keep_work=args.keep_work, published=published)
        write_build_status(
            output_root, build_id, "cancelled", started_at_utc=started_at,
            staging_path=final_stage, work_path=work_parent,
            log_path=log_path, keep_work=args.keep_work,
            error="Cancelled by user (Ctrl+C).",
        )
        raise
    except Exception as exc:
        logger.exception("Build failed: %s", exc)
        cleanup_build_artifacts(temporary_stage, final_stage, work_parent,
                                keep_work=args.keep_work, published=published)
        write_build_status(
            output_root, build_id, "failed", started_at_utc=started_at,
            staging_path=final_stage, work_path=work_parent,
            log_path=log_path, keep_work=args.keep_work,
            error=f"{type(exc).__name__}: {exc}",
        )
        raise
    finally:
        if not args.keep_work and work_parent.exists():
            shutil.rmtree(work_parent, ignore_errors=True)
        _close_logger(logger)
