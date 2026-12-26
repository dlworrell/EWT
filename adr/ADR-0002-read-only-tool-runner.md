<!--
SPDX-FileCopyrightText: 2026 Donovan Worrell
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0002: EWT runs the other tools and only reads the workspace

Status: Proposed
Date: 2026-12-26

ADR-0001 in this repository was a copy of an AES decision and has been removed. The
original is in [AES](https://github.com/dlworrell/AES/blob/main/adr/ADR-0001-Repository-Rename.md).
Its number is not used again here.

## Context

EWT gives engineers one place to work with projects. EDT already builds and checks
documents, and AEMS already scans repositories. A workbench that copies either engine
would have to be kept in step with it.

## Decision

- EWT starts with one command-line tool, `ewt`, with three commands: `inspect`, `build`
  and `report`. [EWT-SPEC-001](../docs/specifications/EWT-SPEC-001-read-only-cli.md)
  defines them.
- It runs EDT and AEMS as separate programs and records their results. It does not
  import, copy or reinterpret them.
- It never writes in the workspace. Builds happen in a copy, in a folder the engineer names.
- A workspace names the kind of each project, never a command to run. Opening someone
  else's workspace therefore cannot run a command they chose. A build still hands the
  project's files to EDT.

## Alternatives

- **Import EDT and AEMS as Python modules.** Faster, but it would tie EWT to their
  internals, which neither project promises to keep stable.
- **Let a workspace list its own commands.** More flexible, but unsafe for a workspace
  from someone else.

## Consequences

- EDT and an AEMS checkout must be installed separately.
- Each new kind of project needs a change to EWT and its specification.
