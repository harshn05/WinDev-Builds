from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass

USER_AGENT = "WinDev-Python-Builder/0.1"


@dataclass(frozen=True)
class WinPythonRelease:
    tag: str
    name: str
    version: str
    python_version: tuple[int, int, int]
    archive_name: str
    archive_url: str
    sha256: str
    published_at: str
    release_url: str


def _get_bytes(url: str, timeout: int = 45) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _parse_version(filename: str):
    match = re.fullmatch(
        r"WinPython64-(\d+)\.(\d+)\.(\d+)\.(\d+)slim(?:_post(\d+))?\.7z",
        filename,
        re.I,
    )
    if not match:
        return None
    major, minor, patch, build = map(int, match.groups()[:4])
    post_revision = int(match.group(5) or 0)
    return (major, minor, patch), f"{major}.{minor}.{patch}.{build}", post_revision


def _sha256_from_inventory(text: str, filename: str) -> str:
    # Official WinPython inventory is a pipe-delimited table. SHA-256 is column 3.
    for line in text.splitlines():
        if filename not in line:
            continue
        columns = [part.strip().strip("`*") for part in line.strip().strip("|").split("|")]
        if len(columns) >= 4:
            digest = columns[2].replace(" ", "")
            if re.fullmatch(r"[0-9a-fA-F]{64}", digest):
                return digest.lower()
        # Also accept whitespace-delimited historical inventory rows.
        match = re.search(r"\b([0-9a-fA-F]{64})\s+" + re.escape(filename) + r"\b", line)
        if match:
            return match.group(1).lower()
    raise ValueError(f"Official SHA-256 entry not found for {filename}")


def discover_latest(
    api_url: str,
    python_major: int = 3,
    python_minor: int = 14,
    checksum_inventory_url: str | None = None,
) -> WinPythonRelease:
    payload = json.loads(_get_bytes(api_url).decode("utf-8"))
    if not isinstance(payload, list):
        raise RuntimeError("WinPython releases API returned an unexpected response")

    candidates = []
    for release in payload:
        if release.get("draft") or release.get("prerelease"):
            continue
        assets = release.get("assets") or []
        archives = [
            asset for asset in assets
            if _parse_version(str(asset.get("name", "")))
        ]
        for asset in archives:
            parsed = _parse_version(asset["name"])
            if not parsed:
                continue
            py_version, full_version, post_revision = parsed
            if py_version[:2] != (python_major, python_minor):
                continue
            candidates.append((py_version, full_version, post_revision, release, asset))

    if not candidates:
        raise RuntimeError(
            f"No stable WinPython x64 Slim release for Python {python_major}.{python_minor} was found"
        )

    _, full_version, _, release, archive = max(
        candidates, key=lambda item: (item[0], item[1], item[2])
    )
    # Use WinPython's central, maintained checksum inventory. Per-release hash
    # assets can predate regenerated *_postN archives and therefore omit them.
    inventory_url = checksum_inventory_url or (
        "https://raw.githubusercontent.com/winpython/winpython.github.io/master/md5_sha1.txt"
    )
    inventory = _get_bytes(inventory_url).decode("utf-8", errors="replace")
    digest = _sha256_from_inventory(inventory, archive["name"])
    return WinPythonRelease(
        tag=str(release.get("tag_name", "")),
        name=str(release.get("name") or release.get("tag_name") or "WinPython"),
        version=full_version,
        python_version=tuple(_parse_version(archive["name"])[0]),
        archive_name=archive["name"],
        archive_url=str(archive["browser_download_url"]),
        sha256=digest,
        published_at=str(release.get("published_at", "")),
        release_url=str(release.get("html_url", "")),
    )
