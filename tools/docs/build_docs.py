#!/usr/bin/env python3
"""Stage repository Markdown and assets for MkDocs without editing sources."""

from __future__ import annotations

import posixpath
import re
import shutil
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DOCS_ROOT = REPOSITORY_ROOT / "docs"

EXCLUDED_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", ".venv", "venv",
    "node_modules", "Build-Output", "site",
}

# Deliberately limited to ordinary Markdown inline/reference links and HTML
# src/href attributes. Fenced code blocks are left alone.
MARKDOWN_LINK_RE = re.compile(r"(?P<prefix>!?\[[^\]]*\]\(\s*<?)(?P<url>[^)\s>]+)")
REFERENCE_LINK_RE = re.compile(r"(?P<prefix>^\s*\[[^\]]+\]:\s*<?)(?P<url>[^\s>]+)", re.MULTILINE)
HTML_LINK_RE = re.compile(r"(?P<prefix>(?:src|href)\s*=\s*[\"'])(?P<url>[^\"']+)", re.IGNORECASE)
FENCED_BLOCK_RE = re.compile(r"(^|\n)(?P<fence>```|~~~)[^\n]*\n.*?\n(?P=fence)[ \t]*(?=\n|$)", re.DOTALL)


def is_excluded(path: Path, root: Path = REPOSITORY_ROOT) -> bool:
    try:
        relative = path.relative_to(root)
    except ValueError:
        return True
    if relative.parts and relative.parts[0] == "docs":
        return True
    return any(part in EXCLUDED_DIRS for part in relative.parts)


def discover_markdown_files(root: Path = REPOSITORY_ROOT) -> list[Path]:
    files = []
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() == ".md" and not is_excluded(path, root):
            files.append(path)
    return sorted(files, key=lambda p: p.relative_to(root).as_posix().casefold())


def destination_for(source: Path, root: Path = REPOSITORY_ROOT) -> Path:
    relative = source.relative_to(root)
    if relative.as_posix().casefold() == "readme.md":
        return root / "docs" / "index.md"
    return root / "docs" / relative.with_suffix(".md")


def _markdown_index(files: list[Path], root: Path) -> dict[str, Path]:
    return {p.relative_to(root).as_posix().casefold(): destination_for(p, root) for p in files}


def _resolve_markdown_target(raw_url: str, source: Path, root: Path, index: dict[str, Path]) -> Path | None:
    parsed = urlsplit(raw_url)
    if parsed.scheme or parsed.netloc or not parsed.path:
        return None
    decoded = unquote(parsed.path).replace("\\", "/")
    if decoded.startswith("/"):
        candidate = root / decoded.lstrip("/")
    else:
        candidate = source.parent / decoded
    try:
        candidate = candidate.resolve()
        relative = candidate.relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        return None

    candidates = [relative]
    if candidate.is_dir():
        directory = "" if relative == "." else relative.rstrip("/") + "/"
        candidates.extend([directory + "README.md", directory + "index.md"])
    elif not Path(relative).suffix:
        candidates.extend([relative + ".md", relative.rstrip("/") + "/README.md", relative.rstrip("/") + "/index.md"])
    elif Path(relative).suffix.lower() == ".md":
        candidates = [relative]
    for item in candidates:
        destination = index.get(item.casefold())
        if destination is not None:
            return destination
    return None


def rewrite_markdown_links(markdown: str, source: Path, root: Path, index: dict[str, Path]) -> str:
    source_destination = destination_for(source, root)

    def replace_url(match: re.Match[str]) -> str:
        raw_url = match.group("url")
        target = _resolve_markdown_target(raw_url, source, root, index)
        parsed = urlsplit(raw_url)
        if target is None:
            # Existing repository paths without a Markdown landing page (for
            # example, a source-code directory) belong on GitHub, not in MkDocs.
            if parsed.scheme or parsed.netloc or not parsed.path:
                return match.group(0)
            decoded = unquote(parsed.path).replace("\\", "/")
            candidate = (root / decoded.lstrip("/")) if decoded.startswith("/") else (source.parent / decoded)
            try:
                candidate = candidate.resolve()
                relative = candidate.relative_to(root.resolve()).as_posix()
            except (ValueError, OSError):
                return match.group(0)
            if not candidate.exists():
                return match.group(0)
            kind = "tree" if candidate.is_dir() else "blob"
            return match.group("prefix") + urlunsplit(("https", "github.com", f"/harshn05/WinDev-Builds/{kind}/main/{quote(relative, safe='/')}", parsed.query, parsed.fragment))
        relative_target = posixpath.relpath(
            target.relative_to(root / "docs").as_posix(),
            source_destination.parent.relative_to(root / "docs").as_posix(),
        )
        if not relative_target.startswith("."):
            relative_target = "./" + relative_target
        rewritten = urlunsplit(("", "", relative_target, parsed.query, parsed.fragment))
        return match.group("prefix") + rewritten

    # Avoid rewriting examples inside fenced code blocks.
    fenced: list[str] = []

    def stash(match: re.Match[str]) -> str:
        fenced.append(match.group(0))
        return f"\x00FENCED{len(fenced) - 1}\x00"

    protected = FENCED_BLOCK_RE.sub(stash, markdown)
    for pattern in (MARKDOWN_LINK_RE, REFERENCE_LINK_RE, HTML_LINK_RE):
        protected = pattern.sub(replace_url, protected)
    for number, block in enumerate(fenced):
        protected = protected.replace(f"\x00FENCED{number}\x00", block)
    return protected


def referenced_local_assets(markdown: str) -> set[str]:
    references = set()
    for pattern in (MARKDOWN_LINK_RE, REFERENCE_LINK_RE, HTML_LINK_RE):
        references.update(m.group("url") for m in pattern.finditer(markdown))
    return references


def copy_referenced_assets(source: Path, markdown: str, root: Path = REPOSITORY_ROOT) -> int:
    copied = 0
    for raw_url in referenced_local_assets(markdown):
        parsed = urlsplit(raw_url.strip())
        if parsed.scheme or parsed.netloc or not parsed.path:
            continue
        relative_url = unquote(parsed.path)
        candidate = (root / relative_url.lstrip("/")) if relative_url.startswith("/") else (source.parent / relative_url)
        try:
            candidate = candidate.resolve()
            candidate.relative_to(root.resolve())
        except (ValueError, OSError):
            continue
        if not candidate.is_file() or candidate.suffix.lower() == ".md" or is_excluded(candidate, root):
            continue
        target = root / "docs" / candidate.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(candidate, target)
        copied += 1
    return copied


def stage_documentation(root: Path = REPOSITORY_ROOT) -> tuple[int, int]:
    docs_root = root / "docs"
    if docs_root.exists():
        shutil.rmtree(docs_root)
    docs_root.mkdir(parents=True)

    markdown_files = discover_markdown_files(root)
    index = _markdown_index(markdown_files, root)
    asset_count = 0
    for source in markdown_files:
        target = destination_for(source, root)
        target.parent.mkdir(parents=True, exist_ok=True)
        original = source.read_text(encoding="utf-8-sig")
        rewritten = rewrite_markdown_links(original, source, root, index)
        target.write_text(rewritten, encoding="utf-8", newline="\n")
        asset_count += copy_referenced_assets(source, original, root)

    if not (docs_root / "index.md").exists():
        (docs_root / "index.md").write_text("# WinDev Documentation\n", encoding="utf-8")
    return len(markdown_files), asset_count


def main() -> int:
    markdown_count, asset_count = stage_documentation()
    print(f"Discovered and staged {markdown_count} Markdown files.")
    print(f"Copied {asset_count} locally referenced assets.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
