from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.request import Request, urlopen

USER_AGENT = "WinDev-Python-Builder/0.2"


@dataclass(frozen=True)
class Msys2PythonPackage:
    name: str
    package_version: str
    python_version: tuple[int, int, int]


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        text = data.strip()
        if text:
            self.parts.append(text)


def discover_python_package(package_name: str, package_url: str, timeout: int = 45) -> Msys2PythonPackage:
    """Read the current UCRT64 Python package version from the official MSYS2 package page."""
    request = Request(package_url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=timeout) as response:
            html = response.read().decode("utf-8", errors="replace")
    except Exception as exc:
        raise RuntimeError(f"Could not query the MSYS2 Python package page: {package_url}: {exc}") from exc

    parser = _TextExtractor()
    parser.feed(html)
    text = " ".join(parser.parts)
    if package_name not in text or "ucrt64" not in text.lower():
        raise RuntimeError(
            f"MSYS2 package page did not identify {package_name!r} in the UCRT64 repository"
        )
    match = re.search(r"\bVersion:\s*(\d+\.\d+\.\d+-\d+)\b", text)
    if not match:
        raise RuntimeError(
            "Could not identify a stable x.y.z-pkgrel MSYS2 Python package version "
            f"on the official package page: {package_url}"
        )
    package_version = match.group(1)
    python_version = tuple(map(int, package_version.split("-", 1)[0].split(".")))
    return Msys2PythonPackage(package_name, package_version, python_version)
