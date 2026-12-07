from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "docs" / "build_docs.py"
SPEC = importlib.util.spec_from_file_location("build_docs_navigation", SCRIPT)
build_docs = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(build_docs)


class NavigationManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "tools" / "docs").mkdir(parents=True)
        (self.root / "docs").mkdir()
        (self.root / "mkdocs.yml").write_text(
            "site_name: Example\nsite_dir: site\ntheme:\n  name: material\n", encoding="utf-8"
        )
        (self.root / "README.md").write_text("# Home\n", encoding="utf-8")
        (self.root / "A" ).mkdir()
        (self.root / "A" / "README.md").write_text("# A\n", encoding="utf-8")
        (self.root / "A" / "z.md").write_text("# Z\n", encoding="utf-8")
        (self.root / "B").mkdir()
        (self.root / "B" / "README.md").write_text("# B\n", encoding="utf-8")
        self.manifest = self.root / "tools" / "docs" / "docs-order.yml"

    def tearDown(self):
        self.temp.cleanup()

    def write_manifest(self, content):
        self.manifest.write_text(content, encoding="utf-8")

    def test_absent_manifest_keeps_native_automatic_navigation(self):
        self.assertIsNone(build_docs.prepare_navigation(self.root, self.manifest))
        self.assertFalse((self.root / "mkdocs.generated.yml").exists())

    def test_auto_manifest_keeps_native_automatic_navigation(self):
        self.write_manifest("version: 1\ndefaults:\n  ordering: auto\nsections: []\n")
        self.assertIsNone(build_docs.prepare_navigation(self.root, self.manifest))
        self.assertFalse((self.root / "mkdocs.generated.yml").exists())

    def test_mixed_mode_places_explicit_entries_first_and_appends_remaining_tree(self):
        self.write_manifest(
            "version: 1\ndefaults:\n  ordering: auto\nsections:\n"
            "  - title: B Section\n    source: B/README.md\n    ordering: mixed\n"
        )
        generated = build_docs.prepare_navigation(self.root, self.manifest)
        self.assertEqual(generated, self.root / "mkdocs.generated.yml")
        content = generated.read_text(encoding="utf-8")
        self.assertLess(content.index("B/README.md"), content.index("index.md"))
        self.assertIn("A/README.md", content)
        self.assertIn("A/z.md", content)

    def test_manual_mode_requires_every_discovered_document(self):
        self.write_manifest(
            "version: 1\ndefaults:\n  ordering: manual\nsections:\n"
            "  - title: Home\n    source: README.md\n"
        )
        with self.assertRaisesRegex(ValueError, "leaves discovered Markdown files unlisted"):
            build_docs.prepare_navigation(self.root, self.manifest)

    def test_manual_mode_accepts_complete_order(self):
        self.write_manifest(
            "version: 1\ndefaults:\n  ordering: manual\nsections:\n"
            "  - title: Home\n    source: README.md\n"
            "  - title: B\n    source: B/README.md\n"
            "  - title: A\n    source: A/README.md\n    children:\n"
            "      - source: A/z.md\n"
        )
        generated = build_docs.prepare_navigation(self.root, self.manifest)
        content = generated.read_text(encoding="utf-8")
        self.assertLess(content.index("index.md"), content.index("B/README.md"))
        self.assertLess(content.index("B/README.md"), content.index("A/README.md"))

    def test_duplicate_sources_are_rejected(self):
        self.write_manifest(
            "version: 1\ndefaults:\n  ordering: mixed\nsections:\n"
            "  - source: README.md\n  - source: README.md\n"
        )
        with self.assertRaisesRegex(ValueError, "Duplicate navigation source"):
            build_docs.prepare_navigation(self.root, self.manifest)

    def test_missing_sources_are_rejected(self):
        self.write_manifest(
            "version: 1\ndefaults:\n  ordering: mixed\nsections:\n"
            "  - source: Missing/README.md\n"
        )
        with self.assertRaisesRegex(ValueError, "does not exist or is not discovered"):
            build_docs.prepare_navigation(self.root, self.manifest)

    def test_invalid_ordering_mode_is_rejected(self):
        self.write_manifest("version: 1\ndefaults:\n  ordering: random\nsections: []\n")
        with self.assertRaisesRegex(ValueError, "Invalid default ordering mode"):
            build_docs.prepare_navigation(self.root, self.manifest)


if __name__ == "__main__":
    unittest.main()
