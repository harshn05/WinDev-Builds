# WinDev Third-Party Notices Foundation

**Overlay baseline:** `ff5ce5503f977197712038e2b5761c9d79c8e088`  
**Repository:** https://github.com/harshn05/WinDev-Builds  
**Scope:** Cumulative P4.1 foundation, P4.2 license discovery, P4.3.1 Base, P4.3.2 MSYS2, P4.3.3 Python and P4.3.4 ToolChains adapter.

This overlay is repository-relative and should be extracted at the repository root.

## Implemented adapters

- `adapters/base.py`: installed builder-managed Base packages, verified against staged destinations.
- `adapters/msys2.py`: staged pacman local database, cross-checked against manifest, with exact file ownership.
- `adapters/python.py`: staged WinPython runtime and `.dist-info` / `.egg-info` distributions.
- `adapters/toolchains.py`: MinGW and MSVC in both modes, LLVM/Clang in Full mode.

## ToolChains adapter scope

The adapter uses `Build-Manifest.json` identity/version/source information and independently verifies staged payload roots and identifying files:

- MinGW: `mingw64/` with compiler/version anchors.
- MSVC: `msvc/` with toolset/setup anchors.
- LLVM/Clang: `clang/`, required only in Full mode.

It associates candidate legal files only from within each component's own payload root. The module-level `accept_license_for_msvc.txt` is preserved as an informational notice, not a license acceptance record and not proof of consent. No license expression is inferred.

## Limitations

This phase discovers only the three explicit ToolChains payloads. It does not enumerate every file-level dependency bundled within the toolchain trees, nor extract vendor-provided license metadata from compiler binaries, headers or arbitrary subdirectories beyond candidate legal filenames. Microsoft SDK / MSVC terms still require separate legal review. The builder's interactive or explicit opt-in process is not interpreted as a legal conclusion by the adapter.

## Tests

From repository root:

```cmd
python -m unittest discover -s ThirdPartyNotices\tests -v
```

Schema validation:

```cmd
python -c "import json, jsonschema; s=json.load(open('ThirdPartyNotices/schemas/component-inventory.schema.json', encoding='utf-8')); jsonschema.Draft202012Validator.check_schema(s); print('Schema OK')"
```

No builder lifecycle, other module adapters, or Packager integration is changed in P4.3.4.
