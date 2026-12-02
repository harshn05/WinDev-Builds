from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MODULE = "WinDev-MSYS2"
VALID_STATUSES = {"building", "completed", "failed", "cancelled", "abandoned"}
_SAFE_BUILD_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class BuildLockError(RuntimeError):
    """Raised when another MSYS2 build or cleanup operation owns the lock."""


class BuildLock(AbstractContextManager):
    """Cross-platform, non-blocking process lock shared by build and clean."""

    def __init__(self, output_root: Path):
        self.path = output_root / "Locks" / f"{MODULE}.lock"
        self._handle = None
        self._windows = os.name == "nt"

    def acquire(self) -> "BuildLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open("a+b")
        try:
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            if self._windows:
                import msvcrt
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError as exc:
                    raise BuildLockError("Another WinDev-MSYS2 build or clean operation is active.") from exc
            else:
                import fcntl
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError as exc:
                    raise BuildLockError("Another WinDev-MSYS2 build or clean operation is active.") from exc
            self._handle = handle
            return self
        except Exception:
            handle.close()
            raise

    def release(self) -> None:
        if self._handle is None:
            return
        handle, self._handle = self._handle, None
        try:
            handle.seek(0)
            if self._windows:
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()

    def __enter__(self) -> "BuildLock":
        return self.acquire()

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.release()


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f"{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _status_payload(
    output_root: Path, build_id: str, status: str, *, started_at_utc: str,
    staging_path: str | None = None, work_path: str | None = None,
    log_path: str | None = None, keep_work: bool = False, error: str | None = None,
) -> dict[str, Any]:
    if status not in VALID_STATUSES:
        raise ValueError(f"Unsupported build status: {status}")
    stage = Path(staging_path) if staging_path else output_root / "Staging" / f"{MODULE}-{build_id}"
    if not stage.is_absolute():
        stage = output_root / stage
    module_path = stage / MODULE
    def relative(value: str | Path | None) -> str | None:
        if value is None:
            return None
        candidate = Path(value)
        if not candidate.is_absolute():
            candidate = output_root / candidate
        try:
            return candidate.resolve().relative_to(output_root.resolve()).as_posix()
        except ValueError:
            return candidate.as_posix()

    terminal = status in {"completed", "failed", "cancelled", "abandoned"}
    now = utc_now()
    return {
        "schema_version": 1,
        "module": MODULE,
        "build_id": build_id,
        "status": status,
        "started_at_utc": started_at_utc,
        "updated_at_utc": now,
        "completed_at_utc": now if terminal else None,
        "staging_path": relative(stage),
        "module_path": relative(module_path),
        "manifest_path": relative(module_path / "Build-Manifest.json"),
        "log_path": relative(log_path),
        "validation": {"status": "passed" if status == "completed" else "not_run"},
        "error": error,
        "keep_work": keep_work,
    }


def write_build_status(
    output_root: Path, build_id: str, status: str, *, started_at_utc: str,
    staging_path: str | None = None, work_path: str | None = None,
    log_path: str | None = None, keep_work: bool = False, error: str | None = None,
) -> Path:
    payload = _status_payload(
        output_root, build_id, status, started_at_utc=started_at_utc,
        staging_path=staging_path, work_path=work_path, log_path=log_path,
        keep_work=keep_work, error=error,
    )
    path = output_root / "Build-Status" / f"{MODULE}-{build_id}.json"
    write_json_atomic(path, payload)
    return path


def write_staging_status(stage_root: Path, build_id: str) -> Path:
    """Write the same canonical status contract into the staged build."""
    output_root = stage_root.parent.parent if stage_root.parent.name == "Staging" else stage_root.parent
    final_stage = output_root / "Staging" / f"{MODULE}-{build_id}"
    history_path = output_root / "Build-Status" / f"{MODULE}-{build_id}.json"
    try:
        history = json.loads(history_path.read_text(encoding="utf-8"))
        started = history.get("started_at_utc") or utc_now()
        log_path = history.get("log_path")
        keep_work = bool(history.get("keep_work", False))
        work_path = history.get("work_path")
    except (OSError, json.JSONDecodeError):
        started, log_path, keep_work, work_path = utc_now(), None, False, None
    payload = _status_payload(
        output_root, build_id, "completed", started_at_utc=started,
        staging_path=str(final_stage), work_path=work_path,
        log_path=log_path, keep_work=keep_work,
    )
    path = stage_root / "Build-Status.json"
    write_json_atomic(path, payload)
    return path


def cleanup_build_artifacts(
    temporary_stage: Path, final_stage: Path, work_parent: Path, *, keep_work: bool,
    published: bool = False,
) -> None:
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
    statuses: dict[str, tuple[Path, dict[str, Any]]] = {}
    invalid_history_ids: set[str] = set()
    if status_root.is_dir():
        for path in status_root.glob(f"{MODULE}-*.json"):
            filename_id = path.stem[len(MODULE) + 1:]
            if not _SAFE_BUILD_ID.fullmatch(filename_id) or ".." in filename_id:
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                invalid_history_ids.add(filename_id)
                continue
            # A malformed or mismatched record cannot authorize deletion of
            # diagnostic work or a published staging directory.
            if (
                not isinstance(payload, dict)
                or payload.get("module") != MODULE
                or payload.get("build_id") != filename_id
            ):
                invalid_history_ids.add(filename_id)
                continue
            statuses[filename_id] = (path, payload)

    staging_root = output_root / "Staging"
    if staging_root.is_dir():
        for path in staging_root.glob(f".{MODULE}-*.building"):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
                removed.append(path)

    work_root = output_root / "Work" / "MSYS2"
    if work_root.is_dir():
        for work_dir in work_root.iterdir():
            if not work_dir.is_dir():
                continue
            if work_dir.name in invalid_history_ids:
                continue
            payload = statuses.get(work_dir.name, (None, {}))[1]
            if payload.get("keep_work", False):
                continue
            shutil.rmtree(work_dir, ignore_errors=True)
            removed.append(work_dir)
        try:
            work_root.rmdir()
        except OSError:
            pass

    for build_id, (history_path, payload) in statuses.items():
        if payload.get("status") == "building":
            expected_stage = f"Staging/{MODULE}-{build_id}"
            if payload.get("staging_path") == expected_stage:
                final_stage = staging_root / f"{MODULE}-{build_id}"
                if final_stage.is_dir() and not final_stage.is_symlink():
                    shutil.rmtree(final_stage, ignore_errors=True)
                    removed.append(final_stage)
            payload["status"] = "abandoned"
            payload["updated_at_utc"] = utc_now()
            payload["completed_at_utc"] = payload["updated_at_utc"]
            payload["validation"] = {"status": "not_run"}
            payload["error"] = "Incomplete build artifacts removed by the clean command."
            write_json_atomic(history_path, payload)
    return removed
