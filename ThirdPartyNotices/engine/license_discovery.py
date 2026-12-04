"""Conservative discovery and byte-preserving collection of license/notice files.

Filename recognition is evidence of a candidate legal file, not a conclusion
about the license governing a component. No SPDX identifiers or license status
are inferred here.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re

from .models import normalize_relative_path


# Match conventional legal-file names, including suffixes such as .txt/.md and
# variants such as LICENSE-MIT, COPYING.LESSER, NOTICE.thirdparty.
_NAME_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("license", re.compile(r"^(?:license|licence|unlicense)(?:[._-].*)?$", re.I)),
    ("license", re.compile(r"^copying(?:[._-].*)?$", re.I)),
    ("notice", re.compile(r"^notice(?:[._-].*)?$", re.I)),
    ("copyright", re.compile(r"^copyright(?:[._-].*)?$", re.I)),
    ("attribution", re.compile(r"^(?:authors|acknowledg?ments?|credits)(?:[._-].*)?$", re.I)),
    ("patents", re.compile(r"^patents?(?:[._-].*)?$", re.I)),
)


@dataclass(frozen=True)
class DiscoveredLegalFile:
    source_path: str
    kind: str
    sha256: str
    collected_path: str
    duplicate_content: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "source_path": self.source_path,
            "kind": self.kind,
            "sha256": self.sha256,
            "collected_path": self.collected_path,
            "duplicate_content": self.duplicate_content,
        }


def classify_legal_filename(filename: str) -> str | None:
    """Return a conservative legal-file category based on basename only."""
    name = Path(filename).name
    for kind, pattern in _NAME_PATTERNS:
        if pattern.fullmatch(name):
            return kind
    return None


def discover_legal_files(module_root: Path) -> list[tuple[Path, str]]:
    """Find candidate legal files under a staged payload in stable path order.

    Symlinks are not followed or collected. The generated ThirdPartyNotices
    directory is excluded to keep repeated runs from rediscovering their output.
    """
    root = Path(module_root).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)

    found: list[tuple[Path, str]] = []
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        dirnames[:] = sorted(
            name for name in dirnames
            if name.casefold() != "thirdpartynotices"
            and not (current_path / name).is_symlink()
        )
        for filename in sorted(filenames, key=str.casefold):
            path = current_path / filename
            if path.is_symlink() or not path.is_file():
                continue
            kind = classify_legal_filename(filename)
            if kind is not None:
                relative = normalize_relative_path(path.relative_to(root).as_posix())
                found.append((path, kind))
    found.sort(key=lambda item: item[0].relative_to(root).as_posix().casefold())
    return found


def collect_legal_files(module_root: Path, output_root: Path) -> list[DiscoveredLegalFile]:
    """Copy discovered legal files byte-for-byte into a content-addressed tree.

    Identical bytes of the same category are stored once. Every original source
    path remains represented in the returned records, so attribution/evidence
    is not discarded. This function does not decide whether a file applies to a
    particular component.
    """
    root = Path(module_root).resolve(strict=True)
    output = Path(output_root).resolve()
    if not root.is_dir():
        raise NotADirectoryError(root)

    results: list[DiscoveredLegalFile] = []
    destinations: dict[tuple[str, str], str] = {}
    for source, kind in discover_legal_files(root):
        data = source.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        key = (kind, digest)
        duplicate = key in destinations
        if duplicate:
            relative_output = destinations[key]
        else:
            basename = re.sub(r"[^A-Za-z0-9._-]+", "_", source.name) or "LEGAL.txt"
            directory = {"license": "licenses", "notice": "notices", "copyright": "copyrights", "attribution": "attributions", "patents": "patents"}[kind]
            relative_output = f"{directory}/{digest}/{basename}"
            target = output / relative_output
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            destinations[key] = relative_output

        source_relative = normalize_relative_path(source.relative_to(root).as_posix())
        results.append(DiscoveredLegalFile(
            source_path=source_relative,
            kind=kind,
            sha256=digest,
            collected_path=normalize_relative_path(relative_output),
            duplicate_content=duplicate,
        ))
    return results
