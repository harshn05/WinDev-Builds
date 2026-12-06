# MSYS2 Utilities

This directory contains selected command-line utilities collected from the MSYS2 project.

## Historical Background: Manual Collection

In the early days of WinDev-Base, these utilities were collected and integrated manually. Before the WinDev-Base Builder existed, maintaining this collection involved installing MSYS2 separately, identifying the required utilities, and copying their executables and supporting DLLs into the WinDev-Base directory.

The original manual workflow was:

1. Install MSYS2 and the required utility packages, including those listed in the `copyutils` script.
2. Open the MSYS2 UCRT64 terminal and navigate to this directory.
3. Run one of the collection scripts:
   - `copyutils.sh`: A faster approach based on an explicitly maintained list of files. It could require updates as the collection changed.
   - `collect_msys2_tools.sh`: A slower but more comprehensive approach to identifying and collecting the required files.

These instructions are retained as a historical record of how the collection was originally maintained. They document the manual process that preceded the automated WinDev build infrastructure.

## Current Maintenance

MSYS2 utility collection is now handled by the WinDev-Base Builder. It resolves selected official MSYS2 binary packages, extracts the configured files, and stages them into this directory.

The current automated workflow does not require installing a complete MSYS2 environment or running `pacman`.

See [WinDev-Base Builder](../../../Builders/WinDev-Base/Build/README.md) for the current implementation and build instructions.
