from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from .models import Package

USER_AGENT = "WinDev-Base-Builder/0.2"
DEFAULT_CACHE_TTL = 6 * 60 * 60


@dataclass(frozen=True)
class ReleaseAsset:
    version: str
    name: str
    url: str


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() != "a":
            return
        for key, value in attrs:
            if key.lower() == "href" and value:
                self.links.append(value)


def _request(url: str, headers: dict[str, str] | None = None):
    request_headers = {"User-Agent": USER_AGENT}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, headers=request_headers)
    return urllib.request.urlopen(request, timeout=45)


def _get_json(url: str) -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        with _request(url, headers) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"GitHub API returned HTTP {exc.code}: {detail}") from exc


def _release_from_api(owner_repo: str, package: Package) -> ReleaseAsset:
    release = _get_json(f"https://api.github.com/repos/{owner_repo}/releases/latest")
    assets = release.get("assets", [])
    pattern = re.compile(package.asset_pattern, re.IGNORECASE)
    matches = [a for a in assets if pattern.search(a.get("name", ""))]
    if not matches:
        available = ", ".join(a.get("name", "") for a in assets[:40])
        raise RuntimeError(
            f"No release asset matched /{package.asset_pattern}/ for {owner_repo} "
            f"({release.get('tag_name', 'unknown')}). Available assets: {available}"
        )
    matches.sort(key=lambda item: len(item.get("name", "")))
    asset = matches[0]
    return ReleaseAsset(
        version=str(release.get("tag_name", "unknown")),
        name=str(asset["name"]),
        url=str(asset["browser_download_url"]),
    )


def _release_from_web(owner_repo: str, package: Package) -> ReleaseAsset:
    # /releases/latest is redirected by GitHub to /releases/tag/<tag>.
    latest_url = f"https://github.com/{owner_repo}/releases/latest"
    with _request(latest_url) as response:
        final_url = response.geturl()
        # Consume response so urllib closes the connection cleanly.
        response.read(1)

    match = re.search(r"/releases/tag/([^/?#]+)", urllib.parse.urlparse(final_url).path)
    if not match:
        raise RuntimeError(
            f"Could not resolve latest release tag for {owner_repo}; GitHub redirected to {final_url}"
        )
    tag = urllib.parse.unquote(match.group(1))
    expanded_url = (
        f"https://github.com/{owner_repo}/releases/expanded_assets/"
        f"{urllib.parse.quote(tag, safe='')}"
    )
    with _request(expanded_url, {"Accept": "text/html"}) as response:
        html = response.read().decode("utf-8", errors="replace")

    parser = _LinkParser()
    parser.feed(html)
    prefix = f"/{owner_repo}/releases/download/"
    candidates: dict[str, str] = {}
    for href in parser.links:
        href = urllib.parse.unquote(href)
        if not href.startswith(prefix):
            continue
        tail = href[len(prefix):]
        parts = tail.split("/", 1)
        if len(parts) != 2:
            continue
        asset_name = parts[1].split("?", 1)[0]
        candidates[asset_name] = urllib.parse.urljoin("https://github.com", href)

    pattern = re.compile(package.asset_pattern, re.IGNORECASE)
    matches = [(name, url) for name, url in candidates.items() if pattern.search(name)]
    if not matches:
        available = ", ".join(sorted(candidates)[:40])
        raise RuntimeError(
            f"No release asset matched /{package.asset_pattern}/ for {owner_repo} "
            f"({tag}). Assets found on GitHub release page: {available or 'none'}"
        )
    matches.sort(key=lambda item: len(item[0]))
    name, url = matches[0]
    return ReleaseAsset(version=tag, name=name, url=url)


def _cache_path(cache_dir: Path | None, owner_repo: str, asset_pattern: str) -> Path | None:
    if cache_dir is None:
        return None
    import hashlib
    pattern_hash = hashlib.sha256(asset_pattern.encode("utf-8")).hexdigest()[:12]
    safe_name = owner_repo.replace("/", "__") + "__" + pattern_hash + ".json"
    return cache_dir / ".release-cache" / safe_name


def _read_cache(path: Path | None) -> ReleaseAsset | None:
    if path is None or not path.is_file():
        return None
    ttl = int(os.environ.get("WINDEV_RELEASE_CACHE_TTL", DEFAULT_CACHE_TTL))
    try:
        if time.time() - path.stat().st_mtime > ttl:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return ReleaseAsset(
            version=str(data["version"]),
            name=str(data["name"]),
            url=str(data["url"]),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _write_cache(path: Path | None, asset: ReleaseAsset) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(
        json.dumps({"version": asset.version, "name": asset.name, "url": asset.url}, indent=2),
        encoding="utf-8",
    )
    temp.replace(path)


def resolve_github_release(package: Package, cache_dir: Path | None = None) -> ReleaseAsset:
    owner_repo = package.source.strip("/")
    cache = _cache_path(cache_dir, owner_repo, package.asset_pattern)
    cached = _read_cache(cache)
    if cached is not None:
        return cached

    # Prefer the authenticated REST API only when the user supplied a token.
    # Anonymous builds use GitHub's ordinary release pages, which are not subject
    # to the low unauthenticated REST API quota that caused the previous failure.
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        try:
            asset = _release_from_api(owner_repo, package)
        except Exception:
            # A stale/invalid token or an API quota response should not block
            # resolution. Fall back to the regular GitHub release web page.
            asset = _release_from_web(owner_repo, package)
    else:
        asset = _release_from_web(owner_repo, package)

    _write_cache(cache, asset)
    return asset



def resolve_msys2_package(package: Package, cache_dir: Path | None = None) -> ReleaseAsset:
    """Resolve the newest binary package from an official MSYS2 repository index.

    source format: <repository>/<package-name>, e.g. msys/axel or
    ucrt64/mingw-w64-ucrt-x86_64-upx.
    """
    source = package.source.strip("/")
    if "/" not in source:
        raise ValueError(
            f"MSYS2 package source for {package.name} must be repository/package"
        )
    repository, package_name = source.split("/", 1)
    repository_paths = {
        "msys": "msys/x86_64",
        "ucrt64": "mingw/ucrt64",
    }
    if repository not in repository_paths:
        raise ValueError(f"Unsupported MSYS2 repository '{repository}' for {package.name}")

    cache = _cache_path(
        cache_dir, f"msys2/{source}",
        f"{repository_paths[repository]}|{package.asset_pattern or package_name}",
    )
    cached = _read_cache(cache)
    if cached is not None:
        return cached

    # MSYS packages live under /msys/x86_64, while UCRT64 packages
    # are hosted under /mingw/ucrt64. These repository paths are not
    # interchangeable even though both package filenames end in x86_64.
    index_url = f"https://repo.msys2.org/{repository_paths[repository]}/"
    with _request(index_url, {"Accept": "text/html"}) as response:
        html = response.read().decode("utf-8", errors="replace")

    parser = _LinkParser()
    parser.feed(html)
    prefix = package_name + "-"
    suffixes = ("-any.pkg.tar.zst", "-x86_64.pkg.tar.zst")
    candidates = []
    for href in parser.links:
        name = urllib.parse.unquote(href.rsplit("/", 1)[-1])
        suffix = next((item for item in suffixes if name.endswith(item)), None)
        if name.startswith(prefix) and suffix:
            version = name[len(prefix):-len(suffix)]
            if version:
                candidates.append((version, name))

    if not candidates:
        raise RuntimeError(
            f"No x86_64 package archive found for {source} in {index_url}"
        )

    def version_key(value: str):
        # MSYS2 package versions contain numeric components and separators.
        return tuple(
            (1, int(part)) if part.isdigit() else (0, part.casefold())
            for part in re.findall(r"[0-9]+|[^0-9]+", value)
        )

    version, name = max(candidates, key=lambda item: version_key(item[0]))
    asset = ReleaseAsset(
        version=version,
        name=name,
        url=urllib.parse.urljoin(index_url, name),
    )
    _write_cache(cache, asset)
    return asset


def resolve_package(package: Package, cache_dir: Path | None = None) -> ReleaseAsset:
    if package.source_type == "github_release":
        return resolve_github_release(package, cache_dir)
    if package.source_type == "direct":
        from urllib.parse import urlparse
        name = urlparse(package.source).path.rsplit("/", 1)[-1] or package.name
        return ReleaseAsset(version="latest", name=name, url=package.source)
    if package.source_type == "gitlab_release":
        return resolve_gitlab_release(package, cache_dir)
    if package.source_type == "msys2_package":
        return resolve_msys2_package(package, cache_dir)
    raise ValueError(f"Unsupported source_type: {package.source_type}")


def resolve_gitlab_release(package: Package, cache_dir: Path | None = None) -> ReleaseAsset:
    """Resolve an asset from a public GitLab release.

    source format: namespace/project@tag
    """
    source = package.source.strip("/")
    if "@" not in source:
        raise ValueError(
            f"GitLab release source for {package.name} must be namespace/project@tag"
        )
    project, tag = source.rsplit("@", 1)
    encoded_project = urllib.parse.quote(project, safe="")
    api_url = (
        f"https://gitlab.com/api/v4/projects/{encoded_project}/releases/"
        f"{urllib.parse.quote(tag, safe='')}"
    )
    with _request(api_url, {"Accept": "application/json"}) as response:
        release = json.loads(response.read().decode("utf-8"))
    links = release.get("assets", {}).get("links", [])
    pattern = re.compile(package.asset_pattern, re.IGNORECASE)
    matches = [
        link for link in links
        if pattern.search(str(link.get("name", "")))
        or pattern.search(str(link.get("url", "")).rsplit("/", 1)[-1])
    ]
    if not matches:
        available = ", ".join(str(link.get("name", "")) for link in links)
        raise RuntimeError(
            f"No GitLab release asset matched /{package.asset_pattern}/ for "
            f"{project}@{tag}. Available assets: {available or 'none'}"
        )
    asset = matches[0]
    url = str(asset.get("direct_asset_url") or asset.get("url") or "")
    if not url:
        raise RuntimeError(f"GitLab release asset has no download URL: {asset}")
    name = str(asset.get("name") or url.rsplit("/", 1)[-1])
    return ReleaseAsset(version=tag, name=name, url=url)
