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


class DocumentTitleTests(unittest.TestCase):
    def test_front_matter_title_has_highest_priority(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "Module" / "README.md"
            source.parent.mkdir()
            markdown = '---\ntitle: "Explicit Module Title"\n---\n\n# H1 Title\n'
            self.assertEqual(build_docs.resolve_document_title(markdown, source, root), "Explicit Module Title")

    def test_first_h1_is_used_when_front_matter_title_is_absent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "Module" / "README.md"
            source.parent.mkdir()
            markdown = '---\nsummary: "metadata only"\n---\n\n# Actual Module Title\n'
            self.assertEqual(build_docs.resolve_document_title(markdown, source, root), "Actual Module Title")

    def test_h1_inside_fenced_code_is_ignored(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "Module" / "guide.md"
            source.parent.mkdir()
            markdown = '```md\n# Not a heading\n```\n\n# Real Heading\n'
            self.assertEqual(build_docs.resolve_document_title(markdown, source, root), "Real Heading")

    def test_filename_fallback_is_used_when_no_title_or_h1_exists(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "Module" / "README.md"
            source.parent.mkdir()
            self.assertEqual(build_docs.resolve_document_title("No heading here.\n", source, root), "Module")

    def test_generated_title_is_added_without_replacing_existing_front_matter(self):
        original = '---\ndescription: "A description"\n---\n\n# Module Title\n'
        generated = build_docs.add_generated_title(original, "Module Title")
        self.assertTrue(generated.startswith('---\ntitle: "Module Title"\ndescription: "A description"\n---\n'))
        self.assertEqual(build_docs.add_generated_title('---\ntitle: "Existing"\n---\n# H1\n', "H1"),
                         '---\ntitle: "Existing"\n---\n# H1\n')


    def test_breadcrumb_precedes_content_when_no_front_matter_exists(self):
        breadcrumb = "> **YOU ARE HERE**\n>\n> WinDev / Module\n\n"
        generated = build_docs.insert_breadcrumb_after_front_matter("# Module\n\nBody\n", breadcrumb)
        self.assertTrue(generated.startswith(breadcrumb + "# Module"))

    def test_breadcrumb_follows_front_matter_and_precedes_content(self):
        breadcrumb = "> **YOU ARE HERE**\n>\n> WinDev / Module\n\n"
        markdown = '---\ntitle: "Module"\n---\n\n# Module\n'
        generated = build_docs.insert_breadcrumb_after_front_matter(markdown, breadcrumb)
        self.assertTrue(generated.startswith('---\ntitle: "Module"\n---\n\n> **YOU ARE HERE**'))
        self.assertLess(generated.index("**YOU ARE HERE**"), generated.index("# Module"))

class DocumentationStagingTests(unittest.TestCase):
    def test_stages_markdown_with_title_and_breadcrumb_without_changing_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = "# Module Title\n\n[Home](../README.md)\n"
            (root / "README.md").write_text("# Home\n", encoding="utf-8")
            (root / "Module").mkdir()
            (root / "Module" / "README.md").write_text(original, encoding="utf-8")

            count, _ = build_docs.stage_documentation(root)

            self.assertEqual(count, 2)
            staged = (root / "docs" / "Module" / "README.md").read_text(encoding="utf-8")
            self.assertTrue(staged.startswith('---\ntitle: "Module Title"\n---\n\n> **YOU ARE HERE**'))
            self.assertIn("[Home](../index.md)", staged)
            self.assertIn("Source: `Module/README.md`", staged)
            self.assertLess(staged.index("**YOU ARE HERE**"), staged.index("# Module Title"))
            self.assertEqual((root / "Module" / "README.md").read_text(encoding="utf-8"), original)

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
