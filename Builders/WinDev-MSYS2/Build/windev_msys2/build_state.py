from __future__ import annotations

import json
import os
import shutil
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path


class BuildLockError(RuntimeError):
    """Raised when another MSYS2 build or cleanup operation owns the lock."""


class BuildLock(AbstractContextManager):
    """Cross-platform, non-blocking process lock shared by build and clean."""

    def __init__(self, output_root: Path):
        self.path = output_root / "Locks" / "WinDev-MSYS2.lock"
        self._handle = None
        self._windows = os.name == "nt"

    def acquire(self) -> "BuildLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("a+b")
        try:
            self._handle.seek(0, os.SEEK_END)
            if self._handle.tell() == 0:
                self._handle.write(b"\0")
                self._handle.flush()
            self._handle.seek(0)
            if self._windows:
                import msvcrt
                try:
                    msvcrt.locking(self._handle.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError as exc:
                    raise BuildLockError(
                        "Another WinDev-MSYS2 build or clean operation is active."
                    ) from exc
            else:
                import fcntl
                try:
                    fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError as exc:
                    raise BuildLockError(
                        "Another WinDev-MSYS2 build or clean operation is active."
                    ) from exc
            return self
        except Exception:
            self._handle.close()
            self._handle = None
            raise

    def release(self) -> None:
        if self._handle is None:
            return
        try:
            self._handle.seek(0)
            if self._windows:
                import msvcrt
                msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
        finally:
            self._handle.close()
            self._handle = None

    def __enter__(self) -> "BuildLock":
        return self.acquire()

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.release()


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
    published: bool = False,
) -> None:
    # Once atomically published, a final staging directory is a valid build.
    if temporary_stage.exists():
        shutil.rmtree(temporary_stage, ignore_errors=True)
    if not published and final_stage.exists():
        shutil.rmtree(final_stage, ignore_errors=True)
    if not keep_work and work_parent.exists():
        shutil.rmtree(work_parent, ignore_errors=True)


def clean_incomplete_builds(output_root: Path) -> list[Path]:
    """Remove abandoned artifacts only. Caller must hold BuildLock."""
    removed: list[Path] = []
    status_root = output_root / "Build-Status"
    statuses: dict[str, dict] = {}

    if status_root.is_dir():
        for path in status_root.glob("WinDev-MSYS2-*.json"):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            statuses[str(payload.get("build_id", path.stem.removeprefix("WinDev-MSYS2-")))] = payload

    staging_root = output_root / "Staging"
    if staging_root.is_dir():
        for path in staging_root.glob(".WinDev-MSYS2-*.building"):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
                removed.append(path)

    work_root = output_root / "Work" / "MSYS2"
    if work_root.is_dir():
        for work_dir in work_root.iterdir():
            if not work_dir.is_dir():
                continue
            build_id = work_dir.name
            status = statuses.get(build_id, {})
            # Keep explicitly retained debugging work. Unknown/orphaned folders
            # are safe to remove because the caller holds the global build lock.
            if status.get("keep_work", False) and status.get("status") in {
                "failed", "cancelled", "completed", "abandoned"
            }:
                continue
            shutil.rmtree(work_dir, ignore_errors=True)
            removed.append(work_dir)
        try:
            work_root.rmdir()
        except OSError:
            pass

    for build_id, payload in statuses.items():
        if payload.get("status") == "building":
            payload["status"] = "abandoned"
            payload["updated_at_utc"] = utc_now()
            payload["error"] = "Temporary build artifacts removed by the clean command."
            _atomic_write_json(status_root / f"WinDev-MSYS2-{build_id}.json", payload)

    return removed
