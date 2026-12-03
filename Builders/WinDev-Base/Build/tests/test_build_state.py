from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
    def test_build_id_uses_sortable_microsecond_format(self):
        self.assertIsNotNone(re.fullmatch(r"\d{8}-\d{6}-\d{6}", new_build_id()))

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
            candidate = root / "Staging" / ".WinDev-Base-test.building"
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

    def test_terminal_statuses_receive_completed_timestamp(self):
        terminal_statuses = {"completed", "failed", "cancelled", "abandoned"}
        with patch("windev_build.build_state.utc_now", return_value="2026-12-02T00:00:00Z"):
            for status in terminal_statuses:
                with self.subTest(status=status):
                    payload = build_status_payload(
                        "WinDev-Base",
                        "test-build",
                        status,
                        started_at_utc="2026-12-01T00:00:00Z",
                    )
                    self.assertEqual(payload["completed_at_utc"], "2026-12-02T00:00:00Z")

    def test_building_status_has_no_completed_timestamp(self):
        with patch("windev_build.build_state.utc_now", return_value="2026-12-02T00:00:00Z"):
            payload = build_status_payload(
                "WinDev-Base",
                "test-build",
                "building",
                started_at_utc="2026-12-01T00:00:00Z",
            )
        self.assertIsNone(payload["completed_at_utc"])

    def test_publish_renames_candidate(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            candidate = root / "Staging" / ".WinDev-Base-candidate.building"
            destination = root / "Staging" / "published"
            candidate.mkdir(parents=True)
            (candidate / "payload.txt").write_text("ok", encoding="utf-8")
            publish_staging(candidate, destination)
            self.assertFalse(candidate.exists())
            self.assertEqual((destination / "payload.txt").read_text(encoding="utf-8"), "ok")


if __name__ == "__main__":
    unittest.main()
