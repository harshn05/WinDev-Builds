from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
if str(BUILD) not in sys.path:
    sys.path.insert(0, str(BUILD))

from windev_msys2.itk_runtime import ensure_itk_runtime_dll


class _QuietLogger:
    def info(self, *args):
        pass


class ItkRuntimeDllTests(unittest.TestCase):
    @staticmethod
    def _fixture(root: Path):
        lib = root / "ucrt64" / "lib"
        bin_dir = root / "ucrt64" / "bin"
        lib.mkdir(parents=True)
        bin_dir.mkdir(parents=True)
        source = lib / "libitkminc2.dll"
        import_library = lib / "libitkminc2.dll.a"
        destination = bin_dir / "libitkminc2.dll"
        source_bytes = b"fixture: ITK MINC2 runtime DLL\x00\x01"
        import_bytes = b"fixture: GNU import library"
        source.write_bytes(source_bytes)
        import_library.write_bytes(import_bytes)
        return source, destination, import_library, source_bytes, import_bytes

    def test_copies_runtime_dll_and_keeps_original_and_import_library(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, destination, import_library, source_bytes, import_bytes = self._fixture(root)

            result = ensure_itk_runtime_dll(root, _QuietLogger())

            self.assertEqual(result["status"], "copied")
            self.assertEqual(destination.read_bytes(), source_bytes)
            self.assertEqual(source.read_bytes(), source_bytes)
            self.assertEqual(import_library.read_bytes(), import_bytes)
            self.assertTrue(result["source_retained"])

    def test_operation_is_idempotent_and_verifies_existing_copy(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _, destination, _, source_bytes, _ = self._fixture(root)

            first = ensure_itk_runtime_dll(root, _QuietLogger())
            second = ensure_itk_runtime_dll(root, _QuietLogger())

            self.assertEqual(first["status"], "copied")
            self.assertEqual(second["status"], "already_present")
            self.assertEqual(destination.read_bytes(), source_bytes)

    def test_refuses_to_overwrite_different_destination(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _, destination, _, _, _ = self._fixture(root)
            destination.write_bytes(b"different DLL")

            with self.assertRaisesRegex(RuntimeError, "Refusing to overwrite"):
                ensure_itk_runtime_dll(root, _QuietLogger())

            self.assertEqual(destination.read_bytes(), b"different DLL")

    def test_fails_when_source_dll_is_missing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, _, _, _, _ = self._fixture(root)
            source.unlink()

            with self.assertRaisesRegex(RuntimeError, "Required ITK MINC2 DLL is missing"):
                ensure_itk_runtime_dll(root, _QuietLogger())

    def test_fails_when_import_library_is_missing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _, _, import_library, _, _ = self._fixture(root)
            import_library.unlink()

            with self.assertRaisesRegex(RuntimeError, "import library is missing"):
                ensure_itk_runtime_dll(root, _QuietLogger())


if __name__ == "__main__":
    unittest.main()
