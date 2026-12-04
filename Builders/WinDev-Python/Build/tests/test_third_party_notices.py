from __future__ import annotations

import hashlib
import json
import logging
import sys
import tempfile
import unittest
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
REPO = BUILD.parents[2]
if str(BUILD) not in sys.path:
    sys.path.insert(0, str(BUILD))

from windev_python.cli import _write_third_party_notices


class ThirdPartyNoticesIntegrationTests(unittest.TestCase):
    def _candidate(self, root: Path, *, mode: str = "minimal"):
        payload = root / "WinDev-Python"
        python = payload / "python"
        python.mkdir(parents=True)
        (python / "python.exe").write_bytes(b"mock interpreter")

        info = python / "Lib" / "site-packages" / "sample_dist-1.2.3.dist-info"
        info.mkdir(parents=True)
        (info / "METADATA").write_text(
            "Metadata-Version: 2.1\nName: sample-dist\nVersion: 1.2.3\n"
            "License: Example free-form text\n",
            encoding="utf-8",
        )
        (info / "WHEEL").write_text("Wheel-Version: 1.0\n", encoding="utf-8")
        legal = info / "LICENSE.txt"
        original = b"Original package legal text\r\n\x00"
        legal.write_bytes(original)

        manifest = payload / "Build-Manifest.json"
        manifest.write_text(json.dumps({
            "schema_version": 1,
            "module": "WinDev-Python",
            "build_id": "test-build",
            "build_status": "completed",
            "build_mode": mode,
            "runtime": {
                "distribution": "WinPython",
                "winpython_version": "3.14.1.0",
                "python_version": "3.14.1",
                "release_url": "https://invalid.example/winpython",
            },
            "installed_packages": [] if mode == "minimal" else ["sample-dist"],
        }), encoding="utf-8")
        return payload, manifest, legal, original

    def _generate(self, payload, manifest):
        _write_third_party_notices(
            repo_root=REPO, candidate_python=payload, build_id="test-build",
            manifest_path=manifest, logger=logging.getLogger("test"),
        )

    def test_minimal_and_full_generate_inventory_and_preserve_legal_bytes(self):
        for mode in ("minimal", "full"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                payload, manifest, legal, original = self._candidate(Path(tmp), mode=mode)
                before_hash = hashlib.sha256(original).hexdigest()
                self._generate(payload, manifest)

                output = payload / "ThirdPartyNotices"
                inventory = json.loads((output / "component-inventory.json").read_text(encoding="utf-8"))
                self.assertEqual(inventory["module"], "WinDev-Python")
                self.assertEqual(inventory["build_mode"], mode)
                self.assertEqual(inventory["build_id"], "test-build")
                names = {item["name"] for item in inventory["components"]}
                self.assertEqual(names, {"WinPython", "sample-dist"})
                distribution = next(item for item in inventory["components"] if item["name"] == "sample-dist")
                self.assertIsNone(distribution["license"]["expression"])
                self.assertEqual(distribution["license"]["status"], "needs-review")

                collected = list((output / "licenses").rglob("LICENSE.txt"))
                self.assertEqual(len(collected), 1)
                self.assertEqual(collected[0].read_bytes(), original)
                self.assertEqual(hashlib.sha256(legal.read_bytes()).hexdigest(), before_hash)
                self.assertTrue((output / "THIRD-PARTY-NOTICES.md").is_file())

    def test_missing_notices_foundation_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload, manifest, _legal, _original = self._candidate(Path(tmp))
            with self.assertRaisesRegex(FileNotFoundError, "ThirdPartyNotices foundation"):
                _write_third_party_notices(
                    repo_root=Path(tmp) / "missing-repo", candidate_python=payload,
                    build_id="test-build", manifest_path=manifest,
                    logger=logging.getLogger("test"),
                )
            self.assertFalse((payload / "ThirdPartyNotices").exists())

    def test_invalid_build_mode_fails_before_output_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload, manifest, _legal, _original = self._candidate(Path(tmp), mode="invalid")
            with self.assertRaisesRegex(ValueError, "build_mode"):
                self._generate(payload, manifest)
            self.assertFalse((payload / "ThirdPartyNotices").exists())


if __name__ == "__main__":
    unittest.main()
