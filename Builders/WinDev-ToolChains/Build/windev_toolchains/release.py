from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ReleaseAsset:
    component: str
    version: str
    tag: str
    release_name: str
    release_url: str
    asset_name: str
    asset_url: str
    sha256: str
    size: int
    published_at: str


def _request_bytes(url: str, user_agent: str, accept: str = "*/*") -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": user_agent, "Accept": accept},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def _sha256_from_asset(asset: dict[str, Any], assets: list[dict[str, Any]], user_agent: str) -> str:
    digest = str(asset.get("digest") or "")
    if digest.lower().startswith("sha256:"):
        value = digest.split(":", 1)[1].lower()
        if re.fullmatch(r"[0-9a-f]{64}", value):
            return value

    # GitHub release assets sometimes publish a sidecar checksum even when
    # the release API does not expose the newer `digest` field.
    sidecar_names = (asset["name"] + ".sha256", asset["name"] + ".sha256sum")
    sidecar = next((item for item in assets if item.get("name") in sidecar_names), None)
    if sidecar:
        payload = _request_bytes(str(sidecar["browser_download_url"]), user_agent).decode(
            "utf-8", errors="replace"
        )
        match = re.search(r"\b([0-9a-fA-F]{64})\b", payload)
        if match:
            return match.group(1).lower()
    raise RuntimeError(
        f"No trustworthy SHA-256 was published for release asset {asset.get('name')}"
    )


def _latest_asset(
    *,
    component: str,
    api_url: str,
    asset_pattern: str,
    user_agent: str,
    accept: str,
) -> ReleaseAsset:
    payload = json.loads(_request_bytes(api_url, user_agent, accept).decode("utf-8"))
    if not isinstance(payload, list):
        raise RuntimeError(f"Unexpected GitHub release response for {component}")

    pattern = re.compile(asset_pattern, re.IGNORECASE)
    for release in payload:
        if release.get("draft") or release.get("prerelease"):
            continue
        assets = release.get("assets") or []
        matches = [
            asset for asset in assets
            if pattern.fullmatch(str(asset.get("name", "")))
        ]
        if not matches:
            continue
        # A release should have exactly one matching x64 asset. Refuse an
        # ambiguous release instead of guessing between different runtimes.
        if len(matches) != 1:
            names = ", ".join(str(item.get("name")) for item in matches)
            raise RuntimeError(f"Ambiguous {component} assets in {release.get('tag_name')}: {names}")
        asset = matches[0]
        match = pattern.fullmatch(str(asset["name"]))
        assert match is not None
        groups = match.groupdict()
        if component == "LLVM":
            version = groups["version"]
        elif component == "MinGW":
            version = f"GCC {groups['gcc']} / MinGW-w64 {groups['mingw']} ({groups['revision']})"
        else:
            version = str(release.get("tag_name") or "unknown")
        return ReleaseAsset(
            component=component,
            version=version,
            tag=str(release.get("tag_name") or ""),
            release_name=str(release.get("name") or release.get("tag_name") or ""),
            release_url=str(release.get("html_url") or ""),
            asset_name=str(asset["name"]),
            asset_url=str(asset["browser_download_url"]),
            sha256=_sha256_from_asset(asset, assets, user_agent),
            size=int(asset.get("size") or 0),
            published_at=str(release.get("published_at") or ""),
        )

    raise RuntimeError(f"No stable x64 {component} asset matched {asset_pattern}")


def discover_llvm(config: dict[str, Any]) -> ReleaseAsset:
    github = config["github"]
    return _latest_asset(component="LLVM", api_url=config["llvm"]["release_api_url"],
        asset_pattern=config["llvm"]["asset_pattern"], user_agent=github["user_agent"], accept=github["api_accept"])


def discover_mingw(config: dict[str, Any]) -> ReleaseAsset:
    github = config["github"]
    return _latest_asset(component="MinGW", api_url=config["mingw"]["release_api_url"],
        asset_pattern=config["mingw"]["asset_pattern"], user_agent=github["user_agent"], accept=github["api_accept"])


def discover_toolchains(config: dict[str, Any]) -> tuple[ReleaseAsset, ReleaseAsset]:
    return discover_llvm(config), discover_mingw(config)
