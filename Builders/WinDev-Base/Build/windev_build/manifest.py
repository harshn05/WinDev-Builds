from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .models import ResolvedPackage


def write_manifest(
    base_root: Path,
    build_id: str,
    results: list[ResolvedPackage],
    source_root: Path,
    inventory_audit: dict[str, list[str]] | None = None,
    *,
    build_status: str = "completed",
) -> Path:
    manifest = {
        "schema_version": 1,
        "module": "WinDev-Base",
        "product": "WinDev-Base",
        "build_id": build_id,
        "build_status": build_status,
        "build_time_utc": datetime.now(timezone.utc).isoformat(),
        "update_policy": "latest",
        "source_root": str(source_root),
        "builder": "Python standard library",
        "tools_inventory_audit": inventory_audit or {},
        "packages": [
            {
                "name": item.package.name,
                "status": item.status,
                "required": item.package.required,
                "version": item.version,
                "asset": item.asset_name,
                "url": item.url,
                "sha256": item.sha256,
                "error": item.error,
                "notes": item.package.notes,
            }
            for item in results
        ],
    }
    path = base_root / "Build-Manifest.json"
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
