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

from windev_toolchains.cli import _write_third_party_notices


class ThirdPartyNoticesIntegrationTests(unittest.TestCase):
    def _candidate(self, root: Path, *, mode: str = "minimal"):
        payload = root / "WinDev-ToolChains"

        mingw = payload / "mingw64"
        (mingw / "bin").mkdir(parents=True)
        (mingw / "bin" / "gcc.exe").write_bytes(b"mock gcc")
        mingw_legal = mingw / "share" / "licenses" / "mingw" / "COPYING"
        mingw_legal.parent.mkdir(parents=True)
        mingw_bytes = b"MinGW legal text\r\n\x00"
        mingw_legal.write_bytes(mingw_bytes)

        msvc = payload / "msvc"
        (msvc / "VC" / "Tools" / "MSVC" / "14.52").mkdir(parents=True)
        (msvc / "setup_x64.bat").write_text("@echo off\n", encoding="utf-8")
        msvc_legal = msvc / "VC" / "Tools" / "MSVC" / "14.52" / "LICENSE.txt"
        msvc_bytes = b"MSVC legal text\r\n"
        msvc_legal.write_bytes(msvc_bytes)

        llvm_legal = None
        llvm_bytes = None
        if mode == "full":
            clang = payload / "clang"
            (clang / "bin").mkdir(parents=True)
            (clang / "bin" / "clang.exe").write_bytes(b"mock clang")
            llvm_legal = clang / "share" / "licenses" / "llvm" / "LICENSE.txt"
            llvm_legal.parent.mkdir(parents=True)
            llvm_bytes = b"LLVM legal text\r\n"
            llvm_legal.write_bytes(llvm_bytes)

        informational_notice = payload / "accept_license_for_msvc.txt"
        informational_notice.write_text("Informational notice only", encoding="utf-8")

        sources = {
            "mingw": {"version": "test-mingw", "release_url": "https://invalid.example/mingw"},
            "msvc": {"version": "14.52", "script_url": "https://invalid.example/portable-msvc.py"},
        }
        if mode == "full":
            sources["llvm"] = {"version": "test-llvm", "release_url": "https://invalid.example/llvm"}

        manifest = payload / "Build-Manifest.json"
        manifest.write_text(json.dumps({
            "schema_version": 1,
            "module": "WinDev-ToolChains",
            "build_id": "test-build",
            "build_status": "completed",
            "build_mode": mode,
            "sources": sources,
            "validation": {"validated": True, "msvc_toolset_versions": "14.52"},
            "license_notice": {
                "file": "accept_license_for_msvc.txt",
                "interpreted_as_acceptance": False,
                "acceptance_mode": "interactive_upstream_prompt",
            },
        }), encoding="utf-8")
        legal_sources = [(mingw_legal, mingw_bytes), (msvc_legal, msvc_bytes)]
        if llvm_legal is not None:
            legal_sources.append((llvm_legal, llvm_bytes))
        return payload, manifest, legal_sources

    def _generate(self, payload: Path, manifest: Path):
        _write_third_party_notices(
            repo_root=REPO,
            candidate_toolchains=payload,
            build_id="test-build",
            manifest_path=manifest,
            logger=logging.getLogger("test"),
        )

    def test_minimal_and_full_generate_inventory_and_preserve_legal_bytes(self):
        for mode, expected_count in (("minimal", 2), ("full", 3)):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                payload, manifest, legal_sources = self._candidate(Path(tmp), mode=mode)
                original_files = {
                    path.relative_to(payload).as_posix(): path.read_bytes()
                    for path in payload.rglob("*") if path.is_file()
                }
                original_hashes = {path: hashlib.sha256(data).hexdigest() for path, data in original_files.items()}

                self._generate(payload, manifest)

                output = payload / "ThirdPartyNotices"
                inventory = json.loads((output / "component-inventory.json").read_text(encoding="utf-8"))
                self.assertEqual(inventory["module"], "WinDev-ToolChains")
                self.assertEqual(inventory["build_mode"], mode)
                self.assertEqual(inventory["build_id"], "test-build")
                self.assertEqual(len(inventory["components"]), expected_count)

                msvc = next(item for item in inventory["components"] if item["name"] == "Microsoft Visual C++ Build Tools")
                self.assertIn("accept_license_for_msvc.txt", msvc["notices"])
                self.assertNotIn("accept_license_for_msvc.txt", msvc["license"]["files"])
                self.assertTrue(msvc["review_required"])

                collected = list((output / "licenses").rglob("*"))
                collected = [path for path in collected if path.is_file()]
                self.assertEqual(len(collected), expected_count)
                collected_bytes = [path.read_bytes() for path in collected]
                for _source, original in legal_sources:
                    self.assertIn(original, collected_bytes)
                for source, original in legal_sources:
                    self.assertEqual(source.read_bytes(), original)
                    self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), original_hashes[source.relative_to(payload).as_posix()])

                after_files = {
                    path.relative_to(payload).as_posix(): path.read_bytes()
                    for path in payload.rglob("*") if path.is_file()
                    and "ThirdPartyNotices" not in path.relative_to(payload).parts
                }
                self.assertEqual(after_files, original_files)
                self.assertTrue((output / "THIRD-PARTY-NOTICES.md").is_file())

    def test_missing_notices_foundation_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload, manifest, _legal_sources = self._candidate(Path(tmp))
            with self.assertRaisesRegex(FileNotFoundError, "ThirdPartyNotices foundation"):
                _write_third_party_notices(
                    repo_root=Path(tmp) / "missing-repo",
                    candidate_toolchains=payload,
                    build_id="test-build",
                    manifest_path=manifest,
                    logger=logging.getLogger("test"),
                )
            self.assertFalse((payload / "ThirdPartyNotices").exists())

    def test_invalid_build_mode_fails_before_output_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload, manifest, _legal_sources = self._candidate(Path(tmp), mode="minimal")
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["build_mode"] = "invalid"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "build_mode"):
                self._generate(payload, manifest)
            self.assertFalse((payload / "ThirdPartyNotices").exists())


if __name__ == "__main__":
    unittest.main()
