# WinDev -- Third Party Notices

## Implementation Handoff (P0--P6)

**Repository:** https://github.com/harshn05/WinDev-Builds

**Objective:** Provide accurate, complete, and legally appropriate Third
Party Notices with every independently maintained WinDev runtime module.

------------------------------------------------------------------------

## 1. Project Context

WinDev currently has five independently maintained runtime modules:

1.  WinDev-Base
2.  WinDev-MSYS2
3.  WinDev-Python
4.  WinDev-ToolChains
5.  WinDev-DotNet

Each module has its own builder and packaging workflow.

**Current problem:** The modules distribute third-party software,
libraries, runtimes, and dependencies, but there is no systematic,
standardized arrangement for their corresponding license texts,
copyright notices, and attribution information.

We need to develop a common, maintainable, and automated solution.

## 2. Target Architecture

Each distributed runtime module should contain a standardized structure:

``` text
WinDev-<Module>/
└── ThirdPartyNotices/
    ├── THIRD-PARTY-NOTICES.md
    ├── licenses/
    └── notices/
```

-   `THIRD-PARTY-NOTICES.md`: A human-readable consolidated index.
-   `licenses/`: Applicable third-party license texts.
-   `notices/`: Additional copyright, attribution, NOTICE, and other
    required notices.

The exact structure will be finalized after the P0/P1 investigation.

### Information to Capture for Each Component

-   Component/package name
-   Actual version
-   License identifier and license type
-   Copyright holder and year
-   Official project/source URL
-   Full applicable license text
-   Additional NOTICE/attribution requirements
-   Whether the component has been modified
-   The module in which it is distributed

**Important:** Do not guess license information. Clearly flag any
information that has not been verified.

------------------------------------------------------------------------

# 3. Implementation Roadmap

## P0 -- Repository Investigation & Scope Definition

**Goal:** Understand the actual repository architecture and distribution
model before implementation.

Tasks:

-   Inspect the existing builders for all five modules.
-   Inspect package configuration files.
-   Inspect build manifests and generated manifests.
-   Identify runtime staging directories.
-   Inspect final packaged outputs.
-   Identify which third-party components are actually distributed.
-   Distinguish build-time dependencies from shipped runtime
    dependencies.
-   Identify existing license files and copyright notices.

### Deliverables

-   Module-wise understanding of the architecture.
-   Inventory of existing metadata and configuration.
-   Third-party component discovery strategy.
-   Identification of common implementation points.
-   Final scope and design decisions.

**Exit criteria:** We clearly understand where third-party components
originate in each module and what is included in the final distribution.

## P1 -- Third-Party Inventory & License Audit

**Goal:** Create an inventory of shipped third-party components for each
module.

Module-wise audit:

  -----------------------------------------------------------------------
  Module                              Investigation focus
  ----------------------------------- -----------------------------------
  WinDev-Base                         Bundled utilities, applications,
                                      DLLs, and supporting tools

  WinDev-MSYS2                        Pacman packages, libraries, DLLs,
                                      and package dependencies

  WinDev-Python                       Python runtime, standard library,
                                      bundled packages, and extensions

  WinDev-ToolChains                   Compilers, linkers, SDKs, runtimes,
                                      and supporting libraries

  WinDev-DotNet                       .NET runtime, SDK components, and
                                      bundled dependencies
  -----------------------------------------------------------------------

For each component:

-   Determine the actual version.
-   Identify an authoritative license source.
-   Collect copyright information.
-   Identify additional NOTICE requirements.
-   Preserve existing license files.
-   Flag missing or ambiguous information.

### Special Attention

-   Individual licenses of MSYS2 packages.
-   Python bundled components and third-party packages.
-   Compiler toolchains and runtime DLLs.
-   .NET SDK/runtime components.
-   Apache NOTICE requirements.
-   GPL/LGPL and other licenses requiring additional compliance
    analysis.

### Deliverables

-   Five module-wise inventory reports.
-   License audit results.
-   List of missing or ambiguous licenses.
-   Compliance issues requiring manual review.

**Exit criteria:** Every shipped component is classified. Unknown
components are explicitly identified.

## P2 -- License Metadata Standardization

**Goal:** Integrate license metadata with the builders' existing
configuration system.

Avoid unnecessarily duplicating existing package configurations.

Possible metadata fields:

``` toml
[license]
spdx = "MIT"
source = "https://example.org/license"
copyright = "Copyright ..."
notice_required = false
```

This is an illustrative example only. The actual schema will be
finalized based on the P0/P1 findings.

Tasks:

-   Design a common metadata schema.
-   Evaluate reuse of existing configuration formats.
-   Add package-specific metadata.
-   Standardize SPDX identifiers.
-   Define license-text sourcing rules.
-   Support manual overrides.
-   Define explicit statuses for unknown or ambiguous licenses.

### Deliverables

-   Standardized metadata schema.
-   Updated module configurations.
-   Metadata validation rules.

**Exit criteria:** The builder has a reliable source for the license
metadata of every shipped component.

## P3 -- Common Third Party Notices Generator

**Goal:** Develop a reusable generator that can produce notices for all
modules.

Suggested architecture:

``` text
Common/
└── ThirdPartyNotices/
    ├── generator/
    ├── schemas/
    ├── templates/
    └── tests/
```

The exact location will be decided after inspecting the existing
repository architecture.

Generator responsibilities:

1.  Read module metadata.
2.  Identify actual shipped components.
3.  Validate license metadata.
4.  Collect applicable license texts.
5.  Handle duplicate license texts.
6.  Preserve copyright and attribution notices.
7.  Include NOTICE requirements.
8.  Generate a consolidated Markdown index.
9.  Report missing metadata and compliance warnings.

### Design Principles

-   Deterministic output.
-   Repeatable generation.
-   No fabricated license information.
-   Preserve original license text.
-   Avoid unnecessary duplicate files.
-   Clear error and warning reporting.
-   Testable and maintainable implementation.

### Deliverables

-   Common generator.
-   Metadata schema validation.
-   Templates.
-   Unit tests.
-   Sample generated output.

**Exit criteria:** The generator can be tested independently and
produces correct output from representative module metadata.

## P4 -- Integration with All Five Builders

**Goal:** Make each module's builder generate Third Party Notices
automatically.

Integrations:

-   WinDev-Base Builder
-   WinDev-MSYS2 Builder
-   WinDev-Python Builder
-   WinDev-ToolChains Builder
-   WinDev-DotNet Builder

Important requirements:

-   Each builder must generate notices based on its actual shipped
    components.
-   Build-time-only dependencies must not automatically be included in
    the shipped component list.
-   Runtime dependencies must not be missed.
-   Generated notices must be placed in the staging output.
-   The existing runtime payload must not be modified unnecessarily.
-   Failure handling during generation must be consistent.

**Exit criteria:** Each module independently generates its own Third
Party Notices output when built.

## P5 -- Testing, Validation & Compliance Audit

**Goal:** Ensure that generated notices are accurate, complete, and
reproducible.

Testing areas:

-   Missing license metadata.
-   Invalid SPDX identifiers.
-   Missing license texts.
-   Missing copyright information.
-   Duplicate license handling.
-   NOTICE preservation.
-   Modified third-party components.
-   Nested dependencies.
-   Build-time versus runtime dependency classification.
-   Reproducibility across repeated builds.
-   Final package content validation.

### Legal Review Considerations

Collecting license information alone does not guarantee compliance.

Pay special attention to:

-   Apache-2.0 NOTICE obligations.
-   MIT/BSD attribution requirements.
-   GPL/LGPL distribution obligations.
-   Modified-source and corresponding-source obligations, where
    applicable.
-   Redistribution restrictions and additional licensing conditions.

Do not automatically approve complex cases. Flag them for manual review.

### Deliverables

-   Automated tests.
-   Module-wise audit reports.
-   Compliance exception report.
-   Final validation checklist.

**Exit criteria:** There is no unexplained missing metadata or
unresolved high-risk compliance issue in the release output.

## P6 -- Deployment & Release Packaging

**Goal:** Ensure that Third Party Notices reach users with the actually
distributed modules.

Tasks:

-   Verify the final module directory structure.
-   Inspect the ISO/archive/package creation workflow.
-   Ensure notice files are not excluded during packaging.
-   Verify notice files in release artifacts.
-   Explain the location of notices in the README/documentation.
-   Update root-level distribution documentation.
-   Add release validation checks.

### Deliverables

-   All five modules containing Third Party Notices.
-   Verified final release packages.
-   Updated documentation.
-   Release compliance checklist.

**Exit criteria:** Users can access the relevant Third Party Notices
alongside every distributed module.

------------------------------------------------------------------------

# 4. Important Architectural Decisions

1.  **Independent modules:** Each module owns its own notices.
2.  **Common generator:** License collection and rendering logic must
    not be duplicated.
3.  **Actual distribution matters:** Notices must be generated based on
    shipped components, not merely build configuration.
4.  **No guessing:** License, copyright, or version information must
    never be fabricated.
5.  **Preserve original texts:** License text must not be casually
    edited, shortened, or paraphrased.
6.  **Build integration:** Notices generation is the responsibility of
    individual builders. The root orchestrator only coordinates builds.
7.  **Deterministic output:** Identical inputs must produce identical
    notices.
8.  **Compliance is broader than attribution:** License-specific
    redistribution obligations must be evaluated separately.

# 5. Collaboration & Development Rules

When working on this project:

1.  **Inspect first, modify later.** Inspect the actual repository files
    before making changes.
2.  Work on one clearly defined task at a time.
3.  Do not impose a new architecture without understanding the existing
    one.
4.  Avoid unnecessary refactoring.
5.  Preserve existing functionality.
6.  Identify the exact file path for every proposed change.
7.  Thoroughly inspect the original file before providing a complete
    replacement.
8.  The user applies changes and runs tests locally.
9.  Proceed to the next step only after the user confirms the test
    results.
10. The user performs Git commits and pushes.
11. Never claim that tests passed without actually running them.
12. Maintain a concise handoff/update at the end of each phase.

**Golden rule:** The repository's actual code and verified test results
are the only sources of truth. Never present assumptions as facts.

**Starting point: P0 -- Repository Investigation & Scope Definition.**

**Status at the time this handoff was written:** P0--P6 are planned.
None of these phases has been completed as part of this Third Party
Notices initiative.
