from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
if str(BUILD) not in sys.path:
    sys.path.insert(0, str(BUILD))

from windev_msys2.cli import _new_build_id
from windev_msys2.build_state import (
    BuildLock, BuildLockError, clean_incomplete_builds, write_build_status,
    write_staging_status,
)
from windev_msys2.manifest import write_manifest


class LifecycleContractTests(unittest.TestCase):
    def test_build_id_uses_sortable_microsecond_format(self):
        with tempfile.TemporaryDirectory() as temporary:
            self.assertIsNotNone(re.fullmatch(r"\d{8}-\d{6}-\d{6}", _new_build_id(Path(temporary))))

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
            self.assertEqual(payload["build_mode"], "full")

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

    def test_clean_removes_only_orphaned_published_stage_and_preserves_completed_and_kept_work(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staging = root / "Staging"
            orphan_id = "20261202-120000-000001"
            orphan_stage = staging / f"WinDev-MSYS2-{orphan_id}"
            orphan_stage.mkdir(parents=True)
            (orphan_stage / "Build-Status.json").write_text("{}", encoding="utf-8")
            write_build_status(
                root, orphan_id, "building", started_at_utc="2026-12-02T00:00:00Z",
                staging_path=f"Staging/WinDev-MSYS2-{orphan_id}", keep_work=True,
            )
            work = root / "Work" / "MSYS2" / orphan_id
            work.mkdir(parents=True)

            completed_id = "20261202-120001-000001"
            completed_stage = staging / f"WinDev-MSYS2-{completed_id}"
            completed_stage.mkdir(parents=True)
            write_build_status(
                root, completed_id, "completed", started_at_utc="2026-12-02T00:00:01Z",
                staging_path=f"Staging/WinDev-MSYS2-{completed_id}",
            )

            removed = clean_incomplete_builds(root)
            status = json.loads((root / "Build-Status" / f"WinDev-MSYS2-{orphan_id}.json").read_text(encoding="utf-8"))
            self.assertEqual(status["status"], "abandoned")
            self.assertEqual(status["validation"], {"status": "not_run"})
            self.assertFalse(orphan_stage.exists())
            self.assertTrue(completed_stage.is_dir())
            self.assertTrue(work.is_dir(), "--keep-work artifacts must survive cleanup of an interrupted build")
            self.assertIn(orphan_stage, removed)


    def test_cleanup_preserves_work_for_non_object_and_mismatched_history(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            status_root = root / "Build-Status"
            status_root.mkdir()
            work_root = root / "Work" / "MSYS2"
            cases = {
                "20261202-120010-000001": "[]",
                "20261202-120011-000001": json.dumps({"module": "WinDev-MSYS2", "build_id": "other"}),
            }
            work_dirs = []
            for build_id, raw in cases.items():
                (status_root / f"WinDev-MSYS2-{build_id}.json").write_text(raw, encoding="utf-8")
                work = work_root / build_id
                work.mkdir(parents=True)
                work_dirs.append(work)

            removed = clean_incomplete_builds(root)

            self.assertEqual(removed, [])
            for work in work_dirs:
                self.assertTrue(work.is_dir(), "ambiguous history must preserve diagnostic work")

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
