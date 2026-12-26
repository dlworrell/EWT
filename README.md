<!--
SPDX-FileCopyrightText: Donovan Worrell
SPDX-License-Identifier: Apache-2.0
Catalyst-File-ID: urn:uuid:ec0ba67e-f344-4e1d-b646-531e52eb9883
-->

# Engineering Workbench Toolkit (EWT)

EWT is the shared engineer-facing workbench for Catalyst projects. It provides workspace management, project modeling, toolchain orchestration, debugging, packaging, and user interfaces without owning governance, engineering standards, or compliance authority.

## Authority Chain

```text
Catylist -> AES -> AEMS -> governed repositories
```

EWT is a governed repository in that chain:

- **Catylist** defines ecosystem governance and repository authority.
- **AES** defines normative engineering requirements.
- **AEMS** evaluates and enforces those requirements.
- **EWT** provides the engineer's operational toolbox.
- **Atarix, EVO, JAG, EDT, and future projects** use EWT to build, inspect, debug, package, and operate their systems.

## Scope

EWT is organized around four major subsystems:

1. **Core**
   - workspace management
   - project model
   - package management
   - configuration
2. **Toolchain**
   - assembler integration
   - C compiler integration
   - linker integration
   - image builders
3. **Debug**
   - simulator control
   - hardware debug
   - register inspection
   - tracing
   - profiling
4. **UX**
   - CLI
   - VS Code and LSP integration
   - terminal UI
   - scripting APIs

## Boundaries

EWT does not define engineering policy. It consumes AES requirements and produces artifacts and evidence that AEMS can evaluate. EDT remains the semantic document-processing platform; EWT may invoke EDT for document build or publication workflows but does not duplicate it.

## Current Phase

Architecture and bootstrap. Significant implementation should follow approved specifications and ADRs.

What works today is one small command-line tool, `ewt`, with `inspect`, `build` and
`report` for documents that EDT builds. The rest of the scope above is planned.

- [Example workspace](examples/brace/README.md): the commands, with a recorded run.
- [EWT-SPEC-001](docs/specifications/EWT-SPEC-001-read-only-cli.md): inputs, outputs, exit codes and limits.
- [ADR-0002](adr/ADR-0002-read-only-tool-runner.md): why EWT runs EDT and AEMS instead of copying them.

`python3 tests/test_cli.py` runs the tests with stand-ins for both tools. No other
package is needed.

## Releasing

Changes move `dev-daily` → `fitment` → `main`, and a release is published only after the owner approves it. See [docs/RELEASING.md](docs/RELEASING.md).
