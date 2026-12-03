from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def write_manifest(
    module: Path,
    build_id: str,
    sources: dict,
    validation: dict,
    *,
    accept_msvc_license: bool = False,
    build_mode: str = "minimal",
) -> Path:
    manifest = {
        "schema_version": 1,
        "module": "WinDev-ToolChains",
        "product": "WinDev-ToolChains",
        "build_id": build_id,
        "build_status": "completed",
        "build_mode": build_mode,
        "build_time_utc": datetime.now(timezone.utc).isoformat(),
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "sources": sources,
        "validation": validation,
        "license_notice": {
            "file": "accept_license_for_msvc.txt",
            "purpose": "Informational notice to users about the Visual Studio/MSVC license.",
            "interpreted_as_acceptance": False,
            "acceptance_mode": (
                "explicit_cli_opt_in" if accept_msvc_license else "interactive_upstream_prompt"
            ),
            "explicit_cli_opt_in_used": bool(accept_msvc_license),
            "upstream_accept_license_flag_passed": bool(accept_msvc_license),
            "builder_auto_accepts_by_default": False,
        },
        "builder": "Python standard library",
    }
    destination = module / "Build-Manifest.json"
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(destination)
    return destination
