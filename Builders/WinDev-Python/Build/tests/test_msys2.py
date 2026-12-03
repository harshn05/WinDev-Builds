from __future__ import annotations

import unittest
from unittest.mock import patch

from windev_python.msys2 import discover_python_package


class Msys2VersionTests(unittest.TestCase):
    def test_parses_ucrt64_package_version_and_preserves_pacman_revision(self):
        page = b"""
        <html><body>
          <div>Package: mingw-w64-ucrt-x86_64-python</div>
          <div>Version:</div><span>3.14.10-4</span>
          <div>Repo: ucrt64</div>
        </body></html>
        """
        with patch("windev_python.msys2.urlopen") as urlopen:
            response = urlopen.return_value.__enter__.return_value
            response.read.return_value = page
            self.assertEqual(
                discover_python_package("mingw-w64-ucrt-x86_64-python", "https://packages.msys2.org/packages/example"),
                __import__("windev_python.msys2", fromlist=["Msys2PythonPackage"]).Msys2PythonPackage(
                    "mingw-w64-ucrt-x86_64-python", "3.14.10-4", (3, 14, 10)
                ),
            )

    def test_fails_closed_when_package_version_is_missing(self):
        with patch("windev_python.msys2.urlopen") as urlopen:
            response = urlopen.return_value.__enter__.return_value
            response.read.return_value = b"<html>Package page unavailable</html>"
            with self.assertRaisesRegex(RuntimeError, "MSYS2 package page did not identify|Could not identify"):
                discover_python_package("mingw-w64-ucrt-x86_64-python", "https://packages.msys2.org/packages/example")


if __name__ == "__main__":
    unittest.main()
