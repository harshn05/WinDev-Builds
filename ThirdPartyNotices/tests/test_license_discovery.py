from pathlib import Path
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.license_discovery import (  # noqa: E402
    classify_legal_filename,
    collect_legal_files,
    discover_legal_files,
)


class LicenseDiscoveryTests(unittest.TestCase):
    def test_recognizes_common_names_case_insensitively(self):
        cases = {
            "LICENSE": "license",
            "license.txt": "license",
            "LICENCE-MIT.md": "license",
            "COPYING.LESSER": "license",
            "Unlicense": "license",
            "NOTICE.thirdparty": "notice",
            "copyright.txt": "copyright",
            "AUTHORS.md": "attribution",
            "PATENTS": "patents",
        }
        for filename, expected in cases.items():
            with self.subTest(filename=filename):
                self.assertEqual(classify_legal_filename(filename), expected)

    def test_ignores_unrelated_names(self):
        for filename in ("README.md", "LICENSES.json", "notices.py", "mylicense.txt"):
            with self.subTest(filename=filename):
                self.assertIsNone(classify_legal_filename(filename))

    def test_discovers_nested_files_in_stable_order(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "payload"
            (root / "z").mkdir(parents=True)
            (root / "a" / "deep").mkdir(parents=True)
            (root / "z" / "NOTICE").write_text("notice", encoding="utf-8")
            (root / "a" / "deep" / "LICENSE.txt").write_text("license", encoding="utf-8")
            (root / "README.md").write_text("not a legal filename", encoding="utf-8")
            found = discover_legal_files(root)
            self.assertEqual(
                [path.relative_to(root).as_posix() for path, _ in found],
                ["a/deep/LICENSE.txt", "z/NOTICE"],
            )

    def test_collection_preserves_bytes_exactly(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "payload"
            source = root / "pkg" / "LICENSE"
            source.parent.mkdir(parents=True)
            original = b"Copyright \xa9 2024 Example\r\nLicense text\r\n\xff"
            source.write_bytes(original)
            output = root / "ThirdPartyNotices"
            records = collect_legal_files(root, output)
            self.assertEqual(len(records), 1)
            copied = output / records[0].collected_path
            self.assertEqual(copied.read_bytes(), original)
            self.assertEqual(records[0].source_path, "pkg/LICENSE")

    def test_identical_content_is_stored_once_but_sources_are_retained(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "payload"
            (root / "one").mkdir(parents=True)
            (root / "two").mkdir()
            content = b"same license bytes\n"
            (root / "one" / "LICENSE").write_bytes(content)
            (root / "two" / "COPYING").write_bytes(content)
            output = root / "ThirdPartyNotices"
            records = collect_legal_files(root, output)
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0].collected_path, records[1].collected_path)
            self.assertEqual(sum(record.duplicate_content for record in records), 1)
            self.assertEqual(len(list(output.rglob("*"))), 3)  # dir, hash dir, one file

    def test_generated_output_is_not_rediscovered(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "payload"
            root.mkdir()
            (root / "LICENSE").write_text("source", encoding="utf-8")
            output = root / "ThirdPartyNotices"
            collect_legal_files(root, output)
            found = discover_legal_files(root)
            self.assertEqual([path.name for path, _ in found], ["LICENSE"])


if __name__ == "__main__":
    unittest.main()
