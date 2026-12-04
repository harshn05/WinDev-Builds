from pathlib import Path
import json
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.msys2 import discover  # noqa: E402


class Msys2AdapterTests(unittest.TestCase):
    def _fixture(self, root: Path):
        payload = root / "WinDev-MSYS2"
        db = payload / "var" / "lib" / "pacman" / "local"
        package_a = db / "libfoo-1.2.3-1"
        package_b = db / "libbar-2.0-4"
        (package_a).mkdir(parents=True)
        (package_b).mkdir(parents=True)
        (payload / "usr" / "share" / "licenses" / "libfoo").mkdir(parents=True)
        (payload / "usr" / "share" / "licenses" / "libbar").mkdir(parents=True)
        (payload / "usr" / "share" / "licenses" / "libfoo" / "LICENSE").write_bytes(b"foo license\r\n")
        (payload / "usr" / "share" / "licenses" / "libbar" / "COPYING").write_bytes(b"bar copying\n")
        (package_a / "desc").write_text(
            "%NAME%\nlibfoo\n\n%VERSION%\n1.2.3-1\n\n%URL%\nhttps://example.test/libfoo\n\n%LICENSE%\nMIT\nApache-2.0\n\n",
            encoding="utf-8",
        )
        (package_a / "files").write_text(
            "%FILES%\nusr/\nusr/share/\nusr/share/licenses/\nusr/share/licenses/libfoo/\nusr/share/licenses/libfoo/LICENSE\n\n",
            encoding="utf-8",
        )
        (package_b / "desc").write_text(
            "%NAME%\nlibbar\n\n%VERSION%\n2.0-4\n\n%LICENSE%\nGPL-3.0-or-later\n\n",
            encoding="utf-8",
        )
        (package_b / "files").write_text(
            "%FILES%\nusr/share/licenses/libbar/COPYING\n\n",
            encoding="utf-8",
        )
        manifest = payload / "Build-Manifest.json"
        manifest.write_text(json.dumps({
            "module": "WinDev-MSYS2",
            "installed_packages": ["libfoo 1.2.3-1", "libbar 2.0-4"],
        }), encoding="utf-8")
        return payload, manifest

    def test_discovers_all_packages_from_staged_pacman_database(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            records = discover(payload, manifest)
            self.assertEqual([r.name for r in records], ["libbar", "libfoo"])
            self.assertEqual({r.version for r in records}, {"1.2.3-1", "2.0-4"})
            self.assertTrue(all(r.discovery.confidence == "verified" for r in records))

    def test_uses_upstream_url_and_pacman_metadata_as_review_signal_only(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            records = discover(payload, manifest)
            foo = next(r for r in records if r.name == "libfoo")
            self.assertEqual(foo.source.url, "https://example.test/libfoo")
            self.assertIsNone(foo.license.expression)
            self.assertEqual(foo.license.status, "needs-review")

    def test_attributes_legal_files_only_by_exact_pacman_file_ownership(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            records = discover(payload, manifest)
            foo = next(r for r in records if r.name == "libfoo")
            bar = next(r for r in records if r.name == "libbar")
            self.assertEqual(foo.license.files, ("usr/share/licenses/libfoo/LICENSE",))
            self.assertEqual(bar.license.files, ("usr/share/licenses/libbar/COPYING",))

    def test_unowned_legal_file_is_not_attributed_by_directory_name(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            unowned = payload / "usr" / "share" / "licenses" / "libfoo" / "NOTICE"
            unowned.write_bytes(b"not listed in pacman files\n")
            records = discover(payload, manifest)
            foo = next(r for r in records if r.name == "libfoo")
            self.assertNotIn("usr/share/licenses/libfoo/NOTICE", foo.license.files)

    def test_manifest_and_staged_database_must_match_exactly(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["installed_packages"].append("not-installed 1.0-1")
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "does not match Build-Manifest"):
                discover(payload, manifest)

    def test_rejects_manifest_for_another_module(self):
        with tempfile.TemporaryDirectory() as temp:
            payload, manifest = self._fixture(Path(temp))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["module"] = "WinDev-Base"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "expected WinDev-MSYS2"):
                discover(payload, manifest)

    def test_rejects_missing_pacman_local_database(self):
        with tempfile.TemporaryDirectory() as temp:
            payload = Path(temp) / "WinDev-MSYS2"
            payload.mkdir()
            manifest = payload / "Build-Manifest.json"
            manifest.write_text(json.dumps({"module": "WinDev-MSYS2", "installed_packages": []}), encoding="utf-8")
            with self.assertRaisesRegex(FileNotFoundError, "pacman local package database"):
                discover(payload, manifest)


if __name__ == "__main__":
    unittest.main()
