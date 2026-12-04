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

from windev_msys2.cli import _write_third_party_notices


class ThirdPartyNoticesIntegrationTests(unittest.TestCase):
    def _candidate(self, root: Path, *, mode: str = "minimal", manifest_names=None):
        payload = root / "WinDev-MSYS2"
        db = payload / "var" / "lib" / "pacman" / "local" / "bash-5.2.026-1"
        db.mkdir(parents=True)
        (db / "desc").write_text(
            "%NAME%\nbash\n\n%VERSION%\n5.2.026-1\n\n%URL%\nhttps://www.gnu.org/software/bash/\n\n%LICENSE%\nGPL3\n",
            encoding="utf-8",
        )
        (db / "files").write_text(
            "%FILES%\nusr/\nusr/share/\nusr/share/licenses/\nusr/share/licenses/bash/\nusr/share/licenses/bash/COPYING\n",
            encoding="utf-8",
        )
        legal = payload / "usr" / "share" / "licenses" / "bash" / "COPYING"
        legal.parent.mkdir(parents=True)
        legal_bytes = b"Original upstream legal text\r\n\x00"
        legal.write_bytes(legal_bytes)
        names = manifest_names if manifest_names is not None else ["bash 5.2.026-1"]
        manifest = payload / "Build-Manifest.json"
        manifest.write_text(json.dumps({
            "module": "WinDev-MSYS2",
            "build_id": "test-build",
            "build_mode": mode,
            "installed_packages": names,
        }), encoding="utf-8")
        return payload, manifest, legal, legal_bytes

    def test_minimal_and_full_modes_generate_reports_and_preserve_legal_bytes(self):
        for mode in ("minimal", "full"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                payload, manifest, legal, original = self._candidate(root, mode=mode)
                source_hash = hashlib.sha256(original).hexdigest()
                _write_third_party_notices(
                    repo_root=REPO, candidate_msys=payload, build_id="test-build",
                    manifest_path=manifest, logger=logging.getLogger("test"),
                )
                out = payload / "ThirdPartyNotices"
                inventory = json.loads((out / "component-inventory.json").read_text(encoding="utf-8"))
                self.assertEqual(inventory["build_mode"], mode)
                self.assertEqual(inventory["build_id"], "test-build")
                self.assertEqual(len(inventory["components"]), 1)
                collected = list((out / "licenses").rglob("COPYING"))
                self.assertEqual(len(collected), 1)
                self.assertEqual(collected[0].read_bytes(), original)
                self.assertEqual(hashlib.sha256(legal.read_bytes()).hexdigest(), source_hash)
                self.assertTrue((out / "THIRD-PARTY-NOTICES.md").is_file())

    def test_manifest_pacman_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload, manifest, _legal, _original = self._candidate(
                Path(tmp), manifest_names=["bash 5.2.026-1", "coreutils 9.5-1"],
            )
            with self.assertRaisesRegex(ValueError, "does not match Build-Manifest"):
                _write_third_party_notices(
                    repo_root=REPO, candidate_msys=payload, build_id="test-build",
                    manifest_path=manifest, logger=logging.getLogger("test"),
                )
            self.assertFalse((payload / "ThirdPartyNotices").exists())

    def test_invalid_build_mode_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload, manifest, _legal, _original = self._candidate(Path(tmp), mode="unknown")
            with self.assertRaisesRegex(ValueError, "build_mode"):
                _write_third_party_notices(
                    repo_root=REPO, candidate_msys=payload, build_id="test-build",
                    manifest_path=manifest, logger=logging.getLogger("test"),
                )

    def test_source_payload_is_not_modified(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload, manifest, legal, original = self._candidate(Path(tmp))
            before = {p.relative_to(payload).as_posix(): p.read_bytes()
                      for p in payload.rglob("*") if p.is_file()}
            _write_third_party_notices(
                repo_root=REPO, candidate_msys=payload, build_id="test-build",
                manifest_path=manifest, logger=logging.getLogger("test"),
            )
            after = {p.relative_to(payload).as_posix(): p.read_bytes()
                     for p in payload.rglob("*") if p.is_file()
                     and "ThirdPartyNotices" not in p.parts}
            self.assertEqual(before, after)
            self.assertEqual(legal.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
