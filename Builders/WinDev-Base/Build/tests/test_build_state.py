from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from windev_build.build_state import (
    BuildLock,
    BuildLockError,
    build_status_payload,
    new_build_id,
    publish_staging,
    utc_now,
    write_build_status,
    write_staging_status,
)


class BuildStateTests(unittest.TestCase):
    def test_lock_rejects_second_owner(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = BuildLock(root, "WinDev-Base")
            first.acquire()
            try:
                with self.assertRaises(BuildLockError):
                    BuildLock(root, "WinDev-Base").acquire()
            finally:
                first.release()

    def test_status_writes_history_and_candidate_marker(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            candidate = root / "Staging" / ".building" / "WinDev-Base-test"
            candidate.mkdir(parents=True)
            payload = build_status_payload(
                "WinDev-Base", new_build_id(), "building",
                started_at_utc=utc_now(),
                staging_path="Staging/WinDev-Base-test",
            )
            history = write_build_status(root, payload)
            marker = write_staging_status(candidate, payload)
            self.assertEqual(json.loads(history.read_text(encoding="utf-8"))["status"], "building")
            self.assertEqual(json.loads(marker.read_text(encoding="utf-8"))["build_id"], payload["build_id"])

    def test_publish_renames_candidate(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            candidate = root / "Staging" / ".building" / "candidate"
            destination = root / "Staging" / "published"
            candidate.mkdir(parents=True)
            (candidate / "payload.txt").write_text("ok", encoding="utf-8")
            publish_staging(candidate, destination)
            self.assertFalse(candidate.exists())
            self.assertEqual((destination / "payload.txt").read_text(encoding="utf-8"), "ok")


if __name__ == "__main__":
    unittest.main()
