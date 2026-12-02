from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import cli
from .manifest import utc_now, write_json_atomic
from .validator import validate_module

MODULE = "WinDev-DotNet"
VALID_STATUSES = {"building", "completed", "failed", "cancelled", "abandoned"}


def _relative(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _history_files(output_root: Path) -> list[Path]:
    folder = output_root / "Build-Status"
    if not folder.is_dir():
        return []
    return sorted(folder.glob(f"{MODULE}-*.json"), key=lambda p: p.name, reverse=True)


def _read_history(path: Path) -> dict[str, Any] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    build_id = path.stem[len(MODULE) + 1:]
    if payload.get("module") != MODULE or payload.get("build_id") != build_id:
        return None
    return payload


def _canonical_status(
    output_root: Path,
    build_id: str,
    status: str,
    started_at: str,
    *,
    staging_dir: Path | None = None,
    log_path: Path | None = None,
    error: str | None = None,
    keep_work: bool = False,
) -> dict[str, Any]:
    stage = staging_dir or (output_root / "Staging" / f"{MODULE}-{build_id}")
    module = stage / MODULE
    manifest = module / "Build-Manifest.json"
    now = utc_now()
    return {
        "schema_version": 1,
        "module": MODULE,
        "build_id": build_id,
        "status": status,
        "started_at_utc": started_at,
        "updated_at_utc": now,
        "completed_at_utc": now if status in {"completed", "failed", "cancelled", "abandoned"} else None,
        "staging_path": _relative(output_root, stage),
        "module_path": _relative(output_root, module),
        "manifest_path": _relative(output_root, manifest),
        "log_path": _relative(output_root, log_path) if log_path and log_path.exists() else None,
        "validation": {"status": "passed" if status == "completed" else "not_run"},
        "error": error,
        "keep_work": keep_work,
    }


def _normalize_latest_build(
    output_root: Path,
    requested_status: str | None = None,
    error: str | None = None,
    *,
    previous_history_names: set[str] | None = None,
) -> None:
    histories = _history_files(output_root)
    if previous_history_names is not None:
        histories = [path for path in histories if path.name not in previous_history_names]
    if not histories:
        return
    history_path = histories[0]
    old = _read_history(history_path)
    if old is None:
        return
    build_id = old["build_id"]
    old_status = old.get("status")
    status = requested_status or old_status
    if status not in VALID_STATUSES:
        status = "failed"
    stage = output_root / "Staging" / f"{MODULE}-{build_id}"
    module = stage / MODULE
    log_path = output_root / "Logs" / f"{MODULE}-{build_id}.log"
    if status == "completed":
        manifest_path = module / "Build-Manifest.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest.get("build_id") != build_id or manifest.get("module") != MODULE:
                raise ValueError("Build manifest identity does not match build history.")
            manifest["schema_version"] = 1
            manifest["product"] = MODULE
            manifest["build_status"] = "completed"
            manifest.setdefault("validation", {})["status"] = "passed"
            write_json_atomic(manifest_path, manifest)
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            status = "failed"
            error = f"Post-build lifecycle validation failed: {exc}"
    payload = _canonical_status(
        output_root, build_id, status, old.get("started_at") or old.get("started_at_utc") or utc_now(),
        staging_dir=stage, log_path=log_path, error=error or old.get("error"),
        keep_work=bool(old.get("keep_work", False)),
    )
    history_path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(history_path, payload)
    marker = stage / "Build-Status.json"
    if status == "completed" and stage.is_dir():
        write_json_atomic(marker, payload)
    elif marker.exists():
        marker.unlink()


def _validate_history_candidate(output_root: Path, history_path: Path) -> tuple[str, Path]:
    payload = _read_history(history_path)
    if payload is None:
        raise ValueError("Invalid or mismatched build history record.")
    if payload.get("status") != "completed":
        raise ValueError(f"Build status is {payload.get('status')!r}, not completed.")
    if payload.get("validation") != {"status": "passed"}:
        raise ValueError("Build history does not record successful validation.")
    build_id = payload["build_id"]
    expected_stage = output_root / "Staging" / f"{MODULE}-{build_id}"
    expected_module = expected_stage / MODULE
    expected_manifest = expected_module / "Build-Manifest.json"
    if payload.get("staging_path") != _relative(output_root, expected_stage):
        raise ValueError("Staging path does not match the canonical build location.")
    if payload.get("module_path") != _relative(output_root, expected_module):
        raise ValueError("Module path does not match the canonical build location.")
    if payload.get("manifest_path") != _relative(output_root, expected_manifest):
        raise ValueError("Manifest path does not match the canonical build location.")
    marker = json.loads((expected_stage / "Build-Status.json").read_text(encoding="utf-8"))
    if marker != payload:
        raise ValueError("Staging status marker does not match build history.")
    manifest = json.loads(expected_manifest.read_text(encoding="utf-8"))
    if manifest.get("module") != MODULE or manifest.get("product") != MODULE:
        raise ValueError("Build manifest module identity is invalid.")
    if manifest.get("build_id") != build_id or manifest.get("build_status") != "completed":
        raise ValueError("Build manifest identity or status does not match history.")
    if manifest.get("validation", {}).get("status") != "passed":
        raise ValueError("Build manifest does not record successful validation.")
    validate_module(expected_module, run_dotnet=True)
    return build_id, expected_module


def validate_latest(output_root: Path, module_dir: Path | None = None) -> dict[str, Any]:
    if module_dir is not None:
        result = validate_module(module_dir, run_dotnet=True)
        result["module_root"] = str(module_dir.resolve())
        return result
    rejected: list[str] = []
    for history_path in _history_files(output_root):
        try:
            build_id, module = _validate_history_candidate(output_root, history_path)
            result = validate_module(module, run_dotnet=True)
            result.update({"build_id": build_id, "module_root": str(module)})
            return result
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, RuntimeError) as exc:
            rejected.append(f"{history_path.name}: {exc}")
    detail = "\\n  ".join(rejected[:8])
    raise RuntimeError(
        "No valid completed WinDev-DotNet build was found. Run Build.cmd build first."
        + (f"\\nRejected candidates:\\n  {detail}" if detail else "")
    )


def _mark_orphaned_builds_abandoned(output_root: Path) -> None:
    for history_path in _history_files(output_root):
        payload = _read_history(history_path)
        if payload is None or payload.get("status") != "building":
            continue
        build_id = payload["build_id"]
        stage = output_root / "Staging" / f"{MODULE}-{build_id}"
        log_path = output_root / "Logs" / f"{MODULE}-{build_id}.log"
        canonical = _canonical_status(
            output_root, build_id, "abandoned",
            payload.get("started_at") or payload.get("started_at_utc") or utc_now(),
            staging_dir=stage, log_path=log_path,
            error="Incomplete build artifacts removed by the clean command.",
            keep_work=bool(payload.get("keep_work", False)),
        )
        write_json_atomic(history_path, canonical)
        marker = stage / "Build-Status.json"
        if marker.exists():
            marker.unlink()


def run(args: Any) -> int:
    repo_root, output_root, config_path = cli._resolve_roots(args)
    config = cli.load_config(config_path)
    if args.action == "plan":
        return cli.plan(args, config, output_root)
    if args.action == "build":
        previous = {path.name for path in _history_files(output_root)}
        try:
            result = cli.build(args, repo_root, output_root, config)
        except KeyboardInterrupt:
            _normalize_latest_build(
                output_root, "cancelled", "Cancelled by user (Ctrl+C).",
                previous_history_names=previous,
            )
            raise
        except Exception as exc:
            _normalize_latest_build(
                output_root, "failed", f"{type(exc).__name__}: {exc}",
                previous_history_names=previous,
            )
            raise
        _normalize_latest_build(output_root, "completed", previous_history_names=previous)
        return result
    if args.action == "validate":
        result = validate_latest(output_root, args.module_dir.expanduser().resolve() if args.module_dir else None)
        cli.say(f"Validation passed: {result.get('module_root', result['module_dir'])}")
        cli.say(f"SDK version: {result['sdk_version']}")
        cli.say(f"NuGet packages: {result['package_count']}")
        return 0
    if args.action == "clean":
        result = cli.clean(output_root)
        _mark_orphaned_builds_abandoned(output_root)
        return result
    raise ValueError(f"Unsupported action: {args.action}")
