# Frozen VS Code Extensions

This directory contains the frozen VS Code extension set maintained by the WinDev-Base Builder.

The extension list is maintained separately:

https://github.com/harshn05/my_vscode_extensions_list/blob/main/extensions.txt

## Refreshing the Frozen Extensions

Use the builder's explicit `freeze-vscode` command to refresh the frozen extensions:

```bat
Builders\WinDev-Base\Build\Build.cmd freeze-vscode
```

The command:

1. Reads extension identifiers from the maintained `extensions.txt` list.
2. Resolves compatible Windows x64 or universal versions from the Visual Studio Code Marketplace.
3. Downloads the corresponding VSIX packages.
4. Extracts and verifies each extension's identity and version.
5. Generates `extensions.lock.json`, recording extension versions, download information, and SHA-256 metadata.
6. Removes VSIX installer files and obsolete extension versions after a successful freeze.

If an extension fails during freezing, the command reports the failure and retains the staging files for investigation.

## Directory Contents

The frozen collection contains:

- **Extension directories:** Extracted extension payloads in VS Code's installed-extension layout.
- **`extensions.txt`:** A copy of the extension identifier list used for the freeze.
- **`extensions.lock.json`:** Metadata recording extension identifiers, versions, target platforms, and SHA-256 hashes.

## Normal Builder Behaviour

The Builder handles frozen extensions differently depending on the build mode.

### Minimal Builds

Minimal builds do not automatically freeze or refresh VS Code extensions.

If `extensions.lock.json` is present, the Builder installs and validates the frozen extension collection. If the lock file is absent, extension installation is skipped.

### Full Builds

When VS Code is selected in a full build:

- If `extensions.lock.json` is present, the Builder installs and validates the existing frozen collection without automatically resolving newer Marketplace versions.
- If the lock file is absent, the Builder automatically runs the freeze process using the maintained extension list.
- The generated lock file is then used to install and validate the extensions.

### Validation and Cleanup

When a lock file is available, the Builder validates the extracted extension directories against the recorded identifiers and versions.

It also supports migration from legacy VSIX-based layouts, verifies their hashes when available, and removes leftover VSIX installer files.

Marketplace metadata and downloaded VSIX packages are cached under:

```text
Build-Output\Cache\VSCode\
```

This cache is maintained separately from the frozen extension payload.

Do not install extensions manually in this directory. Maintain the source list separately and use the Builder command to refresh the frozen collection.
