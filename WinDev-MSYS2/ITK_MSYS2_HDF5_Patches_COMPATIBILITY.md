# ITK/HDF5 patch compatibility note

The detailed `ITK_MSYS2_HDF5_Patches_README.md` was originally prepared against MSYS2 UCRT64 ITK `5.4.6-2`. The same three patches remain required for MSYS2 UCRT64 ITK `5.4.8-1` as of 2026-11-30.

The patch commands and target files are unchanged:

1. `ITKTargets-release.cmake`: 2 replacements.
2. `ITKTargets.cmake`: 1 replacement on the `INTERFACE_LINK_LIBRARIES` line.
3. `Modules/ITKHDF5.cmake`: 1 replacement.

The WinDev-MSYS2 Builder applies these changes automatically after package installation. Its patcher is version-agnostic: it identifies the installed ITK package version for the build manifest, then validates the exact file signatures and replacement counts. It refuses to publish the runtime if an upstream package changes those signatures unexpectedly.

This note records the current compatibility status; it does not claim that every future ITK release will retain the same metadata layout.
