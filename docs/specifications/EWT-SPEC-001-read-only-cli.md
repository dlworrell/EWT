<!--
SPDX-FileCopyrightText: 2026 Donovan Worrell
SPDX-License-Identifier: Apache-2.0
-->

# EWT-SPEC-001: inspect, build and report

Status: Proposed
Decision: [ADR-0002](../../adr/ADR-0002-read-only-tool-runner.md)

## Workspace

A workspace is a folder with an `ewt.toml`:

```toml
schema_version = 1

[[project]]
id = "brace"                      # lower-case letters, digits and hyphens; unique
path = "project"                  # a folder inside the workspace
kind = "edt-document"             # the only kind today
document = "document.edom.json"   # canonical EDOM, inside the project folder
```

An unknown key in a project, a path that leaves the workspace, a missing file, or a
symbolic link is an error. That covers a link inside a project and a link in any part
of a project's path, even one that stays in the workspace.

## Commands

| Command | Reads | Runs | Writes |
|---|---|---|---|
| `ewt inspect WORKSPACE [--edt PATH]` | The workspace | Nothing | JSON to standard output: projects, file digests, and whether EDT is there |
| `ewt build WORKSPACE --output FOLDER [--edt PATH]` | The workspace | `edt build`, then `edt check`, in a copy of each project | The copies and `ewt-build.json`, in FOLDER |
| `ewt report WORKSPACE --output FOLDER [--aems CHECKOUT]` | The workspace and FOLDER | With `--aems`, that checkout's `scripts/aes_sec_001_scan.py` on the workspace | JSON to standard output |

- FOLDER must be new or empty for `build`, and outside the workspace.
- `ewt-build.json` holds each tool's exit code and messages, and the SHA-256 digest of
  `ewt.toml` and of every source and output file.
- `report` compares those digests with the files as they are now. A project is `passed`,
  `failed`, `stale` (its sources or `ewt.toml` changed since the build), `outputs changed`, or
  `not built`.
- Without `--aems`, the report's `aems` value is `null`. That means not scanned, which is not a pass.
- Each tool may run for 10 minutes. After that it is stopped and counts as failed.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Everything asked for passed. For `inspect`: the workspace is readable |
| 1 | A tool failed or found something, or a build is stale, changed or missing |
| 2 | The workspace, an option, or the build record is not usable. The message is one line, or the usage text for a wrong option |
| 3 | EDT or the AEMS scanner was not found or could not be started |

`build` writes nothing for code 2, or when EDT is not found.

## What each tool owns

| Question | Answered by |
|---|---|
| Is the document valid, and what does it look like? | EDT: `edt build` and `edt check` |
| Does the workspace break AES-SEC-001? | AEMS: `aes_sec_001_scan.py` |
| Which files went in and came out, and are they still the same? | EWT |

## Limits

- EWT trusts the EDT and AEMS programs it is given. It checks no version or signature,
  and it does not confine them.
- EDT writes full paths into `output/build-manifest.json`, so that one file's digest
  differs between folders.
- The digests show that files have not changed by accident. They are not signed, so
  they don't protect against someone who can edit the record.
- A clean scan means that AEMS found nothing. It is not certification.
- The other subsystems in the README (compilers, debugging, editors, packages) are not
  specified or built.
