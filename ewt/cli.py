# SPDX-FileCopyrightText: 2026 Donovan Worrell
# SPDX-License-Identifier: Apache-2.0
"""ewt inspect, build and report.

EWT-SPEC-001 defines the inputs, outputs and exit codes. The workspace is only ever
read. EDT builds documents and AEMS scans; EWT runs them and records what happened.
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from .workspace import MANIFEST, WorkspaceError, load, sha256, tree_digests

OK, TOOL_FAILED, BAD_INPUT, TOOL_MISSING = range(4)
CANONICAL = "output/import/edom/canonical-document.edom.json"  # Where EDT looks for it.
SCANNER = "scripts/aes_sec_001_scan.py"
RECORD = "ewt-build.json"
TIMEOUT = 600


class ToolMissing(Exception):
    """A tool that the command needs is not there."""


def _write_json(value: object, stream) -> None:
    json.dump(value, stream, indent=2, ensure_ascii=False, sort_keys=True)
    stream.write("\n")


def _run(command: list[str], folder: Path) -> dict[str, object]:
    try:
        result = subprocess.run(
            command, cwd=folder, capture_output=True, text=True, timeout=TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        return {"exit_code": None, "stdout": "", "stderr": f"stopped after {TIMEOUT} seconds"}
    except OSError as error:
        raise ToolMissing(f"cannot run {command[0]}: {error.strerror}") from None
    # The output folder differs between runs, so it is left out of the record.
    texts = (text.replace(str(folder), ".") for text in (result.stdout, result.stderr))
    return {"exit_code": result.returncode, **dict(zip(("stdout", "stderr"), texts))}


def _find_edt(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        raise ToolMissing(f"EDT was not found: {name}. Install it, or pass --edt.")
    return str(Path(found).absolute())


def inspect(args: argparse.Namespace) -> int:
    workspace = load(args.workspace)
    _write_json({
        "schema_version": 1,
        "manifest_sha256": sha256(workspace.root / MANIFEST),
        "projects": [
            {"id": p.id, "kind": p.kind, "path": p.relative, "document": p.document,
             "files": tree_digests(p.path)}
            for p in workspace.projects
        ],
        "tools": {"edt": shutil.which(args.edt) is not None},
    }, sys.stdout)
    return OK


def build(args: argparse.Namespace) -> int:
    workspace = load(args.workspace)
    output = args.output.resolve()
    if output.is_relative_to(workspace.root.resolve()):
        raise WorkspaceError("--output must be outside the workspace")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise WorkspaceError(f"--output must be new or empty: {args.output}")
    edt = _find_edt(args.edt)
    sources = {project.id: tree_digests(project.path) for project in workspace.projects}

    projects = []
    for project in workspace.projects:
        copy = output / project.id
        shutil.copytree(project.path, copy)
        canonical = copy / CANONICAL
        canonical.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(copy / project.document, canonical)
        steps = {"build": _run([edt, "build"], copy)}
        if steps["build"]["exit_code"] == 0:
            steps["check"] = _run([edt, "check"], copy)
        source = sources[project.id]
        projects.append({
            "id": project.id,
            "passed": len(steps) == 2 and steps["check"]["exit_code"] == 0,
            "steps": steps,
            "sources": source,
            "outputs": {name: digest for name, digest in tree_digests(copy).items()
                        if name not in source and name != CANONICAL},
        })
    record = {"schema_version": 1, "manifest_sha256": sha256(workspace.root / MANIFEST),
              "projects": projects}
    with (output / RECORD).open("w", encoding="utf-8") as stream:
        _write_json(record, stream)
    for project in projects:
        print(f"{project['id']}: {'passed' if project['passed'] else 'failed'}")
    return OK if all(project["passed"] for project in projects) else TOOL_FAILED


def _load_record(output: Path) -> dict:
    try:
        record = json.loads((output / RECORD).read_text(encoding="utf-8"))
        usable = record["schema_version"] == 1 and isinstance(record["manifest_sha256"], str) and all(
            isinstance(project["id"], str) and isinstance(project["passed"], bool)
            and isinstance(project["sources"], dict) and isinstance(project["outputs"], dict)
            for project in record["projects"])
    except (OSError, ValueError, KeyError, TypeError):
        usable = False
    if not usable:
        raise WorkspaceError(f"no usable {RECORD} in {output}") from None
    return record


def report(args: argparse.Namespace) -> int:
    workspace = load(args.workspace)
    record = _load_record(args.output)
    built = {project["id"]: project for project in record["projects"]}
    # The manifest says which document is built, so a changed one makes every build stale.
    same_manifest = record["manifest_sha256"] == sha256(workspace.root / MANIFEST)
    rows = []
    for project in workspace.projects:
        entry = built.get(project.id)
        if entry is None:
            rows.append({"id": project.id, "status": "not built"})
            continue
        now = tree_digests(args.output / project.id) if (args.output / project.id).is_dir() else {}
        changed = sorted(n for n, digest in entry["outputs"].items() if now.get(n) != digest)
        if not same_manifest or tree_digests(project.path) != entry["sources"]:
            status = "stale"
        elif changed:
            status = "outputs changed"
        else:
            status = "passed" if entry["passed"] else "failed"
        rows.append({"id": project.id, "status": status, "changed": changed})
    result: dict[str, object] = {"schema_version": 1, "projects": rows, "aems": None}
    passed = all(row["status"] == "passed" for row in rows)

    if args.aems is not None:
        scanner = args.aems.resolve() / SCANNER
        if not scanner.is_file():
            raise ToolMissing(f"no {SCANNER} in {args.aems}")
        scan = _run([sys.executable, str(scanner), str(workspace.root.resolve()),
                     "--include-dangerous-primitives", "--format", "json"], workspace.root)
        try:
            findings = json.loads(scan["stdout"])["findings"]
        except (ValueError, KeyError, TypeError):
            findings = None
        if scan["exit_code"] != 0 or not isinstance(findings, list):
            result["aems"] = {"status": "failed", "stderr": scan["stderr"]}
            passed = False
        else:
            result["aems"] = {"status": "findings" if findings else "no findings",
                              "scanner": Path(SCANNER).name, "findings": findings}
            passed = passed and not findings
    _write_json(result, sys.stdout)
    return OK if passed else TOOL_FAILED


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ewt", description="Engineering Workbench Toolkit")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, action, text in (
        ("inspect", inspect, "list the projects, their files and digests"),
        ("build", build, "build a copy of each project with EDT"),
        ("report", report, "check a build against the workspace, and scan with AEMS"),
    ):
        command = commands.add_parser(name, help=text)
        command.set_defaults(action=action)
        command.add_argument("workspace", type=Path)
        if name != "inspect":
            command.add_argument("--output", type=Path, required=True)
        if name != "report":
            command.add_argument("--edt", default="edt", help="EDT command or path")
        else:
            command.add_argument("--aems", type=Path, help="AEMS checkout to scan with")
    args = parser.parse_args(argv)
    try:
        return args.action(args)
    except WorkspaceError as error:
        print(f"ewt: {error}", file=sys.stderr)
        return BAD_INPUT
    except ToolMissing as error:
        print(f"ewt: {error}", file=sys.stderr)
        return TOOL_MISSING


if __name__ == "__main__":
    sys.exit(main())
