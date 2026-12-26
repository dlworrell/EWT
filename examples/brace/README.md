<!--
SPDX-FileCopyrightText: 2026 Donovan Worrell
SPDX-License-Identifier: Apache-2.0
-->

# Example workspace

One workspace with one project: the short document that EDT keeps as its
[supported example](https://github.com/dlworrell/engineering-docs-toolkit/tree/a2fa2aa9b5ce0d3fd29e4db33b13f37e97099cd5/examples/canonical-document).

## Run it

You need Python 3.11 or later, Git, and a network connection for the first three
commands. From the root of an EWT checkout:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install . "git+https://github.com/dlworrell/engineering-docs-toolkit@a2fa2aa9b5ce0d3fd29e4db33b13f37e97099cd5"
git clone https://github.com/dlworrell/AEMS ../aems && git -C ../aems checkout ca2982effbf489bd6f3603dca929eabedc43ce83
out=$(mktemp -d)
.venv/bin/ewt inspect examples/brace --edt .venv/bin/edt
.venv/bin/ewt build examples/brace --output "$out" --edt .venv/bin/edt
.venv/bin/ewt report examples/brace --output "$out" --aems ../aems
(cd "$out/brace" && sha256sum --check "$OLDPWD/examples/brace/expected.sha256")
```

Recorded on 2026-12-26 with those two commits, on Linux with Python 3.13:

| Command | Result |
|---|---|
| `ewt inspect` | Exit code 0, and `"tools": {"edt": true}` |
| `ewt build` | Exit code 0, and `brace: passed` |
| `ewt report` | Exit code 0. The project is `passed`, and AEMS has `no findings` |
| `sha256sum --check` | Every file `OK` |

The Tests workflow repeats this with the same commits on every pull request.

[EWT-SPEC-001](../../docs/specifications/EWT-SPEC-001-read-only-cli.md) says what the
commands promise and what they don't.
