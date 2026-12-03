from __future__ import annotations

import argparse
import html.parser
import os
import platform
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urljoin


WINDOWS_DOWNLOADS = "https://www.python.org/downloads/windows/"
USER_AGENT = "WinDev-Base-Builder/1.0"


class EmbeddableLinkParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        href = dict(attrs).get("href")
        if href and "-embed-amd64.zip" in href.lower():
            self.links.append(href)


def latest_embeddable_url() -> str:
    request = urllib.request.Request(
        WINDOWS_DOWNLOADS,
        headers={"User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        page = response.read().decode("utf-8", errors="replace")

    parser = EmbeddableLinkParser()
    parser.feed(page)
    if not parser.links:
        raise RuntimeError(
            "Could not find a Windows embeddable AMD64 package on python.org."
        )

    # The official page is ordered newest stable first. Ignore prerelease links.
    for link in parser.links:
        lowered = link.lower()
        if any(token in lowered for token in ("a1", "a2", "a3", "b1", "b2", "b3", "rc1", "rc2", "rc3")):
            continue
        return urljoin(WINDOWS_DOWNLOADS, link)

    return urljoin(WINDOWS_DOWNLOADS, parser.links[0])


def install_runtime(build_dir: Path) -> Path:
    if platform.system() != "Windows":
        raise RuntimeError("The embedded runtime bootstrap is intended for Windows.")

    runtime_dir = build_dir / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)

    url = latest_embeddable_url()
    archive = runtime_dir / "python-embed-amd64.zip"
    print(f"[WinDev] Latest embedded Python: {url}")

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response, archive.open("wb") as output:
        shutil.copyfileobj(response, output)

    with zipfile.ZipFile(archive) as package:
        package.extractall(runtime_dir)

    archive.unlink(missing_ok=True)

    # Add Build's parent (the Build directory) to the embeddable search path.
    # The embeddable distribution uses a version-specific pythonXY._pth file.
    pth_files = list(runtime_dir.glob("python*._pth"))
    if not pth_files:
        raise RuntimeError("Embeddable archive did not contain pythonXY._pth.")

    pth = pth_files[0]
    lines = pth.read_text(encoding="utf-8").splitlines()
    if ".." not in lines:
        lines.insert(1, "..")
    pth.write_text("\n".join(lines) + "\n", encoding="utf-8")

    python_exe = runtime_dir / "python.exe"
    if not python_exe.is_file():
        raise RuntimeError("python.exe missing from the embeddable distribution.")

    print(f"[WinDev] Embedded runtime installed: {python_exe}")
    return python_exe


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--install-runtime", action="store_true")
    args = parser.parse_args()
    if not args.install_runtime:
        parser.error("Use --install-runtime")
    try:
        install_runtime(Path(__file__).resolve().parent)
    except Exception as exc:
        print(f"[WinDev][ERROR] Runtime bootstrap failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
