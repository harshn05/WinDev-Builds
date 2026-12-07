#!/usr/bin/env python3
"""Stage repository Markdown and prepare optional explicit MkDocs navigation."""

from __future__ import annotations

import json
import posixpath
import re
import shutil
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit

import yaml

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DOCS_ROOT = REPOSITORY_ROOT / "docs"
MANIFEST_PATH = REPOSITORY_ROOT / "tools" / "docs" / "docs-order.yml"
GENERATED_MKDOCS_CONFIG = REPOSITORY_ROOT / "mkdocs.generated.yml"
BASE_MKDOCS_CONFIG = REPOSITORY_ROOT / "mkdocs.yml"

EXCLUDED_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", ".venv", "venv",
    "node_modules", "Build-Output", "site",
}

MARKDOWN_LINK_RE = re.compile(r"(?P<prefix>!?\[[^\]]*\]\(\s*<?)(?P<url>[^)\s>]+)")
REFERENCE_LINK_RE = re.compile(r"(?P<prefix>^\s*\[[^\]]+\]:\s*<?)(?P<url>[^\s>]+)", re.MULTILINE)
HTML_LINK_RE = re.compile(r"(?P<prefix>(?:src|href)\s*=\s*[\"'])(?P<url>[^\"']+)", re.IGNORECASE)
FENCED_BLOCK_RE = re.compile(r"(^|\n)(?P<fence>```|~~~)[^\n]*\n.*?\n(?P=fence)[ \t]*(?=\n|$)", re.DOTALL)

_BASE_DIRECTORY_LABELS = {
    "_gnu_utils": "Command-Line Utilities", "_busybox_64u": "BusyBox Utilities",
    "_msys2": "MSYS2 Utilities", "_ohmyposh": "Oh My Posh", "_fonts": "Fonts",
    "_themes": "Themes", "_toolchains": "Toolchain Helpers", "_tools": "Portable Development Tools",
    "vscode": "Visual Studio Code", "frozen-extensions": "Frozen Extensions",
    "alacritty": "Alacritty and Zellij", "conemu": "ConEmu", "terminal": "Windows Terminal",
}


def _display_segment(segment: str) -> str:
    return _BASE_DIRECTORY_LABELS.get(segment.casefold(), segment.replace("-", " ").replace("_", " ").title())


def breadcrumb_for(source: Path, root: Path = REPOSITORY_ROOT) -> tuple[list[str], str]:
    relative = source.relative_to(root).as_posix()
    parts, filename = relative.split("/"), source.name
    directories = parts[:-1]
    if relative.casefold() == "readme.md":
        return ["WinDev", "WinDev Overview"], relative
    if directories and directories[0].casefold() == "builders":
        module = directories[1] if len(directories) > 1 else "Builders"
        labels = ["WinDev", "WinDev Builders", f"{module} Builder"]
        if len(directories) > 2 and directories[2].casefold() == "build":
            labels.append("Build Implementation")
        return labels, relative
    if directories and directories[0].casefold() == "packager":
        return ["WinDev", "Packaging and Distribution", "Packager"], relative
    if directories and directories[0].casefold() == "thirdpartynotices":
        return ["WinDev", "Packaging and Distribution", "Third-Party Notices"], relative
    if directories and directories[0].casefold() == "windevlauncherbuilder":
        return ["WinDev", "Documentation and Developer Tooling", "Native Launcher Builder"], relative
    if directories and directories[0].casefold() == "tools":
        labels = ["WinDev", "Documentation and Developer Tooling"]
        labels.extend(_display_segment(part) for part in directories[1:])
        labels.append("Documentation Guide" if filename.casefold() == "readme.md" else Path(filename).stem.replace("_", " ").title())
        return labels, relative
    if directories and directories[0].casefold().startswith("windev-"):
        module = directories[0]
        if module.casefold() == "windev-base" and len(directories) > 1:
            labels = ["WinDev", "WinDev-Base Components"]
            labels.extend(_display_segment(part) for part in directories[1:])
            labels.append("Component Guide" if filename.casefold() == "readme.md" else Path(filename).stem.replace("_", " ").replace("-", " ").title())
            return labels, relative
        if len(directories) == 1 and filename.casefold() == "readme.md":
            return ["WinDev", "WinDev Runtime Modules", module, "Runtime Overview"], relative
        labels = ["WinDev", "WinDev Runtime Modules", module]
        labels.extend(_display_segment(part) for part in directories[1:])
        labels.append("Evolution" if filename.casefold() == "evolution.md" else
                      "Component Guide" if filename.casefold() == "readme.md" else
                      Path(filename).stem.replace("_", " ").replace("-", " ").title())
        return labels, relative
    labels = ["WinDev"]
    labels.extend(_display_segment(part) for part in directories)
    labels.append("Component Guide" if filename.casefold() == "readme.md" else Path(filename).stem.replace("_", " ").replace("-", " ").title())
    return labels, relative


def source_breadcrumb(source: Path, root: Path = REPOSITORY_ROOT) -> str:
    labels, relative = breadcrumb_for(source, root)
    return f"> **YOU ARE HERE**\n>\n> {' / '.join(labels)}\n>\n> Source: `{relative}`\n\n"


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
    in_fence, fence_char, fence_len = False, "", 0
    for line in (markdown[match.end():] if match else markdown).splitlines():
        fence = _FENCE_LINE_RE.match(line)
        if fence:
            marker = fence.group(1)
            if not in_fence:
                in_fence, fence_char, fence_len = True, marker[0], len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            continue
        if not in_fence:
            heading = _H1_RE.match(line)
            if heading:
                return heading.group(1).strip() or None
    return None


def resolve_document_title(markdown: str, source: Path, root: Path = REPOSITORY_ROOT) -> str:
    existing, _ = _front_matter_title(markdown)
    if existing:
        return existing
    heading = _first_h1(markdown)
    if heading:
        return heading
    relative = source.relative_to(root)
    if source.name.casefold() == "readme.md":
        return "WinDev Documentation" if relative.as_posix().casefold() == "readme.md" else relative.parent.name.replace("-", " ").replace("_", " ").title()
    return source.stem.replace("-", " ").replace("_", " ").title()


def add_generated_title(markdown: str, title: str) -> str:
    existing, match = _front_matter_title(markdown)
    if existing:
        return markdown
    yaml_title = f"title: {json.dumps(title, ensure_ascii=False)}"
    if match:
        return markdown[:match.start("body")] + yaml_title + "\n" + match.group("body") + markdown[match.end("body"): ]
    return f"---\n{yaml_title}\n---\n\n{markdown}"


def is_excluded(path: Path, root: Path = REPOSITORY_ROOT) -> bool:
    try:
        relative = path.relative_to(root)
    except ValueError:
        return True
    return bool(relative.parts and relative.parts[0] == "docs") or any(part in EXCLUDED_DIRS for part in relative.parts)


def discover_markdown_files(root: Path = REPOSITORY_ROOT) -> list[Path]:
    files = [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".md" and not is_excluded(p, root)]
    return sorted(files, key=lambda p: p.relative_to(root).as_posix().casefold())


def destination_for(source: Path, root: Path = REPOSITORY_ROOT) -> Path:
    relative = source.relative_to(root)
    return root / "docs" / (Path("index.md") if relative.as_posix().casefold() == "readme.md" else relative.with_suffix(".md"))


def _markdown_index(files: list[Path], root: Path) -> dict[str, Path]:
    return {p.relative_to(root).as_posix().casefold(): destination_for(p, root) for p in files}


def _resolve_markdown_target(raw_url: str, source: Path, root: Path, index: dict[str, Path]) -> Path | None:
    parsed = urlsplit(raw_url)
    if parsed.scheme or parsed.netloc or not parsed.path:
        return None
    decoded = unquote(parsed.path).replace("\\", "/")
    candidate = (root / decoded.lstrip("/")) if decoded.startswith("/") else (source.parent / decoded)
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
    return next((index[item.casefold()] for item in candidates if item.casefold() in index), None)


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
        relative_target = posixpath.relpath(target.relative_to(root / "docs").as_posix(), source_destination.parent.relative_to(root / "docs").as_posix())
        if not relative_target.startswith("."):
            relative_target = "./" + relative_target
        return match.group("prefix") + urlunsplit(("", "", relative_target, parsed.query, parsed.fragment))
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
    return {m.group("url") for pattern in (MARKDOWN_LINK_RE, REFERENCE_LINK_RE, HTML_LINK_RE) for m in pattern.finditer(markdown)}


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
    match = _FRONT_MATTER_RE.match(markdown)
    return markdown[:match.end()] + "\n" + breadcrumb + markdown[match.end():].lstrip("\n") if match else breadcrumb + markdown


def _manifest_source_to_docs(source: str) -> str:
    normalized = source.replace("\\", "/")
    if normalized == "README.md":
        return "index.md"
    return str(Path(normalized).with_suffix(".md")).replace("\\", "/")


def _auto_nav_tree(paths: list[str]) -> list:
    tree: dict = {}
    for path in sorted(paths, key=str.casefold):
        parts = path.split("/")
        node = tree
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = path
    def emit(node: dict) -> list:
        result = []
        for key in sorted(node, key=str.casefold):
            value = node[key]
            if isinstance(value, dict):
                child = emit(value)
                index = next((entry for entry in child if isinstance(entry, str) and Path(entry).name.casefold() == "readme.md"), None)
                if index:
                    child.remove(index)
                    child.insert(0, index)
                result.append({key: child})
            else:
                result.append(value)
        return result
    return emit(tree)


def _manifest_nav_node(node: dict, discovered: dict[str, str], used: set[str], where: str) -> object:
    """Convert one manifest navigation node into an MkDocs nav entry.

    Supported forms:
      - {source: "path/to/page.md"}
      - {title: "Section", pages: ["one.md", "two.md"]}
      - {title: "Section", children: [...]}
      - {title: "Page", source: "page.md", children: [...]}
    """
    allowed = {"title", "source", "pages", "children"}
    if not isinstance(node, dict) or set(node) - allowed:
        keys = sorted(node) if isinstance(node, dict) else type(node).__name__
        raise ValueError(
            f"Invalid navigation entry at {where}: expected title, source, pages "
            f"and/or children; received {keys}."
        )

    title = node.get("title")
    source = node.get("source")
    pages = node.get("pages")
    children = node.get("children", [])

    if title is not None and (not isinstance(title, str) or not title.strip()):
        raise ValueError(f"Invalid title at {where}: expected a non-empty string.")

    if pages is not None:
        if not isinstance(pages, list):
            raise ValueError(f"Invalid pages at {where}: expected a list of repository-relative Markdown paths.")
        if children:
            raise ValueError(f"Navigation entry at {where} cannot combine pages and children.")
        children = [{"source": item} for item in pages]

    if source is not None:
        if not isinstance(source, str) or not source.strip():
            raise ValueError(f"Invalid source at {where}: expected a repository-relative Markdown path.")
        docs_path = _manifest_source_to_docs(source)
        key = docs_path.casefold()
        if key not in discovered:
            raise ValueError(f"Navigation source does not exist or is not discovered: {source}")
        if key in used:
            raise ValueError(f"Duplicate navigation source: {source}")
        used.add(key)
        page = docs_path
    else:
        page = None

    if not isinstance(children, list):
        raise ValueError(f"Invalid children at {where}: expected a list.")
    child_nodes = [
        _manifest_nav_node(item, discovered, used, f"{where}.children[{i}]")
        for i, item in enumerate(children)
    ]
    label = title or (
        Path(source).stem.replace("-", " ").replace("_", " ").title()
        if source else None
    )

    if page and child_nodes:
        return {label: [page, *child_nodes]}
    if page:
        return {label: page} if title else page
    if label and child_nodes:
        return {label: child_nodes}
    raise ValueError(f"Navigation entry at {where} must define a source or titled pages/children.")


def prepare_navigation(root: Path = REPOSITORY_ROOT, manifest_path: Path | None = None) -> Path | None:
    """Create a temporary MkDocs config only when manual/mixed navigation is requested."""
    manifest_path = manifest_path or (root / "tools" / "docs" / "docs-order.yml")
    generated_config = root / "mkdocs.generated.yml"
    if generated_config.exists():
        generated_config.unlink()
    if not manifest_path.exists():
        return None
    try:
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid documentation ordering YAML: {exc}") from exc
    allowed_manifest_keys = {"version", "defaults", "sections"}
    if not isinstance(manifest, dict):
        raise ValueError(
            f"Ordering manifest root must be a mapping; got {type(manifest).__name__} "
            f"from {manifest_path.resolve()}."
        )
    unexpected_manifest_keys = set(manifest) - allowed_manifest_keys
    if unexpected_manifest_keys:
        raise ValueError(
            "Ordering manifest must contain only version, defaults and sections "
            f"at the top level; unexpected keys: {sorted(unexpected_manifest_keys)!r}. "
            f"Loaded from: {manifest_path.resolve()}."
        )
    if manifest.get("version", 1) != 1:
        raise ValueError("Unsupported documentation ordering manifest version; expected version: 1.")
    defaults = manifest.get("defaults", {})
    if not isinstance(defaults, dict) or set(defaults) - {"ordering"}:
        raise ValueError("defaults must contain only the ordering property.")
    default_mode = defaults.get("ordering", "auto")
    if default_mode not in {"auto", "manual", "mixed"}:
        raise ValueError(f"Invalid default ordering mode: {default_mode}")
    sections = manifest.get("sections", [])
    if not isinstance(sections, list):
        raise ValueError("sections must be a list.")
    discovered_files = discover_markdown_files(root)
    discovered = {_manifest_source_to_docs(p.relative_to(root).as_posix()).casefold(): _manifest_source_to_docs(p.relative_to(root).as_posix()) for p in discovered_files}
    used: set[str] = set()
    explicit_nav = []
    has_non_auto = default_mode != "auto"
    for i, section in enumerate(sections):
        if not isinstance(section, dict):
            raise ValueError(f"sections[{i}] must be a mapping.")
        mode = section.get("ordering", default_mode)
        if mode not in {"auto", "manual", "mixed"}:
            raise ValueError(f"Invalid ordering mode at sections[{i}]: {mode}")
        if mode == "auto":
            continue
        has_non_auto = True
        node = {key: value for key, value in section.items() if key != "ordering"}
        explicit_nav.append(_manifest_nav_node(node, discovered, used, f"sections[{i}]"))
    if not has_non_auto:
        return None
    # Global manual mode is strict. Per-section manual overrides remain composable
    # with automatic sections and therefore append their undisclosed remainder.
    if default_mode == "manual" and all(section.get("ordering", default_mode) == "manual" for section in sections):
        missing = sorted(set(discovered) - used)
        if missing:
            raise ValueError("Manual ordering leaves discovered Markdown files unlisted: " + ", ".join(discovered[k] for k in missing[:20]))
    # Any pages not explicitly listed are appended in a generated hierarchy.
    remaining = [path for key, path in discovered.items() if key not in used]
    if remaining:
        explicit_nav.extend(_auto_nav_tree(remaining))
    nav_yaml = yaml.safe_dump({"nav": explicit_nav}, sort_keys=False, allow_unicode=True, default_flow_style=False)
    base_text = (root / "mkdocs.yml").read_text(encoding="utf-8")
    anchor = re.search(r"^site_dir:[^\n]*\n", base_text, re.MULTILINE)
    if not anchor:
        raise ValueError("Could not locate the site_dir setting in mkdocs.yml to inject generated navigation.")
    generated_config.write_text(base_text[:anchor.end()] + "\n" + nav_yaml + base_text[anchor.end():], encoding="utf-8", newline="\n")
    return generated_config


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
        target.write_text(insert_breadcrumb_after_front_matter(titled, source_breadcrumb(source, root)), encoding="utf-8", newline="\n")
        asset_count += copy_referenced_assets(source, original, root)
    if not (docs_root / "index.md").exists():
        (docs_root / "index.md").write_text('---\ntitle: "WinDev Documentation"\n---\n\n# WinDev Documentation\n', encoding="utf-8")
    return len(markdown_files), asset_count


def main() -> int:
    try:
        config = prepare_navigation()
        markdown_count, asset_count = stage_documentation()
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}")
        return 1
    print(f"Discovered and staged {markdown_count} Markdown files with source breadcrumbs and document titles.")
    print(f"Copied {asset_count} locally referenced assets.")
    if config:
        print(f"Prepared explicit MkDocs navigation: {config.name}")
    else:
        print("Using native MkDocs automatic navigation (unchanged).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
