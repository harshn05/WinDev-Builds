from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

import sys
BUILD_DIR = Path(__file__).resolve().parents[1]
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

from windev_python.archive import extract_archive


class ArchiveExtractionTests(unittest.TestCase):
    def test_dot_zip_extracts_without_external_7zip(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "WinPython64-testdot.zip"
            destination = root / "extracted"
            with zipfile.ZipFile(archive, "w") as package:
                package.writestr("WPy/python-3.14/python.exe", b"python")
            extract_archive(archive, destination, root, logger=unittest.mock.Mock())
            self.assertEqual(
                (destination / "WPy/python-3.14/python.exe").read_bytes(),
                b"python",
            )

    def test_rejects_unsupported_archive_format(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "WinPython.exe"
            archive.write_bytes(b"not an archive")
            with self.assertRaisesRegex(RuntimeError, "Unsupported"):
                extract_archive(archive, root / "out", root, logger=unittest.mock.Mock())


if __name__ == "__main__":
    unittest.main()
