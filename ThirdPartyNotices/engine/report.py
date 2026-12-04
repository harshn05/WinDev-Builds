"""Deterministic JSON and Markdown reports for component inventories.

The report layer presents discovery evidence without interpreting license
metadata. Original legal-file bytes are collected separately by
``license_discovery.collect_legal_files``.
"""
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import re
from datetime import datetime
from urllib.parse import urlparse
from typing import Iterable, Any

from .models import ComponentInventory, ComponentRecord


def _component_key(component: ComponentRecord) -> tuple[str, str, str, str]:
    return (
        component.component_type.casefold(),
        component.name.casefold(),
        (component.version or "").casefold(),
        component.component_id,
    )


def _markdown(value: Any) -> str:
    """Escape untrusted metadata for safe, single-line Markdown presentation."""
    if value is None:
        return "Not recorded"
    text = str(value)
    text = text.replace("\\", "\\\\")
    text = text.replace("`", "\\`").replace("|", "\\|")
    text = text.replace("[", "\\[").replace("]", "\\]")
    return re.sub(r"[\r\n\t]+", " ", text)


def _legal_file_rows(records: Iterable[Any] | None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for record in records or ():
        if hasattr(record, "to_dict"):
            row = record.to_dict()
        elif isinstance(record, dict):
            row = dict(record)
        else:
            raise TypeError("collected legal-file records must be mappings or expose to_dict()")
        required = {"source_path", "kind", "sha256", "collected_path"}
        if not required.issubset(row):
            raise ValueError("collected legal-file record is missing required fields")
        rows.append(row)
    return sorted(rows, key=lambda row: (
        str(row["source_path"]).casefold(),
        str(row["kind"]).casefold(),
        str(row["sha256"]),
    ))


def _stdlib_schema_validate(instance: Any, schema: dict[str, Any], root: dict[str, Any], path: str = "$ ") -> None:
    """Validate the JSON Schema keyword subset used by the checked-in schema.

    This keeps the embedded WinDev-Base builder standard-library-only while
    allowing jsonschema to provide full Draft 2020-12 validation when present.
    """
    if "$ref" in schema:
        reference = schema["$ref"]
        if not isinstance(reference, str) or not reference.startswith("#/"):
            raise ValueError(f"unsupported schema reference at {path}: {reference!r}")
        target: Any = root
        for part in reference[2:].split("/"):
            target = target[part.replace("~1", "/").replace("~0", "~")]
        _stdlib_schema_validate(instance, target, root, path)
        return

    expected = schema.get("type")
    if expected is not None:
        expected_types = expected if isinstance(expected, list) else [expected]
        checks = {
            "object": lambda v: isinstance(v, dict),
            "array": lambda v: isinstance(v, list),
            "string": lambda v: isinstance(v, str),
            "boolean": lambda v: isinstance(v, bool),
            "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
            "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
            "null": lambda v: v is None,
        }
        if not any(checks[name](instance) for name in expected_types):
            raise ValueError(f"{path} must have JSON type {expected_types}")

    if "const" in schema and instance != schema["const"]:
        raise ValueError(f"{path} must equal {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        raise ValueError(f"{path} must be one of {schema['enum']!r}")
    if isinstance(instance, str):
        if len(instance) < schema.get("minLength", 0):
            raise ValueError(f"{path} is shorter than minLength")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            raise ValueError(f"{path} does not match required pattern")
        if schema.get("format") == "date-time":
            try:
                datetime.fromisoformat(instance.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(f"{path} is not a date-time") from exc
        if schema.get("format") == "uri":
            parsed = urlparse(instance)
            if not parsed.scheme:
                raise ValueError(f"{path} is not an absolute URI")

    if isinstance(instance, dict):
        missing = [key for key in schema.get("required", []) if key not in instance]
        if missing:
            raise ValueError(f"{path} is missing required properties: {missing}")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            extras = set(instance) - set(properties)
            if extras:
                raise ValueError(f"{path} contains additional properties: {sorted(extras)}")
        for key, value in instance.items():
            if key in properties:
                _stdlib_schema_validate(value, properties[key], root, f"{path}.{key}")

    if isinstance(instance, list):
        item_schema = schema.get("items")
        if item_schema is not None:
            for index, value in enumerate(instance):
                _stdlib_schema_validate(value, item_schema, root, f"{path}[{index}]")
        if schema.get("uniqueItems") and len(instance) != len(set(instance)):
            raise ValueError(f"{path} items must be unique")

    if "anyOf" in schema:
        errors = []
        for option in schema["anyOf"]:
            try:
                _stdlib_schema_validate(instance, option, root, path)
                break
            except (ValueError, KeyError, TypeError) as exc:
                errors.append(exc)
        else:
            raise ValueError(f"{path} does not match any allowed schema")
    if "not" in schema:
        try:
            _stdlib_schema_validate(instance, schema["not"], root, path)
        except (ValueError, KeyError, TypeError):
            pass
        else:
            raise ValueError(f"{path} matches a forbidden schema")


def validate_inventory_schema(
    inventory: ComponentInventory,
    schema_path: Path | None = None,
) -> None:
    """Validate serialized inventory against the checked-in JSON Schema.

    ``jsonschema`` is an explicit validation dependency. It is imported lazily
    so model/discovery use remains standard-library-only.
    """
    path = Path(schema_path) if schema_path is not None else (
        Path(__file__).resolve().parents[1] / "schemas" / "component-inventory.schema.json"
    )
    with path.open("r", encoding="utf-8") as stream:
        schema = json.load(stream)
    try:
        import jsonschema
    except ImportError:
        _stdlib_schema_validate(inventory.to_dict(), schema, schema)
    else:
        jsonschema.Draft202012Validator.check_schema(schema)
        jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker()).validate(
            inventory.to_dict()
        )


def render_inventory_markdown(
    inventory: ComponentInventory,
    collected_legal_files: Iterable[Any] | None = None,
) -> str:
    """Render a deterministic human-readable report; never infer license meaning."""
    components = sorted(inventory.components, key=_component_key)
    legal_rows = _legal_file_rows(collected_legal_files)
    lines = [
        f"# Third-Party Notices: {_markdown(inventory.module)}",
        "",
        f"- **Build ID:** {_markdown(inventory.build_id)}",
        f"- **Build mode:** {_markdown(inventory.build_mode)}",
        f"- **Generated (UTC):** {_markdown(inventory.generated_at_utc)}",
        f"- **Inventory source:** {_markdown(inventory.inventory_source)}",
        f"- **Component count:** {len(components)}",
        "",
        "## Component summary",
        "",
    ]
    if not components:
        lines.extend(["No components were recorded in this inventory.", ""])
    else:
        grouped: dict[str, list[ComponentRecord]] = {}
        for component in components:
            grouped.setdefault(component.component_type, []).append(component)
        for component_type in sorted(grouped, key=str.casefold):
            lines.extend([f"### {_markdown(component_type)}", ""])
            for component in grouped[component_type]:
                lines.extend([
                    f"#### {_markdown(component.name)}",
                    "",
                    f"- **Version:** {_markdown(component.version)}",
                    f"- **Component ID:** `{_markdown(component.component_id)}`",
                    f"- **Source type:** {_markdown(component.source.type)}",
                    f"- **Source URL:** {_markdown(component.source.url)}",
                    f"- **License status:** {_markdown(component.license.status)}",
                    f"- **License expression (metadata):** {_markdown(component.license.expression)}",
                    f"- **Discovery confidence:** {_markdown(component.discovery.confidence)}",
                    f"- **Discovery method:** {_markdown(component.discovery.method)}",
                    f"- **Review required:** {'Yes' if component.review_required else 'No'}",
                    "- **License files:**",
                ])
                if component.license.files:
                    lines.extend(f"  - `{_markdown(path)}`" for path in sorted(component.license.files, key=str.casefold))
                else:
                    lines.append("  - None recorded")
                lines.append("- **Notice files:**")
                if component.notices:
                    lines.extend(f"  - `{_markdown(path)}`" for path in sorted(component.notices, key=str.casefold))
                else:
                    lines.append("  - None recorded")
                lines.append("- **Discovery evidence:**")
                if component.discovery.evidence:
                    lines.extend(f"  - `{_markdown(path)}`" for path in sorted(component.discovery.evidence, key=str.casefold))
                else:
                    lines.append("  - None recorded")
                lines.append("")

    review = [item for item in components if item.review_required]
    unknown = [item for item in components if item.license.status == "unknown"]
    lines.extend(["## Review summary", ""])
    lines.append(f"- **Components requiring review:** {len(review)}")
    lines.append(f"- **Components with unknown license status:** {len(unknown)}")
    if review:
        lines.extend(["", "### Review-required components", ""])
        lines.extend(
            f"- {_markdown(item.name)} ({_markdown(item.version)})"
            for item in review
        )
    if unknown:
        lines.extend(["", "### Unknown license information", ""])
        lines.extend(
            f"- {_markdown(item.name)} ({_markdown(item.version)})"
            for item in unknown
        )

    lines.extend(["", "## Collected legal files", ""])
    if legal_rows:
        for row in legal_rows:
            lines.append(
                f"- `{_markdown(row['source_path'])}` → "
                f"`{_markdown(row['collected_path'])}` "
                f"({_markdown(row['kind'])}, SHA-256 `{_markdown(row['sha256'])}`)"
            )
    else:
        lines.append("No collected legal-file records were supplied.")
    lines.extend([
        "",
        "---",
        "",
        "This report records component discovery evidence and license-related metadata. "
        "It is not a legal opinion or a determination of license obligations or legal compliance.",
        "",
        "Original license, notice, and other legal-file contents are preserved separately; "
        "this report does not reproduce or rewrite those files.",
        "",
    ])
    return "\n".join(lines)


def write_inventory_reports(
    inventory: ComponentInventory,
    output_dir: Path,
    collected_legal_files: Iterable[Any] | None = None,
    schema_path: Path | None = None,
) -> tuple[Path, Path]:
    """Validate and write the JSON inventory and Markdown report."""
    validate_inventory_schema(inventory, schema_path)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    json_path = output / "component-inventory.json"
    markdown_path = output / "THIRD-PARTY-NOTICES.md"

    # Canonicalize report ordering without mutating the caller's immutable model.
    ordered = replace(inventory, components=tuple(sorted(inventory.components, key=_component_key)))
    json_text = json.dumps(ordered.to_dict(), indent=2, ensure_ascii=False) + "\n"
    markdown_text = render_inventory_markdown(ordered, collected_legal_files)
    json_path.write_text(json_text, encoding="utf-8", newline="\n")
    markdown_path.write_text(markdown_text, encoding="utf-8", newline="\n")
    return json_path, markdown_path
