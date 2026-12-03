from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def write_manifest(
    output_root: Path,
    build_id: str,
    installer_info: dict,
    packages: list[str],
    installed_inventory: str,
    *,
    build_settings: dict | None = None,
    build_mode: str = "full",
) -> Path:
    manifest = {
        "schema_version": 1,
        "module": "WinDev-MSYS2",
        "product": "WinDev-MSYS2",
        "build_id": build_id,
        "build_status": "completed",
        "build_time_utc": datetime.now(timezone.utc).isoformat(),
        "update_policy": "pinned-installer-plus-current-pacman-repositories",
        "build_mode": build_mode,
        "installer": installer_info,
        "build_settings": build_settings or {},
        "requested_packages": packages,
        "installed_packages": [line for line in installed_inventory.splitlines() if line.strip()],
        "builder": "Python standard library",
    }
    path = output_root / "Build-Manifest.json"
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)
    return path
