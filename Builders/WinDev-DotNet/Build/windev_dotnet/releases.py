from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlsplit


class ReleaseError(RuntimeError):
    pass


@dataclass(frozen=True)
class SdkAsset:
    channel: str
    version: str
    url: str
    sha512: str
    file_name: str
    release_date: str
    release_metadata_url: str


def fetch_json(url: str, timeout: int = 45) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "WinDev-DotNet-Builder/1.0", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ReleaseError(f"Could not retrieve release metadata from {url}: {exc}") from exc

    try:
        data = json.loads(payload.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReleaseError(f"Invalid JSON returned by {url}: {exc}") from exc
    if not isinstance(data, dict):
        raise ReleaseError(f"Unexpected JSON structure at {url}")
    return data


def _is_stable_version(value: str) -> bool:
    return bool(re.fullmatch(r"\d+\.\d+\.\d+(?:\.\d+)?", value.strip()))


def select_sdk_asset(channel: str, release_index: dict[str, Any], releases: dict[str, Any], architecture: str = "win-x64", release_metadata_url: str = "") -> SdkAsset:
    entries = release_index.get("releases-index")
    if not isinstance(entries, list):
        raise ReleaseError("The .NET release index does not contain a releases-index array.")

    channel_entry = next((item for item in entries if item.get("channel-version") == channel), None)
    if not channel_entry:
        raise ReleaseError(f".NET release channel {channel!r} was not found in the official release index.")

    # Prefer `latest-sdk` from the official release index. It is the channel's
    # authoritative pointer and avoids selecting an older SDK if a channel's
    # detailed releases feed is temporarily behind the index. The selected
    # entry must still exist in the detailed feed and have a stable version.
    release_items = releases.get("releases")
    if not isinstance(release_items, list):
        raise ReleaseError("The channel release metadata does not contain a releases array.")

    sdk_records: list[tuple[str, dict[str, Any], str]] = []
    for release in release_items:
        release_version = str(release.get("release-version", ""))
        release_date = str(release.get("release-date", ""))
        if "-" in release_version:
            continue
        for sdk in release.get("sdks", []) or []:
            version = str(sdk.get("version", ""))
            if _is_stable_version(version):
                sdk_records.append((version, sdk, release_date))

    if not sdk_records:
        raise ReleaseError(f"No stable SDK records were found for .NET {channel}.")

    def version_key(item: tuple[str, dict[str, Any], str]) -> tuple[int, ...]:
        return tuple(int(part) for part in item[0].split("."))

    preferred_version = str(channel_entry.get("latest-sdk", "")).strip()
    if preferred_version and _is_stable_version(preferred_version):
        selected = next((item for item in sdk_records if item[0] == preferred_version), None)
        if selected is None:
            raise ReleaseError(
                f"The official release index identifies SDK {preferred_version} as the latest stable "
                f".NET {channel} SDK, but that SDK is missing from the channel release metadata."
            )
        version, sdk, release_date = selected
    else:
        version, sdk, release_date = max(sdk_records, key=version_key)
    # Microsoft release metadata deliberately uses an unversioned `name`
    # field for SDK archives (for example `dotnet-sdk-win-x64.zip`). The
    # version is encoded in the URL path. Some older/future metadata variants
    # may include the version in `name`, so accept either canonical form.
    def is_sdk_binary_zip(item: Any) -> bool:
        if not isinstance(item, dict) or item.get("rid") != architecture:
            return False
        url = str(item.get("url", "")).strip()
        if not url.startswith("https://"):
            return False
        metadata_name = str(item.get("name", "")).strip()
        url_name = PurePosixPath(urlsplit(url).path).name
        canonical = re.compile(
            rf"^dotnet-sdk-(?:[0-9]+(?:\.[0-9A-Za-z-]+)*-)?{re.escape(architecture)}\.zip$",
            re.IGNORECASE,
        )
        return bool(canonical.fullmatch(metadata_name) or canonical.fullmatch(url_name))

    files = sdk.get("files", [])
    asset = next((item for item in files if is_sdk_binary_zip(item)), None)
    if not asset:
        available = [
            str(item.get("name", ""))
            for item in files
            if isinstance(item, dict) and item.get("rid") == architecture
        ]
        raise ReleaseError(
            f"Could not find the official {architecture} SDK binary ZIP for SDK {version}. "
            f"Microsoft metadata lists these assets for {architecture}: {available or '(none)'}"
        )

    digest = str(asset.get("hash", "")).strip().lower()
    if not re.fullmatch(r"[0-9a-f]{128}", digest):
        raise ReleaseError(f"The official SHA-512 digest for the SDK {architecture} binary ZIP {version} is missing or malformed.")

    asset_url = str(asset["url"])
    file_name = PurePosixPath(urlsplit(asset_url).path).name or str(asset.get("name", ""))
    return SdkAsset(
        channel=channel,
        version=version,
        url=asset_url,
        sha512=digest,
        file_name=file_name,
        release_date=release_date,
        release_metadata_url=release_metadata_url,
    )


def discover_sdk(config: dict[str, Any], channel: str) -> SdkAsset:
    url = config["dotnet"]["release_index_url"]
    index = fetch_json(url)
    entries = index.get("releases-index", [])
    channel_entry = next((item for item in entries if item.get("channel-version") == channel), None)
    if not channel_entry:
        raise ReleaseError(f".NET channel {channel!r} is not listed at {url}")

    metadata_url = channel_entry.get("releases.json")
    if not isinstance(metadata_url, str) or not metadata_url.startswith("https://"):
        raise ReleaseError(f"Official release metadata URL missing for .NET {channel}.")
    releases = fetch_json(metadata_url)
    return select_sdk_asset(
        channel=channel,
        release_index=index,
        releases=releases,
        architecture=config["dotnet"]["architecture"],
        release_metadata_url=metadata_url,
    )
