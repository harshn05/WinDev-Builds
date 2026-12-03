from __future__ import annotations

import json
import os
import tempfile
import time
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class BuildLockError(RuntimeError):
    """Raised when another build or cleanup operation owns the module lock."""


class BuildLock(AbstractContextManager["BuildLock"]):
    """A non-blocking process lock, scoped to one builder module."""

    def __init__(self, output_root: Path, module: str) -> None:
        self.path = output_root / "Locks" / f"{module}.lock"
        self._stream = None
        self._windows_lock = os.name == "nt"

    def acquire(self) -> "BuildLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        stream = self.path.open("a+b")
        try:
            stream.seek(0, os.SEEK_END)
            if stream.tell() == 0:
                stream.write(b"\0")
                stream.flush()
            stream.seek(0)
            if self._windows_lock:
                import msvcrt
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError as exc:
                    raise BuildLockError(
                        f"Another build or cleanup operation is active for {self.path.stem}."
                    ) from exc
            else:
                import fcntl
                try:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError as exc:
                    raise BuildLockError(
                        f"Another build or cleanup operation is active for {self.path.stem}."
                    ) from exc
            self._stream = stream
            return self
        except Exception:
            stream.close()
            raise

    def release(self) -> None:
        if self._stream is None:
            return
        stream, self._stream = self._stream, None
        try:
            stream.seek(0)
            if self._windows_lock:
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        finally:
            stream.close()

    def __enter__(self) -> "BuildLock":
        return self.acquire()

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.release()


def utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def new_build_id() -> str:
    """UTC timestamp with microseconds to avoid same-second collisions."""
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON to a sibling temporary file and atomically replace the target."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=f"{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


_VALID_STATUSES = {"building", "completed", "failed", "cancelled", "abandoned"}


def build_status_payload(
    module: str,
    build_id: str,
    status: str,
    *,
    started_at_utc: str,
    staging_path: str | None = None,
    module_path: str | None = None,
    manifest_path: str | None = None,
    log_path: str | None = None,
    validation: dict[str, Any] | None = None,
    error: str | None = None,
    keep_work: bool = False,
) -> dict[str, Any]:
    if status not in _VALID_STATUSES:
        raise ValueError(f"Unsupported build status: {status}")
    terminal = status in {"completed", "failed", "cancelled", "abandoned"}
    now = utc_now()
    return {
        "schema_version": 1,
        "module": module,
        "build_id": build_id,
        "status": status,
        "started_at_utc": started_at_utc,
        "updated_at_utc": now,
        "completed_at_utc": now if terminal else None,
        "staging_path": staging_path,
        "module_path": module_path,
        "manifest_path": manifest_path,
        "log_path": log_path,
        "validation": validation or {"status": "not_run"},
        "error": error,
        "keep_work": keep_work,
    }


def write_build_status(output_root: Path, payload: dict[str, Any]) -> Path:
    """Persist the per-build history record."""
    path = output_root / "Build-Status" / f"{payload['module']}-{payload['build_id']}.json"
    write_json_atomic(path, payload)
    return path


def write_staging_status(staging_root: Path, payload: dict[str, Any]) -> Path:
    """Persist the status marker consumed by deployment discovery."""
    path = staging_root / "Build-Status.json"
    write_json_atomic(path, payload)
    return path


_PUBLISH_RETRY_DELAYS = (0.1, 0.25, 0.5, 1.0, 2.0)


def publish_staging(candidate: Path, destination: Path) -> Path:
    """Atomically publish a validated candidate directory.

    Windows may briefly deny a directory rename while another process scans or
    opens an item in the candidate. Retry only PermissionError, with a bounded
    backoff. All other errors are surfaced immediately.
    """
    if not candidate.is_dir():
        raise FileNotFoundError(f"Staging candidate does not exist: {candidate}")
    if destination.exists():
        raise FileExistsError(f"Staging destination already exists: {destination}")
    if candidate.stat().st_dev != destination.parent.stat().st_dev:
        raise ValueError("Candidate and destination must be on the same filesystem.")

    for attempt in range(len(_PUBLISH_RETRY_DELAYS) + 1):
        try:
            os.replace(candidate, destination)
            return destination
        except PermissionError:
            if attempt >= len(_PUBLISH_RETRY_DELAYS):
                raise
            time.sleep(_PUBLISH_RETRY_DELAYS[attempt])

    raise RuntimeError("Staging publication retry loop exited unexpectedly.")
