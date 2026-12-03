# WinDev-Base build lifecycle integration: phase 1

This patch integrates the shared lifecycle helper into the WinDev-Base builder.
It does not yet modify the other four builders or `Deploy.PS1`.

## Behaviour

- A non-blocking per-module lock is acquired under `Build-Output/Locks/`.
- A unique UTC build ID is generated.
- Work happens under `Build-Output/Staging/.WinDev-Base-<build-id>.building/`.
- `Build-Status.json` is written atomically into the candidate and a history record is maintained under `Build-Output/Build-Status/`.
- The original `WinDev-Base` source tree remains untouched.
- Required package failures return exit code 10, record `failed`, and do not publish a staging build.
- Keyboard interruption records `cancelled` and cleans the incomplete candidate.
- Successful validation writes a manifest with `build_status: completed`, then atomically renames the candidate to `Staging/WinDev-Base-<build-id>/`.
- The published folder contains `Build-Status.json` alongside the `WinDev-Base/` module directory.

## Changed files

- `Builders/WinDev-Base/Build/windev_build/build_state.py` (new)
- `Builders/WinDev-Base/Build/windev_build/cli.py`
- `Builders/WinDev-Base/Build/windev_build/manifest.py`
- `Builders/WinDev-Base/Build/tests/test_build_state.py` (new)
- `Builders/WinDev-Base/Build/tests/test_build_lifecycle.py` (new)

## Tests

Run from `Builders\WinDev-Base\Build` in CMD:

```bat
python -m unittest discover -s tests -v
```

The lifecycle integration tests use temporary directories and mocked package operations. They do not download packages or alter the real runtime module.

## Remaining work

1. Apply the same status schema and staging lifecycle to MSYS2, Python, ToolChains and DotNet.
2. Harden `Deploy.PS1` to accept only completed, identity-matching and validated builds, with fallback to the next valid build.
3. Add deployment tests for missing status, failed/building status, mismatched build IDs, invalid manifests, fallback and no mutation when any required module is invalid.
4. Make ISO packaging consume the same selected validated staging outputs.

Until deployment selection is updated, do not assume `Deploy.PS1` enforces the new status contract. The new staging directory structure is safe from the old timestamp-prefix discovery only if deployment ignores hidden `.WinDev-Base-<build-id>.building` candidate directories; the completed directory still needs status validation in the next phase.
