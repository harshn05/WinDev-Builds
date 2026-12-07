#!/usr/bin/env python3
"""Stage repository Markdown and assets for MkDocs without editing sources."""

from __future__ import annotations

import json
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


# Explicit labels keep similarly named Builder and Runtime documents distinct.
_BASE_DIRECTORY_LABELS = {
    "_gnu_utils": "Command-Line Utilities",
    "_busybox_64u": "BusyBox Utilities",
    "_msys2": "MSYS2 Utilities",
    "_ohmyposh": "Oh My Posh",
    "_fonts": "Fonts",
    "_themes": "Themes",
    "_toolchains": "Toolchain Helpers",
    "_tools": "Portable Development Tools",
    "vscode": "Visual Studio Code",
    "frozen-extensions": "Frozen Extensions",
    "alacritty": "Alacritty and Zellij",
    "conemu": "ConEmu",
    "terminal": "Windows Terminal",
}


def _display_segment(segment: str) -> str:
    return _BASE_DIRECTORY_LABELS.get(segment.casefold(), segment.replace("-", " ").replace("_", " ").title())


def breadcrumb_for(source: Path, root: Path = REPOSITORY_ROOT) -> tuple[list[str], str]:
    """Return a human-readable hierarchy and exact repository-relative source path."""
    relative = source.relative_to(root).as_posix()
    parts = relative.split("/")
    filename = parts[-1]
    directories = parts[:-1]

    if relative.casefold() == "readme.md":
        return ["WinDev", "Project Overview"], relative

    if directories and directories[0].casefold() == "builders":
        module = directories[1] if len(directories) > 1 else "Builders"
        module_label = f"{module} Builder"
        if len(directories) > 2 and directories[2].casefold() == "build":
            labels = ["WinDev", "Builders", module_label, "Build Implementation"]
        else:
            labels = ["WinDev", "Builders", module_label]
        return labels, relative

    if directories and directories[0].casefold() == "packager":
        return ["WinDev", "Packaging and Distribution", "Packager"], relative

    if directories and directories[0].casefold() == "thirdpartynotices":
        return ["WinDev", "Packaging and Distribution", "Third-Party Notices"], relative

    if directories and directories[0].casefold() == "windevlauncherbuilder":
        return ["WinDev", "Tooling", "Native Launcher Builder"], relative

    if directories and directories[0].casefold() == "tools":
        labels = ["WinDev", "Documentation and Tooling"]
        labels.extend(_display_segment(part) for part in directories[1:])
        labels.append("Documentation Guide" if filename.casefold() == "readme.md" else Path(filename).stem.replace("_", " ").title())
        return labels, relative

    if directories and directories[0].casefold().startswith("windev-"):
        module = directories[0]
        if filename.casefold() == "evolution.md":
            return ["WinDev", "Module History", module, "Evolution"], relative
        if len(directories) == 1 and filename.casefold() == "readme.md":
            return ["WinDev", "Runtime Modules", module, "Runtime Overview"], relative
        labels = ["WinDev", "Runtime Modules", module]
        labels.extend(_display_segment(part) for part in directories[1:])
        if filename.casefold() == "readme.md":
            labels.append("Component Guide")
        else:
            labels.append(Path(filename).stem.replace("_", " ").replace("-", " ").title())
        return labels, relative

    labels = ["WinDev"]
    labels.extend(_display_segment(part) for part in directories)
    labels.append("Component Guide" if filename.casefold() == "readme.md" else Path(filename).stem.replace("_", " ").replace("-", " ").title())
    return labels, relative


def source_breadcrumb(source: Path, root: Path = REPOSITORY_ROOT) -> str:
    """Build the generated Markdown breadcrumb; never writes to the source file."""
    labels, relative = breadcrumb_for(source, root)
    hierarchy = " / ".join(labels)
    return (
        "> **YOU ARE HERE**\n>\n"
        f"> {hierarchy}\n>\n"
        f"> Source: `{relative}`\n\n"
    )


_FRONT_MATTER_RE = re.compile(r"\A(?:\ufeff)?---[ \t]*\r?\n(?P<body>.*?)(?:\r?\n)---[ \t]*(?:\r?\n|$)", re.DOTALL)
_H1_RE = re.compile(r"^[ \t]{0,3}#(?!#)[ \t]+(.+?)[ \t]*#*[ \t]*$", re.MULTILINE)
_FENCE_LINE_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")


def _front_matter_title(markdown: str) -> tuple[str | None, re.Match[str] | None]:
    match = _FRONT_MATTER_RE.match(markdown)
    if not match:
        return None, None
    title_match = re.search(r"^[ \t]*title[ \t]*:[ \t]*(.*?)\s*$", match.group("body"), re.MULTILINE)
    if not title_match:
        return None, match
    raw = title_match.group(1).strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
        raw = raw[1:-1]
    return raw or None, match


def _first_h1(markdown: str) -> str | None:
    match = _FRONT_MATTER_RE.match(markdown)
    content = markdown[match.end():] if match else markdown
    lines = content.splitlines()
    in_fence = False
    fence_char = ""
    fence_len = 0
    for line in lines:
        fence = _FENCE_LINE_RE.match(line)
        if fence:
            marker = fence.group(1)
            if not in_fence:
                in_fence, fence_char, fence_len = True, marker[0], len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            continue
        if in_fence:
            continue
        heading = _H1_RE.match(line)
        if heading:
            return heading.group(1).strip() or None
    return None


def resolve_document_title(markdown: str, source: Path, root: Path = REPOSITORY_ROOT) -> str:
    """Resolve title by front matter, first H1, then a readable source-path fallback."""
    existing, _ = _front_matter_title(markdown)
    if existing:
        return existing
    heading = _first_h1(markdown)
    if heading:
        return heading
    relative = source.relative_to(root)
    if source.name.casefold() == "readme.md":
        if relative.as_posix().casefold() == "readme.md":
            return "WinDev Documentation"
        return relative.parent.name.replace("-", " ").replace("_", " ").title()
    return source.stem.replace("-", " ").replace("_", " ").title()


def add_generated_title(markdown: str, title: str) -> str:
    """Ensure generated Markdown has MkDocs title metadata without changing source."""
    existing, match = _front_matter_title(markdown)
    if existing:
        return markdown
    yaml_title = f"title: {json.dumps(title, ensure_ascii=False)}"
    if match:
        return markdown[:match.start("body")] + yaml_title + "\n" + match.group("body") + markdown[match.end("body"):]
    return f"---\n{yaml_title}\n---\n\n{markdown}"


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


def insert_breadcrumb_after_front_matter(markdown: str, breadcrumb: str) -> str:
    """Place breadcrumb after YAML metadata and before the document body."""
    match = _FRONT_MATTER_RE.match(markdown)
    if match:
        return markdown[:match.end()] + "\n" + breadcrumb + markdown[match.end():].lstrip("\n")
    return breadcrumb + markdown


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
        titled = add_generated_title(rewritten, resolve_document_title(original, source, root))
        generated = insert_breadcrumb_after_front_matter(titled, source_breadcrumb(source, root))
        target.write_text(generated, encoding="utf-8", newline="\n")
        asset_count += copy_referenced_assets(source, original, root)
    if not (docs_root / "index.md").exists():
        (docs_root / "index.md").write_text('---\ntitle: "WinDev Documentation"\n---\n\n# WinDev Documentation\n', encoding="utf-8")
    return len(markdown_files), asset_count


def main() -> int:
    markdown_count, asset_count = stage_documentation()
    print(f"Discovered and staged {markdown_count} Markdown files with source breadcrumbs and document titles.")
    print(f"Copied {asset_count} locally referenced assets.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
