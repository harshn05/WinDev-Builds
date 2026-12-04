"""Normalized data models for WinDev third-party component inventories.

This module intentionally uses only the Python standard library.  It models
inventory facts and evidence; it does not infer or assign software licenses.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import re
from typing import Any

SCHEMA_VERSION = 1
MODULE_NAMES = {
    "WinDev-Base",
    "WinDev-MSYS2",
    "WinDev-Python",
    "WinDev-ToolChains",
    "WinDev-DotNet",
}
DISCOVERY_CONFIDENCE = {"verified", "probable", "unknown"}
LICENSE_STATUS = {"verified", "needs-review", "unknown"}


def _required_text(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def normalize_relative_path(value: str) -> str:
    """Validate and normalize a payload-relative POSIX path."""
    path = _required_text(value, "path").replace("\\", "/")
    if path.startswith("/") or re.match(r"^[A-Za-z]:", path):
        raise ValueError(f"path must be relative to the module payload: {value!r}")
    parts = path.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"path contains an unsafe or empty segment: {value!r}")
    return "/".join(parts)


def make_component_id(module: str, name: str, version: str | None) -> str:
    """Return a stable ID derived from module, name and version."""
    module = _required_text(module, "module")
    name = _required_text(name, "name")
    version_text = (version or "unknown").strip() or "unknown"
    identity = "\0".join((module.casefold(), name.casefold(), version_text.casefold()))
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-") or "component"
    module_slug = re.sub(r"[^a-z0-9]+", "-", module.casefold()).strip("-")
    return f"{module_slug}-{slug}-{digest}"


@dataclass(frozen=True)
class Source:
    type: str | None = None
    url: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {"type": self.type, "url": self.url}


@dataclass(frozen=True)
class Discovery:
    method: str
    confidence: str
    evidence: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _required_text(self.method, "discovery.method")
        if self.confidence not in DISCOVERY_CONFIDENCE:
            raise ValueError(f"unsupported discovery confidence: {self.confidence}")
        object.__setattr__(self, "evidence", tuple(
            normalize_relative_path(path) for path in self.evidence
        ))

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "confidence": self.confidence,
            "evidence": list(self.evidence),
        }


@dataclass(frozen=True)
class License:
    status: str = "unknown"
    expression: str | None = None
    files: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.status not in LICENSE_STATUS:
            raise ValueError(f"unsupported license status: {self.status}")
        if self.expression is not None:
            _required_text(self.expression, "license.expression")
        object.__setattr__(self, "files", tuple(
            normalize_relative_path(path) for path in self.files
        ))

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "expression": self.expression,
            "files": list(self.files),
        }


@dataclass(frozen=True)
class ComponentRecord:
    component_id: str
    name: str
    version: str | None
    component_type: str
    module: str
    source: Source = field(default_factory=Source)
    discovery: Discovery = field(
        default_factory=lambda: Discovery("unknown", "unknown", ())
    )
    license: License = field(default_factory=License)
    notices: tuple[str, ...] = ()
    review_required: bool = True

    def __post_init__(self) -> None:
        _required_text(self.component_id, "component_id")
        _required_text(self.name, "name")
        _required_text(self.component_type, "component_type")
        if self.module not in MODULE_NAMES:
            raise ValueError(f"unsupported WinDev module: {self.module}")
        if self.version is not None and not isinstance(self.version, str):
            raise ValueError("version must be a string or null")
        if not isinstance(self.review_required, bool):
            raise ValueError("review_required must be a boolean")
        object.__setattr__(self, "notices", tuple(
            normalize_relative_path(path) for path in self.notices
        ))

    @classmethod
    def create(
        cls,
        *,
        name: str,
        version: str | None,
        component_type: str,
        module: str,
        source: Source | None = None,
        discovery: Discovery | None = None,
        license: License | None = None,
        notices: tuple[str, ...] = (),
        review_required: bool = True,
    ) -> "ComponentRecord":
        return cls(
            component_id=make_component_id(module, name, version),
            name=name,
            version=version,
            component_type=component_type,
            module=module,
            source=source or Source(),
            discovery=discovery or Discovery("unknown", "unknown"),
            license=license or License(),
            notices=notices,
            review_required=review_required,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "name": self.name,
            "version": self.version,
            "component_type": self.component_type,
            "module": self.module,
            "source": self.source.to_dict(),
            "discovery": self.discovery.to_dict(),
            "license": self.license.to_dict(),
            "notices": list(self.notices),
            "review_required": self.review_required,
        }


@dataclass(frozen=True)
class ComponentInventory:
    module: str
    build_id: str
    build_mode: str
    generated_at_utc: str
    components: tuple[ComponentRecord, ...]
    inventory_source: str = "staged-payload"
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f"unsupported inventory schema version: {self.schema_version}")
        if self.module not in MODULE_NAMES:
            raise ValueError(f"unsupported WinDev module: {self.module}")
        _required_text(self.build_id, "build_id")
        _required_text(self.build_mode, "build_mode")
        _required_text(self.generated_at_utc, "generated_at_utc")
        _required_text(self.inventory_source, "inventory_source")
        ids = [component.component_id for component in self.components]
        if len(ids) != len(set(ids)):
            raise ValueError("component_id values must be unique within an inventory")
        if any(component.module != self.module for component in self.components):
            raise ValueError("every component.module must match inventory.module")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "module": self.module,
            "build_id": self.build_id,
            "build_mode": self.build_mode,
            "generated_at_utc": self.generated_at_utc,
            "inventory_source": self.inventory_source,
            "components": [item.to_dict() for item in self.components],
        }

    def to_json(self) -> str:
        """Serialize deterministically; preserve component order supplied by adapter."""
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"
