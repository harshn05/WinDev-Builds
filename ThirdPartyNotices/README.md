# WinDev Third-Party Notices Foundation

**P4.5.1 overlay baseline:** `d097d17684f63120e7f7cffeb0a52678efaf33fb`  
**Repository:** https://github.com/harshn05/WinDev-Builds  
**Scope:** Cumulative P4.1 foundation through P4.4 report generation, plus P4.5.1 WinDev-Base builder integration.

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

Use `write_inventory_reports(inventory, output_dir, collected_legal_files=...)` after legal-file collection. The function validates the inventory against `schemas/component-inventory.schema.json` before writing either report. It uses `jsonschema` when installed and otherwise uses a standard-library validator for the keywords used by the checked-in schema, keeping the embedded WinDev-Base builder dependency-free.

## Limitations

This phase does not inspect every file within the .NET SDK archive or extract per-assembly licensing information. It does not interpret free-form license URLs/text or declare legal compliance. Package and SDK metadata are evidence for review, not legal conclusions.

## Tests

From repository root:

```cmd
python -m unittest discover -s ThirdPartyNotices\tests -v
```

The report generator validates against the checked-in schema using `jsonschema` when available, with a standard-library fallback for the embedded builder runtime.

No builder lifecycle or Packager integration is changed in P4.4.


## P4.5.1 WinDev-Base builder integration

The WinDev-Base builder generates third-party notices in the unpublished candidate payload after successful package installation, validation, and manifest creation, and before atomic publication. The Base adapter consumes the candidate payload, the generated build manifest, and `packages.toml` package metadata. Legal files are collected byte-for-byte under `WinDev-Base/ThirdPartyNotices/`; the component inventory and Markdown report are written alongside them.

The inventory reuses the build's existing ID and records `minimal` or `full` from the actual build mode. Required package failures skip notice generation and prevent publication as before. If notice generation itself fails, the candidate is not published. The final manifest is marked completed only after notice generation succeeds. The source `WinDev-Base` tree is never modified.

The builder's embedded CPython runtime is standard-library-only. Report schema validation therefore uses `jsonschema` when installed and a standard-library fallback implementing the keyword subset used by the checked-in inventory schema when it is not available.

P4.5.1 changes only the WinDev-Base builder. Other module builders and Packager aggregation remain out of scope.
