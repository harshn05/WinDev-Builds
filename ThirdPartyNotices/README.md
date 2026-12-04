# WinDev Third-Party Notices Foundation

**P4.4 overlay baseline:** `cd36c22772028005367f4891f109c903a9abfc05`  
**Repository:** https://github.com/harshn05/WinDev-Builds  
**Scope:** P4.1 foundation, P4.2 license discovery, P4.3.1 through P4.3.5 module adapters, and P4.4 report generation.

This overlay is repository-relative and should be extracted at the repository root.

## Implemented adapters

- `adapters/base.py`: installed builder-managed Base packages, verified against staged destinations.
- `adapters/msys2.py`: staged pacman local database, cross-checked against manifest, with exact file ownership.
- `adapters/python.py`: staged WinPython runtime and `.dist-info` / `.egg-info` distributions.
- `adapters/toolchains.py`: MinGW and MSVC in both modes, LLVM/Clang in Full mode.
- `adapters/dotnet.py`: staged .NET SDK, shared frameworks, SDK-provided packs and Full-mode NuGet packages.

## P4.3.5 WinDev-DotNet adapter

The adapter validates `Build-Manifest.json` and `NuGet/PackageInventory.json` independently. It checks the SDK version and build mode across the two files, then verifies the corresponding staged SDK/runtime/packs/package payload.

Minimal mode inventories the SDK and staged shared frameworks, but does not invent NuGet packages because the builder intentionally leaves `NuGet/Packages` empty. Full mode additionally inventories each package listed in `PackageInventory.json`, verifies its package folder and `.nuspec` identity, and inspects NuGet license metadata. `<license type="expression">` values remain unverified metadata claims (`needs-review`); `<license type="file">` paths must be safe and exist within that package root. Candidate license files are attributed only within the exact package directory, shared framework directory or SDK pack directory.

The SDK-level `LICENSE.txt` and `ThirdPartyNotices.txt` remain attached to the SDK record. They are not assigned indiscriminately to every NuGet package. The project repository recorded in the manifest is build context, not an included runtime component, so it is not added to the shipped component inventory.


## P4.4 report generation

`engine/report.py` generates two deterministic outputs from a `ComponentInventory`:

- `component-inventory.json`: machine-readable inventory matching the checked-in schema.
- `THIRD-PARTY-NOTICES.md`: human-readable component summary, discovery evidence, license metadata, review flags and collected legal-file references.

Components are ordered by type, name, version and stable component ID in both outputs. Markdown-sensitive metadata is escaped. Components with unknown license information remain in the report and are called out for review. The report does not interpret license expressions or reproduce legal-file contents.

Use `write_inventory_reports(inventory, output_dir, collected_legal_files=...)` after legal-file collection. The function validates the inventory against `schemas/component-inventory.schema.json` before writing either report. JSON Schema validation requires the `jsonschema` Python package; it is imported only when report generation is invoked. The existing models and discovery engine remain standard-library-only.

## Limitations

This phase does not inspect every file within the .NET SDK archive or extract per-assembly licensing information. It does not interpret free-form license URLs/text or declare legal compliance. Package and SDK metadata are evidence for review, not legal conclusions.

## Tests

From repository root:

```cmd
python -m unittest discover -s ThirdPartyNotices\tests -v
```

Schema validation dependency (if not already available):

```cmd
python -m pip install jsonschema
```

Check the schema itself:

```cmd
python -c "import json, jsonschema; s=json.load(open('ThirdPartyNotices/schemas/component-inventory.schema.json', encoding='utf-8')); jsonschema.Draft202012Validator.check_schema(s); print('Schema OK')"
```

No builder lifecycle or Packager integration is changed in P4.4.
