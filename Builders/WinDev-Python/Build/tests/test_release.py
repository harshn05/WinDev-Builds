from __future__ import annotations

import unittest

from windev_python.release import _parse_version, _sha256_from_inventory


class ReleaseParsingTests(unittest.TestCase):
    def test_standard_slim_archive(self):
        self.assertEqual(
            _parse_version("WinPython64-3.14.10.0slim.7z"),
            ((3, 14, 10), "3.14.10.0", 0),
        )

    def test_excludes_slimf_and_exe(self):
        self.assertIsNone(_parse_version("WinPython64-3.14.10.0slimf.7z"))
        self.assertIsNone(_parse_version("WinPython64-3.14.10.0slim.exe"))

    def test_reads_official_inventory_sha256(self):
        filename = "WinPython64-3.14.10.0slim_post1.7z"
        digest = "99df4d8f58db2fdcda3e629cba5d1550207b396a27c74b78bd96b753530bb217"
        inventory = (
            "MD5 | SHA-1 | SHA-256 | Binary | Size | blake2b-256\n"
            f"abc | def | {digest} | {filename} | 100 Bytes | ghi\n"
        )
        self.assertEqual(_sha256_from_inventory(inventory, filename), digest)

    def test_reads_post1_hash_from_official_global_inventory(self):
        filename = "WinPython64-3.14.10.0slim_post1.7z"
        digest = "99df4d8f58db2fdcda3e629cba5d1550207b396a27c74b78bd96b753530bb217"
        inventory = (
            "### WinPython 2026-04 post1\n"
            "MD5 | SHA-1 | SHA-256 | Binary | Size | blake2b-256\n"
            "--- | --- | --- | --- | --- | ---\n"
            f"89757aa24963eabbc61fe08cedba33ac | 93cc782bd24e29f7c71eed819f3a19753f28012a | {digest} | {filename} | 667 873 591 Bytes | ghi\n"
        )
        self.assertEqual(_sha256_from_inventory(inventory, filename), digest)

    def test_missing_hash_fails_closed(self):
        with self.assertRaises(ValueError):
            _sha256_from_inventory("no matching entry", "missing.7z")


if __name__ == "__main__":
    unittest.main()
