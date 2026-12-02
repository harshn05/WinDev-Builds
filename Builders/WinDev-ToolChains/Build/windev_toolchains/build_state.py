from __future__ import annotations

import json
import os
import shutil
import tempfile
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MODULE = "WinDev-ToolChains"
VALID_STATUSES = {"building", "completed", "failed", "cancelled", "abandoned"}


class BuildLockError(RuntimeError):
    """Raised when another ToolChains build or cleanup operation owns the lock."""


class BuildLock(AbstractContextManager["BuildLock"]):
    """Non-blocking process lock shared by build and clean for this module."""

    def __init__(self, output_root: Path) -> None:
        self.path = output_root / "Locks" / f"{MODULE}.lock"
        self._stream = None
        self._windows = os.name == "nt"

    def acquire(self) -> "BuildLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        stream = self.path.open("a+b")
        try:
            stream.seek(0, os.SEEK_END)
            if stream.tell() == 0:
                stream.write(b"\0")
                stream.flush()
            stream.seek(0)
            if self._windows:
                import msvcrt
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError as exc:
                    raise BuildLockError("Another WinDev-ToolChains build or clean operation is active.") from exc
            else:
                import fcntl
                try:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError as exc:
                    raise BuildLockError("Another WinDev-ToolChains build or clean operation is active.") from exc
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
            if self._windows:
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
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def new_build_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")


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


def _relative(output_root: Path, value: str | Path | None) -> str | None:
    if value is None:
        return None
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = output_root / candidate
    try:
        return candidate.resolve().relative_to(output_root.resolve()).as_posix()
    except ValueError:
        return candidate.as_posix()


def _status_payload(
    output_root: Path, build_id: str, status: str, *, started_at_utc: str,
    staging_path: str | Path | None = None, log_path: str | Path | None = None,
    keep_work: bool = False, error: str | None = None,
) -> dict[str, Any]:
    if status not in VALID_STATUSES:
        raise ValueError(f"Unsupported build status: {status}")
    stage = Path(staging_path) if staging_path else output_root / "Staging" / f"{MODULE}-{build_id}"
    if not stage.is_absolute():
        stage = output_root / stage
    now = utc_now()
    terminal = status in {"completed", "failed", "cancelled", "abandoned"}
    return {
        "schema_version": 1,
        "module": MODULE,
        "build_id": build_id,
        "status": status,
        "started_at_utc": started_at_utc,
        "updated_at_utc": now,
        "completed_at_utc": now if terminal else None,
        "staging_path": _relative(output_root, stage),
        "module_path": _relative(output_root, stage / MODULE),
        "manifest_path": _relative(output_root, stage / MODULE / "Build-Manifest.json"),
        "log_path": _relative(output_root, log_path),
        "validation": {"status": "passed" if status == "completed" else "not_run"},
        "error": error,
        "keep_work": keep_work,
    }


def write_build_status(
    output_root: Path, build_id: str, status: str, *, started_at_utc: str,
    staging_path: str | Path | None = None, log_path: str | Path | None = None,
    keep_work: bool = False, error: str | None = None,
) -> Path:
    payload = _status_payload(
        output_root, build_id, status, started_at_utc=started_at_utc,
        staging_path=staging_path, log_path=log_path, keep_work=keep_work, error=error,
    )
    path = output_root / "Build-Status" / f"{MODULE}-{build_id}.json"
    write_json_atomic(path, payload)
    return path


def write_staging_status(candidate_root: Path, build_id: str) -> Path:
    output_root = candidate_root.parent.parent
    final_stage = output_root / "Staging" / f"{MODULE}-{build_id}"
    history_path = output_root / "Build-Status" / f"{MODULE}-{build_id}.json"
    try:
        history = json.loads(history_path.read_text(encoding="utf-8"))
        started = history.get("started_at_utc") or utc_now()
        log_path = history.get("log_path")
        keep_work = bool(history.get("keep_work", False))
    except (OSError, json.JSONDecodeError):
        started, log_path, keep_work = utc_now(), None, False
    payload = _status_payload(
        output_root, build_id, "completed", started_at_utc=started,
        staging_path=final_stage, log_path=log_path, keep_work=keep_work,
    )
    path = candidate_root / "Build-Status.json"
    write_json_atomic(path, payload)
    return path


def cleanup_build_artifacts(
    temporary_stage: Path, final_stage: Path, work_root: Path, *, keep_work: bool,
    published: bool = False,
) -> None:
    if temporary_stage.exists():
        shutil.rmtree(temporary_stage, ignore_errors=True)
    if not published and final_stage.exists():
        shutil.rmtree(final_stage, ignore_errors=True)
    if not keep_work and work_root.exists():
        shutil.rmtree(work_root, ignore_errors=True)


def clean_incomplete_builds(output_root: Path) -> list[Path]:
    """Remove abandoned candidate/work artifacts; caller must hold BuildLock."""
    removed: list[Path] = []
    status_root = output_root / "Build-Status"
    statuses: dict[str, tuple[dict[str, Any], Path]] = {}
    invalid_history_ids: set[str] = set()
    if status_root.is_dir():
        for path in status_root.glob(f"{MODULE}-*.json"):
            # Derive identity from the enumerated filename; never trust a JSON
            # build_id as a path component during cleanup.
            build_id = path.stem[len(MODULE) + 1:]
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                invalid_history_ids.add(build_id)
                continue
            if not isinstance(payload, dict):
                # A malformed record cannot prove that diagnostic work may be
                # discarded, nor authorize removal of a published stage.
                invalid_history_ids.add(build_id)
                continue
            if payload.get("module") == MODULE and payload.get("build_id") == build_id:
                statuses[build_id] = (payload, path)
            else:
                invalid_history_ids.add(build_id)

    staging_root = output_root / "Staging"
    if staging_root.is_dir():
        for path in staging_root.glob(f".{MODULE}-*.building"):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
                removed.append(path)

    work_root = output_root / "Work"
    if work_root.is_dir():
        for work_dir in work_root.glob(f"{MODULE}-*"):
            if not work_dir.is_dir():
                continue
            build_id = work_dir.name[len(MODULE) + 1:]
            payload_record = statuses.get(build_id)
            if build_id in invalid_history_ids:
                continue
            payload = payload_record[0] if payload_record is not None else {}
            if payload.get("keep_work"):
                continue
            shutil.rmtree(work_dir, ignore_errors=True)
            removed.append(work_dir)

    for build_id, (payload, status_path) in statuses.items():
        if payload.get("status") == "building":
            # Only remove the exact canonical stage for this module/build ID.
            expected_stage = f"Staging/{MODULE}-{build_id}"
            if payload.get("staging_path") == expected_stage:
                final_stage = output_root / "Staging" / f"{MODULE}-{build_id}"
                if final_stage.is_dir() and not final_stage.is_symlink():
                    shutil.rmtree(final_stage, ignore_errors=True)
                    removed.append(final_stage)
            payload["status"] = "abandoned"
            payload["updated_at_utc"] = utc_now()
            payload["completed_at_utc"] = payload["updated_at_utc"]
            payload["validation"] = {"status": "not_run"}
            payload["error"] = "Temporary build artifacts removed by the clean command."
            if status_path is not None:
                write_json_atomic(status_path, payload)
    return removed
