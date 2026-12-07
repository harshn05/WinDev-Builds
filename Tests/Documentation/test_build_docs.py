from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "docs" / "build_docs.py"
SPEC = importlib.util.spec_from_file_location("build_docs", SCRIPT)
build_docs = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(build_docs)


class DocumentationDiscoveryTests(unittest.TestCase):
    def test_discovers_recursively_and_excludes_generated_directories(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "README.md").write_text("# Home", encoding="utf-8")
            (root / "Module").mkdir()
            (root / "Module" / "README.MD").write_text("# Module", encoding="utf-8")
            (root / "nested" / "docs").mkdir(parents=True)
            (root / "nested" / "docs" / "guide.md").write_text("# Guide", encoding="utf-8")
            (root / "Build-Output").mkdir()
            (root / "Build-Output" / "ignored.md").write_text("ignored", encoding="utf-8")
            found = build_docs.discover_markdown_files(root)
            relative = {item.relative_to(root).as_posix() for item in found}
            self.assertEqual(relative, {"Module/README.MD", "README.md", "nested/docs/guide.md"})

    def test_root_readme_maps_to_home_and_uppercase_extension_normalizes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "README.md"
            upper = root / "Module" / "README.MD"
            upper.parent.mkdir()
            upper.write_text("# Module", encoding="utf-8")
            self.assertEqual(build_docs.destination_for(home, root), root / "docs" / "index.md")
            self.assertEqual(build_docs.destination_for(upper, root), root / "docs" / "Module" / "README.md")


class BreadcrumbTests(unittest.TestCase):
    def test_builder_and_runtime_with_same_module_name_are_distinguished(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            builder = root / "Builders" / "WinDev-Base" / "README.md"
            runtime = root / "WinDev-Base" / "README.md"
            builder.parent.mkdir(parents=True)
            runtime.parent.mkdir(parents=True)
            builder_labels, builder_path = build_docs.breadcrumb_for(builder, root)
            runtime_labels, runtime_path = build_docs.breadcrumb_for(runtime, root)
            self.assertEqual(builder_labels, ["WinDev", "Builders", "WinDev-Base Builder"])
            self.assertEqual(runtime_labels, ["WinDev", "Runtime Modules", "WinDev-Base", "Runtime Overview"])
            self.assertEqual(builder_path, "Builders/WinDev-Base/README.md")
            self.assertEqual(runtime_path, "WinDev-Base/README.md")

    def test_nested_builder_readme_is_labelled_as_build_implementation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "Builders" / "WinDev-Base" / "Build" / "README.md"
            source.parent.mkdir(parents=True)
            labels, _ = build_docs.breadcrumb_for(source, root)
            self.assertEqual(labels, ["WinDev", "Builders", "WinDev-Base Builder", "Build Implementation"])

    def test_runtime_history_and_nested_component_have_contextual_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            history = root / "WinDev-MSYS2" / "Evolution.md"
            nested = root / "WinDev-Base" / "_GNU_Utils" / "_MSYS2" / "README.md"
            history.parent.mkdir(parents=True)
            nested.parent.mkdir(parents=True)
            self.assertEqual(
                build_docs.breadcrumb_for(history, root)[0],
                ["WinDev", "Module History", "WinDev-MSYS2", "Evolution"],
            )
            self.assertEqual(
                build_docs.breadcrumb_for(nested, root)[0],
                ["WinDev", "Runtime Modules", "WinDev-Base", "Command-Line Utilities", "MSYS2 Utilities", "Component Guide"],
            )


class DocumentationStagingTests(unittest.TestCase):
    def test_stages_markdown_and_rewrites_relative_markdown_links(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "README.md").write_text("# Home\n\n[Module](./Module/README.md)\n", encoding="utf-8")
            (root / "Module").mkdir()
            source_text = "# Module\n\n[Home](../README.md)\n\n[Repository](..)\n\n[Guide](./guide.md#usage)\n\n```md\n[Example](../README.md)\n```\n"
            (root / "Module" / "README.md").write_text(source_text, encoding="utf-8")
            (root / "Module" / "guide.md").write_text("# Guide\n", encoding="utf-8")

            count, _ = build_docs.stage_documentation(root)

            self.assertEqual(count, 3)
            home = (root / "docs" / "index.md").read_text(encoding="utf-8")
            module = (root / "docs" / "Module" / "README.md").read_text(encoding="utf-8")
            self.assertIn("[Module](./Module/README.md)", home)
            self.assertIn("[Home](../index.md)", module)
            self.assertIn("[Repository](../index.md)", module)
            self.assertIn("[Guide](./guide.md#usage)", module)
            self.assertIn("[Example](../README.md)", module)
            self.assertIn("**YOU ARE HERE**", module)
            self.assertIn("WinDev / Module / Component Guide", module)
            self.assertIn("Source: `Module/README.md`", module)
            self.assertEqual((root / "Module" / "README.md").read_text(encoding="utf-8"), source_text)

    def test_staging_recreates_docs_and_copies_local_assets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "README.md").write_text("# Home\n\n![Image](assets/picture.png)\n", encoding="utf-8")
            (root / "assets").mkdir()
            (root / "assets" / "picture.png").write_bytes(b"image")
            stale = root / "docs" / "stale.md"
            stale.parent.mkdir()
            stale.write_text("stale", encoding="utf-8")

            build_docs.stage_documentation(root)

            self.assertFalse(stale.exists())
            self.assertEqual((root / "docs" / "assets" / "picture.png").read_bytes(), b"image")


if __name__ == "__main__":
    unittest.main()
