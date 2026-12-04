# WinDev Third-Party Notices Foundation

**Overlay baseline:** `cedbce37257f825a4219fd5070426cfae44bbc0c`  
**Repository:** https://github.com/harshn05/WinDev-Builds  
**Scope:** P4.1 common models/schema and P4.2 license-file discovery/collection only.

This is a repository-relative overlay intended to be extracted at the repository root. It does not modify any builder, module adapter, Packager, or build lifecycle.

## Contents

- `engine/models.py`: normalized inventory data models and deterministic serialization.
- `schemas/component-inventory.schema.json`: Draft 2020-12 inventory schema.
- `engine/license_discovery.py`: conservative filename-based discovery and byte-preserving collection of candidate legal files.
- `tests/`: unit tests for both foundation and discovery.

## P4.2 behavior

The discovery engine recognizes conventional `LICENSE`, `LICENCE`, `COPYING`, `UNLICENSE`, `NOTICE`, `COPYRIGHT`, `AUTHORS`, `ACKNOWLEDGMENTS`, `CREDITS`, and `PATENTS` filename variants, case-insensitively, including common suffixes such as `.txt`, `.md`, `.rst`, `-MIT`, and `.LESSER`.

It recursively scans a staged module payload in deterministic path order, does not follow symlinks, and ignores the generated `ThirdPartyNotices` directory on subsequent scans. It copies original bytes without text decoding or newline conversion. Byte-identical files of the same category are stored once using a SHA-256 content-addressed path, while every original source path remains in the returned records.

**Important limitations:** a matching filename is only a candidate signal. Discovery does not establish which component a file applies to, determine an SPDX identifier, interpret license terms, or assert legal compliance. It does not discover metadata-only licenses, embedded license text in source files, or every possible vendor-specific filename. No license is inferred.

## Test

From this directory:

```cmd
python -m unittest discover -s tests -v
```

The schema can be checked separately when `jsonschema` is installed:

```cmd
python -c "import json, jsonschema; s=json.load(open('schemas/component-inventory.schema.json', encoding='utf-8')); jsonschema.Draft202012Validator.check_schema(s); print('Schema OK')"
```

## Example API

```python
from pathlib import Path
from engine.license_discovery import collect_legal_files

records = collect_legal_files(
    module_root=Path(r"C:\\staging\\WinDev-Base"),
    output_root=Path(r"C:\\staging\\WinDev-Base\\ThirdPartyNotices"),
)
for record in records:
    print(record.to_dict())
```

The caller is responsible for associating discovered files with components and reviewing applicability.
