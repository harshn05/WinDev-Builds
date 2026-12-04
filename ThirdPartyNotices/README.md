# WinDev Third-Party Notices

This directory contains the shared Third-Party Notices foundation used by all five WinDev runtime modules.

## Components

- **Adapters:** Module-specific discovery of staged third-party components and available licensing information.
- **Engine:** Common inventory, legal-file collection, validation and report generation.
- **Schemas:** Structure and validation rules for component inventories.
- **Tests:** Automated tests for the shared foundation.

## Generated Outputs

Each integrated module generates:

- `component-inventory.json`
- `THIRD-PARTY-NOTICES.md`
- Collected original license and notice files.

## Implementation Status

Third-Party Notices generation is integrated into all five modules:

WinDev-Base, WinDev-MSYS2, WinDev-Python, WinDev-ToolChains and WinDev-DotNet.

**Implementation milestone: P4.5.5 complete.**

Further P5 compliance auditing is deferred.

## Important Note

This system discovers and records available licensing information. It does not provide legal advice, verify every licensing obligation or certify legal compliance.

## Tests

Run from the repository root:

```cmd
python -m unittest discover -s ThirdPartyNotices\tests -v
```
