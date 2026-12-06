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

## Automatic Third-Party Notices Maintenance

WinDev's Third-Party Notices system is designed to discover third-party components from the actual staged runtime payload during each build. Therefore, the generated licensing inventory and notices are refreshed automatically as the composition of a module changes.

### Expected Behaviour

- **New dependencies:** When a new third-party component is added and included in the staged runtime payload, it is discovered during the next build.
- **Removed dependencies:** When a component is removed from the staged payload, it is excluded from the newly generated inventory.
- **Version updates:** When an existing component is upgraded or downgraded, the newly available version information is reflected in the generated inventory.
- **License and notice files:** Available original license, copyright and notice files are collected and preserved as part of the generated output.
- **Regeneration:** The inventory and `THIRD-PARTY-NOTICES.md` are regenerated during the normal build process. Manual maintenance of the generated inventory is not required for routine dependency additions, removals or version changes.

### Important Limitations

Automatic discovery does not constitute automatic legal verification.

- Missing or ambiguous license metadata may require manual investigation.
- Changes in upstream license terms are not automatically interpreted or legally evaluated.
- The presence of a license or notice file does not, by itself, establish that all redistribution obligations have been satisfied.
- Any licensing information that cannot be reliably discovered remains subject to manual review.

### Operational Principle

**Third-party component discovery combines staged runtime payload evidence with module-specific build metadata and package records.** The adapters use these sources to identify components and verify their presence in the staged module. The exact discovery method depends on the module.

This keeps generated inventories aligned with the components included in each build while retaining human review as the final authority for licensing and compliance decisions.
