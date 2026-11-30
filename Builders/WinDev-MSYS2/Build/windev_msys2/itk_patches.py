from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class _Patch:
    name: str
    relative_path: Path
    old: bytes
    new: bytes
    expected_count: int
    line_marker: bytes | None = None


_PATCHES = (
    _Patch(
        name="ITKTargets-release.cmake",
        relative_path=Path("ucrt64/lib/cmake/ITK/ITKTargets-release.cmake"),
        old=(b'IMPORTED_LINK_DEPENDENT_LIBRARIES_RELEASE '
             b'"hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared"'),
        new=(b'IMPORTED_LINK_DEPENDENT_LIBRARIES_RELEASE '
             b'"hdf5_cpp;hdf5;hdf5_hl"'),
        expected_count=2,
    ),
    _Patch(
        name="ITKTargets.cmake",
        relative_path=Path("ucrt64/lib/cmake/ITK/ITKTargets.cmake"),
        old=b"hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared",
        new=b"hdf5_cpp;hdf5;hdf5_hl",
        expected_count=1,
        line_marker=b'INTERFACE_LINK_LIBRARIES "',
    ),
    _Patch(
        name="ITKHDF5.cmake",
        relative_path=Path("ucrt64/lib/cmake/ITK/Modules/ITKHDF5.cmake"),
        old=(b'set(ITKHDF5_LIBRARIES '
             b'"hdf5_cpp-shared;hdf5-shared;hdf5_hl-shared")'),
        new=b'set(ITKHDF5_LIBRARIES "hdf5_cpp;hdf5;hdf5_hl")',
        expected_count=1,
    ),
)


def _count(data: bytes, token: bytes, marker: bytes | None) -> int:
    if marker is None:
        return data.count(token)
    return sum(line.count(token) for line in data.splitlines() if marker in line)


def _replace(data: bytes, patch: _Patch) -> bytes:
    if patch.line_marker is None:
        return data.replace(patch.old, patch.new)
    return b"".join(
        line.replace(patch.old, patch.new) if patch.line_marker in line else line
        for line in data.splitlines(keepends=True)
    )


def _write_atomically(path: Path, data: bytes) -> None:
    temporary = path.with_name(path.name + ".windev-tmp")
    try:
        temporary.write_bytes(data)
        try:
            os.chmod(temporary, path.stat().st_mode)
        except OSError:
            pass
        temporary.replace(path)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def apply_itk_hdf5_patches(
    msys_root: Path,
    logger,
    *,
    itk_package_version: str | None = None,
) -> dict:
    """Apply the three ITK/HDF5 patches based on installed metadata signatures.

    This is deliberately not tied to a particular ITK version string. The
    known affected MSYS2 UCRT64 packages include ITK 5.4.6-2 (original report)
    and ITK 5.4.8-1 (current as of 2026-11-30). Exact source signatures and
    occurrence counts are checked instead of branching on package version.

    All three files are preflighted before any file is changed. Unexpected
    occurrence counts fail the build rather than publishing a partial patch.
    Original files are backed up as adjacent .bak files. Existing backups are
    never overwritten. Re-running this function on patched files is safe.
    """
    prepared: list[tuple[_Patch, Path, bytes, str]] = []

    for patch in _PATCHES:
        path = msys_root / patch.relative_path
        if not path.is_file():
            raise RuntimeError(
                f"Required ITK/HDF5 patch target is missing: {path}. "
                "Check that mingw-w64-ucrt-x86_64-itk is installed."
            )

        original = path.read_bytes()
        old_count = _count(original, patch.old, patch.line_marker)
        new_count = _count(original, patch.new, patch.line_marker)
        if old_count == patch.expected_count and new_count == 0:
            state = "needs_patch"
        elif old_count == 0 and new_count == patch.expected_count:
            state = "already_patched"
        else:
            version_text = (
                f" (installed ITK version: {itk_package_version})"
                if itk_package_version else ""
            )
            raise RuntimeError(
                f"Unexpected ITK/HDF5 metadata in {path}{version_text}: "
                f"expected {patch.expected_count} old occurrence(s) or "
                f"{patch.expected_count} patched occurrence(s), found "
                f"{old_count} old and {new_count} patched. Refusing to "
                "publish a partially patched runtime. Review the ITK package "
                "changes and update the patch rules."
            )
        prepared.append((patch, path, original, state))

    results = []
    for patch, path, original, state in prepared:
        backup = path.with_name(path.name + ".bak")
        backup_created = False

        if state == "needs_patch":
            if not backup.exists():
                shutil.copy2(path, backup)
                backup_created = True
            else:
                logger.warning(
                    "Existing ITK patch backup retained without overwrite: %s",
                    backup,
                )

            patched = _replace(original, patch)
            if _count(patched, patch.new, patch.line_marker) != patch.expected_count:
                raise RuntimeError(
                    f"Post-patch verification failed for {path}; original file "
                    "has not been replaced."
                )
            _write_atomically(path, patched)
            logger.info(
                "Applied ITK/HDF5 patch: %s (%d replacement(s)); backup: %s",
                patch.name, patch.expected_count, backup,
            )
            status = "applied"
        else:
            logger.info("ITK/HDF5 patch already present: %s", patch.name)
            status = "already_patched"

        results.append({
            "name": patch.name,
            "path": patch.relative_path.as_posix(),
            "status": status,
            "replacements": patch.expected_count,
            "backup": backup.name if backup.exists() else None,
            "backup_created": backup_created,
        })

    return {
        "status": "applied" if any(x["status"] == "applied" for x in results)
                  else "already_patched",
        "itk_package_version": itk_package_version,
        "backup_suffix": ".bak",
        "patches": results,
    }
