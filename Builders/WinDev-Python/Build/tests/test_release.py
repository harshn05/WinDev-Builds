from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from windev_python.release import _parse_version, _sha256_from_inventory, discover_latest


class ReleaseParsingTests(unittest.TestCase):
    def test_standard_dot_zip_archive(self):
        self.assertEqual(
            _parse_version("WinPython64-3.14.10.0dot.zip"),
            ((3, 14, 10), "3.14.10.0", "dot", 0, "zip"),
        )

    def test_standard_slim_archive(self):
        self.assertEqual(
            _parse_version("WinPython64-3.14.10.0slim.7z"),
            ((3, 14, 10), "3.14.10.0", "slim", 0, "7z"),
        )

    def test_supports_post_revision(self):
        self.assertEqual(
            _parse_version("WinPython64-3.14.10.0slim_post1.7z"),
            ((3, 14, 10), "3.14.10.0", "slim", 1, "7z"),
        )

    def test_excludes_free_threaded_and_wrong_formats(self):
        self.assertIsNone(_parse_version("WinPython64-3.14.10.0slimf.7z"))
        self.assertIsNone(_parse_version("WinPython64-3.14.10.0dotf.zip"))
        self.assertIsNone(_parse_version("WinPython64-3.14.10.0slim.zip"))
        self.assertIsNone(_parse_version("WinPython64-3.14.10.0dot.7z"))
        self.assertIsNone(_parse_version("WinPython64-3.14.10.0slim.exe"))

    def test_discovery_selects_exact_version_and_requested_variant(self):
        archive_name = "WinPython64-3.14.10.0dot.zip"
        digest = "a" * 64
        payload = [
            {
                "tag_name": "release",
                "name": "WinPython release",
                "draft": False,
                "prerelease": False,
                "published_at": "2026-10-27T00:00:00Z",
                "html_url": "https://example.invalid/release",
                "assets": [
                    {"name": archive_name, "browser_download_url": "https://example.invalid/dot.zip"},
                    {"name": "WinPython64-3.14.10.0slim.7z", "browser_download_url": "https://example.invalid/slim.7z"},
                    {"name": "WinPython64-3.15.2.0dot.zip", "browser_download_url": "https://example.invalid/other.zip"},
                ],
            }
        ]
        inventory = f"MD5 | SHA-1 | SHA-256 | Binary\nabc | def | {digest} | {archive_name}\n"
        with patch("windev_python.release._get_bytes", side_effect=[
            json.dumps(payload).encode(), inventory.encode()
        ]):
            release = discover_latest("https://example.invalid/api", (3, 14, 10), "dot")
        self.assertEqual(release.archive_name, archive_name)
        self.assertEqual(release.variant, "dot")
        self.assertEqual(release.archive_format, "zip")
        self.assertEqual(release.sha256, digest)

    def test_reads_official_inventory_sha256(self):
        filename = "WinPython64-3.14.10.0slim_post1.7z"
        digest = "99df4d8f58db2fdcda3e629cba5d1550207b396a27c74b78bd96b753530bb217"
        inventory = (
            "MD5 | SHA-1 | SHA-256 | Binary | Size | blake2b-256\n"
            f"abc | def | {digest} | {filename} | 100 Bytes | ghi\n"
        )
        self.assertEqual(_sha256_from_inventory(inventory, filename), digest)

    def test_missing_hash_fails_closed(self):
        with self.assertRaises(ValueError):
            _sha256_from_inventory("no matching entry", "missing.7z")


if __name__ == "__main__":
    unittest.main()
