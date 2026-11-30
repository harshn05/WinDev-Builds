# WinDev-MSYS2 Builder: Cleanup Safety Update

This update hardens the existing build lifecycle implementation.

## Changes

- Build and `clean` now share a cross-platform non-blocking OS file lock at `Build-Output\Locks\WinDev-MSYS2.lock`.
- A second build, or `clean` during a build, fails immediately instead of touching active files.
- Cleanup removes individual abandoned work directories rather than recursively deleting the entire `Work\MSYS2` tree.
- Work directories retained by `--keep-work` remain available after `clean`.
- Completed staging builds are never removed by cleanup.
- If publishing succeeds but writing the external `completed` status record fails, the validated published staging directory is preserved.
- The lock file itself is intentionally persistent. The OS lock is released when the process exits, including after an abnormal process termination.

## Apply

Extract the ZIP into the repository root and overwrite the matching files. It contains only the changed files:

```text
Builders/WinDev-MSYS2/README.md
Builders/WinDev-MSYS2/Build/windev_msys2/build_state.py
Builders/WinDev-MSYS2/Build/windev_msys2/cli.py
Builders/WinDev-MSYS2/Build/tests/test_builder.py
```

## Test

From the repository root:

```bat
python -m unittest discover -s Builders\WinDev-MSYS2\Build\tests -v
```

The tests exercise lock exclusion, cleanup preservation, abandoned-work removal, and published-stage safety. A real Windows build should still be run after applying the patch.
