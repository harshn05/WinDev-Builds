from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
if str(BUILD) not in sys.path:
    sys.path.insert(0, str(BUILD))

from windev_msys2.build_state import (
    BuildLock, BuildLockError, clean_incomplete_builds, write_build_status,
    write_staging_status,
)
from windev_msys2.manifest import write_manifest


class LifecycleContractTests(unittest.TestCase):
    def test_history_status_matches_phase1_schema(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = write_build_status(
                root, "test-id", "building", started_at_utc="2026-12-02T00:00:00Z",
                staging_path=str(root / "Staging" / "WinDev-MSYS2-test-id"),
            )
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["schema_version"], 1)
            self.assertEqual(payload["module"], "WinDev-MSYS2")
            self.assertEqual(payload["build_id"], "test-id")
            self.assertEqual(payload["status"], "building")
            self.assertEqual(payload["validation"]["status"], "not_run")

    def test_staging_marker_has_full_completed_status_and_matching_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            candidate = root / "Staging" / ".WinDev-MSYS2-test-id.building"
            candidate.mkdir(parents=True)
            write_build_status(
                root, "test-id", "building", started_at_utc="2026-12-02T00:00:00Z",
                staging_path=str(root / "Staging" / "WinDev-MSYS2-test-id"),
                log_path="Logs/test.log",
            )
            marker = write_staging_status(candidate, "test-id")
            payload = json.loads(marker.read_text(encoding="utf-8"))
            self.assertEqual(payload["schema_version"], 1)
            self.assertEqual(payload["module"], "WinDev-MSYS2")
            self.assertEqual(payload["build_id"], "test-id")
            self.assertEqual(payload["status"], "completed")
            self.assertEqual(payload["validation"]["status"], "passed")
            self.assertEqual(payload["staging_path"], "Staging/WinDev-MSYS2-test-id")
            self.assertEqual(payload["module_path"], "Staging/WinDev-MSYS2-test-id/WinDev-MSYS2")
            self.assertEqual(payload["manifest_path"], "Staging/WinDev-MSYS2-test-id/WinDev-MSYS2/Build-Manifest.json")

    def test_manifest_has_shared_identity_and_schema_fields(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = write_manifest(root, "manifest-id", {"version": "1"}, ["axel"], "axel 1\n")
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["schema_version"], 1)
            self.assertEqual(payload["module"], "WinDev-MSYS2")
            self.assertEqual(payload["build_id"], "manifest-id")
            self.assertEqual(payload["build_status"], "completed")

    def test_lock_rejects_second_owner(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = BuildLock(root)
            first.acquire()
            try:
                with self.assertRaises(BuildLockError):
                    BuildLock(root).acquire()
            finally:
                first.release()

    def test_cleanup_rejects_mismatched_payload_build_id_without_path_write(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            status_root = root / "Build-Status"
            status_root.mkdir()
            outside = root / "outside.json"
            malicious = {
                "schema_version": 1, "module": "WinDev-MSYS2",
                "build_id": "..", "status": "building",
                "started_at_utc": "2026-12-02T00:00:00Z",
            }
            (status_root / "WinDev-MSYS2-safe-id.json").write_text(json.dumps(malicious))
            clean_incomplete_builds(root)
            self.assertFalse(outside.exists())
            unchanged = json.loads((status_root / "WinDev-MSYS2-safe-id.json").read_text())
            self.assertEqual(unchanged["build_id"], "..")
            self.assertEqual(unchanged["status"], "building")


if __name__ == "__main__":
    unittest.main()
