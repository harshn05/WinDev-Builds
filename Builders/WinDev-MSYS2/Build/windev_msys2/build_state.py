from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def write_build_status(
    output_root: Path, build_id: str, status: str, *, started_at_utc: str,
    staging_path: str | None = None, work_path: str | None = None,
    log_path: str | None = None, keep_work: bool = False, error: str | None = None,
) -> Path:
    payload = {
        "product": "WinDev-MSYS2", "build_id": build_id, "status": status,
        "started_at_utc": started_at_utc, "updated_at_utc": utc_now(),
        "staging_path": staging_path, "work_path": work_path,
        "log_path": log_path, "keep_work": keep_work, "error": error,
    }
    path = output_root / "Build-Status" / f"WinDev-MSYS2-{build_id}.json"
    _atomic_write_json(path, payload)
    return path


def write_staging_status(stage_root: Path, build_id: str) -> Path:
    path = stage_root / "Build-Status.json"
    _atomic_write_json(path, {
        "product": "WinDev-MSYS2", "build_id": build_id,
        "status": "completed", "completed_at_utc": utc_now(),
    })
    return path


def cleanup_build_artifacts(
    temporary_stage: Path, final_stage: Path, work_parent: Path, *, keep_work: bool,
) -> None:
    for path in (temporary_stage, final_stage):
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
    if not keep_work and work_parent.exists():
        shutil.rmtree(work_parent, ignore_errors=True)


def clean_incomplete_builds(output_root: Path) -> list[Path]:
    """Remove abandoned work and temporary staging; preserve completed builds/history.

    Run only when no MSYS2 build is currently running.
    """
    removed: list[Path] = []
    staging_root = output_root / "Staging"
    if staging_root.is_dir():
        for path in staging_root.glob(".WinDev-MSYS2-*.building"):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
                removed.append(path)

    work_root = output_root / "Work" / "MSYS2"
    if work_root.exists():
        shutil.rmtree(work_root, ignore_errors=True)
        removed.append(work_root)

    status_root = output_root / "Build-Status"
    if status_root.is_dir():
        for path in status_root.glob("WinDev-MSYS2-*.json"):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if payload.get("status") == "building":
                payload["status"] = "abandoned"
                payload["updated_at_utc"] = utc_now()
                payload["error"] = "Temporary build artifacts removed by the clean command."
                _atomic_write_json(path, payload)
    return removed
