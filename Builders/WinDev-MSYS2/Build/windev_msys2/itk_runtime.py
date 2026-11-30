from __future__ import annotations

import os
import shutil
from pathlib import Path


_SOURCE = Path("ucrt64/lib/libitkminc2.dll")
_DESTINATION = Path("ucrt64/bin/libitkminc2.dll")
_IMPORT_LIBRARY = Path("ucrt64/lib/libitkminc2.dll.a")


def ensure_itk_runtime_dll(msys_root: Path, logger) -> dict:
    """Make the ITK MINC2 runtime DLL discoverable from UCRT64's bin directory.

    MSYS2's ITK package installs both libitkminc2.dll and its import library in
    ucrt64/lib. Runtime DLLs are expected to be discoverable from ucrt64/bin.
    Keep the original DLL in lib: ITK's exported CMake target metadata can
    refer to that exact location. The .dll.a import library also stays there.

    The copy is byte-verified and idempotent. An existing, different file in
    bin is treated as a collision and is never overwritten.
    """
    source = msys_root / _SOURCE
    destination = msys_root / _DESTINATION
    import_library = msys_root / _IMPORT_LIBRARY

    if not source.is_file():
        raise RuntimeError(
            f"Required ITK MINC2 DLL is missing: {source}. "
            "The installed ITK package layout may have changed; inspect its "
            "CMake imported-target metadata before changing this repair."
        )
    if not import_library.is_file():
        raise RuntimeError(
            f"ITK MINC2 import library is missing: {import_library}. "
            "Refusing to stage an incomplete ITK installation."
        )

    source_bytes = source.read_bytes()
    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.exists():
        if not destination.is_file() or destination.read_bytes() != source_bytes:
            raise RuntimeError(
                f"ITK MINC2 runtime DLL destination already exists with "
                f"different content: {destination}. Refusing to overwrite it."
            )
        status = "already_present"
        logger.info(
            "ITK MINC2 runtime DLL copy already present and verified: %s",
            destination,
        )
    else:
        temporary = destination.with_name(destination.name + ".windev-tmp")
        try:
            temporary.unlink(missing_ok=True)
            shutil.copy2(source, temporary)
            if temporary.read_bytes() != source_bytes:
                raise RuntimeError(
                    f"ITK MINC2 DLL copy verification failed: {temporary}"
                )
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)

        status = "copied"
        logger.info(
            "Copied ITK MINC2 runtime DLL to %s; original retained at %s",
            destination,
            source,
        )

    return {
        "status": status,
        "source": _SOURCE.as_posix(),
        "destination": _DESTINATION.as_posix(),
        "import_library": _IMPORT_LIBRARY.as_posix(),
        "source_retained": True,
        "size_bytes": len(source_bytes),
    }
