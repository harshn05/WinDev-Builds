# WinDev Third-Party Notices Foundation

**Overlay baseline:** `faade96158480e5d1f5ce2f861848481b6ec164e`  
**Repository:** https://github.com/harshn05/WinDev-Builds  
**Scope:** P4.1 common models/schema, P4.2 license-file discovery/collection, P4.3.1 WinDev-Base adapter, and P4.3.2 WinDev-MSYS2 adapter.

This is a repository-relative cumulative overlay intended to be extracted at the repository root. It does not yet modify any builder lifecycle, other module adapter, or the Packager.

## Contents

- `engine/models.py`: normalized inventory data models and deterministic serialization.
- `schemas/component-inventory.schema.json`: Draft 2020-12 inventory schema.
- `engine/license_discovery.py`: conservative filename-based discovery and byte-preserving collection of candidate legal files.
- `adapters/base.py`: WinDev-Base adapter for builder-managed packages.
- `adapters/msys2.py`: WinDev-MSYS2 adapter based on the staged pacman local database.
- `adapters/python.py`: WinDev-Python adapter based on staged WinPython runtime and distribution metadata.
- `tests/`: unit tests for the common foundation and all implemented adapters.

## P4.2 behavior

The discovery engine recognizes conventional `LICENSE`, `LICENCE`, `COPYING`, `UNLICENSE`, `NOTICE`, `COPYRIGHT`, `AUTHORS`, `ACKNOWLEDGMENTS`, `CREDITS`, and `PATENTS` filename variants, case-insensitively, including common suffixes such as `.txt`, `.md`, `.rst`, `-MIT`, and `.LESSER`.

It recursively scans a staged module payload in deterministic path order, does not follow symlinks, and ignores the generated `ThirdPartyNotices` directory on subsequent scans. It copies original bytes without text decoding or newline conversion. Byte-identical files of the same category are stored once using a SHA-256 content-addressed path, while every original source path remains in the returned records.

## P4.3.1 WinDev-Base adapter

`adapters.base.discover(module_root, manifest_path, build_context)` reads the staged `Build-Manifest.json` and uses package metadata from the Base builder's `packages.toml` (either supplied as `build_context["package_specs"]` or via `build_context["package_config_path"]`). It returns records only for manifest entries marked `Installed` whose configured destination exists inside the staged module payload.

The adapter uses the manifest's package name, version, and source URL, and records the existing payload destination as evidence. A candidate legal file is associated with a package only when it lies beneath that package's unique directory destination. Shared destinations and file-style destinations are deliberately not used to infer legal-file ownership. Associated files remain `needs-review`; packages without an attributable legal file remain `unknown`. No SPDX expression or legal conclusion is inferred.

**Known limitation:** this first adapter covers builder-managed packages represented in the Base build manifest and package configuration. It does not claim to inventory every pre-existing or manually maintained component in the Base payload. That broader coverage needs separate evidence and review before it can be asserted.

## P4.3.2 WinDev-MSYS2 adapter

`adapters.msys2.discover(module_root, manifest_path, build_context=None)` enumerates the staged `var/lib/pacman/local` database. Each local package record supplies the package name, installed version, upstream URL when present, and the `desc`/`files` evidence paths. The adapter cross-checks this complete staged package set against `installed_packages` in `Build-Manifest.json`; a mismatch is an error rather than a silently incomplete inventory. This includes installed dependencies, not just the explicit `requested_packages` targets.

Candidate legal files are associated with a component only when the package's own pacman `files` record lists that exact payload-relative file and no second package claims the same path. Directory proximity alone is not used. Pacman's `%LICENSE%` metadata is treated only as a review signal; it is not converted into an SPDX expression. Packages with a declaration or an attributable legal file are marked `needs-review`; packages without either remain `unknown`. No legal conclusion is inferred.

**Known limitations:** the adapter inventories package records present in the staged pacman local database. It does not discover untracked files, manually copied components outside pacman's database, or legal terms embedded in source files. These require separate discovery and review.

## P4.3.3 WinDev-Python adapter

`adapters.python.discover(module_root, manifest_path, build_context=None)` inventories the staged WinPython distribution and installed Python distributions. It requires a completed WinDev-Python manifest with `minimal` or `full` build mode, runtime metadata, and the staged interpreter (`python/python.exe`). It discovers packages from `.dist-info/METADATA`, `.egg-info/PKG-INFO`, and legacy single-file `.egg-info` records. Duplicate records with the same normalized project name and version are consolidated while retaining metadata evidence.

The manifest's `installed_packages` is treated as build-intent context only. Minimal builds intentionally list no additional pip packages even though WinPython ships preinstalled distributions; Full builds list requested top-level packages but not necessarily their transitive dependencies. The staged distribution metadata is therefore the source of truth for package presence, names, and versions. The WinPython runtime itself is represented as a separate component using manifest release metadata and the staged interpreter as evidence.

A package source URL is recorded only when its own `direct_url.json` supplies one. A declared `License-Expression` is retained as an unverified metadata claim and remains `needs-review`; the free-form `License` field is not interpreted as an SPDX expression. License files are associated only when declared by `License-File` or found inside that distribution's own metadata directory. Neighboring package files and generic license filenames elsewhere in site-packages are not attributed by proximity.

**Known limitations:** this adapter does not parse package `RECORD` files to map arbitrary installed files to a distribution, inspect licenses embedded in source files or wheels, infer PyPI project URLs, or determine whether metadata license declarations are legally complete or accurate. It does not claim that every Python component outside recognized distribution metadata has been found.

## Test

From the repository root:

```cmd
python -m unittest discover -s ThirdPartyNotices\tests -v
```

The schema can be checked separately when `jsonschema` is installed:

```cmd
python -c "import json, jsonschema; s=json.load(open('ThirdPartyNotices/schemas/component-inventory.schema.json', encoding='utf-8')); jsonschema.Draft202012Validator.check_schema(s); print('Schema OK')"
```

## Example API

```python
from pathlib import Path
from adapters.base import discover, load_package_specs

builder = Path("Builders/WinDev-Base/Build")
module = Path("Build-Output/Staging/<build-id>/WinDev-Base")
records = discover(
    module_root=module,
    manifest_path=module / "Build-Manifest.json",
    build_context={"package_config_path": builder / "config/packages.toml"},
)
for record in records:
    print(record.to_dict())
```
