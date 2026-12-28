# SPDX-FileCopyrightText: 2026 Donovan Worrell
# SPDX-License-Identifier: Apache-2.0
"""Read a workspace: its ewt.toml and the files of its projects."""

import hashlib
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

MANIFEST = "ewt.toml"
KINDS = ("edt-document",)
PROJECT_KEYS = {"id", "path", "kind", "document"}


class WorkspaceError(Exception):
    """The workspace or a command's input is not usable."""


@dataclass(frozen=True)
class Project:
    id: str
    kind: str
    path: Path
    relative: str
    document: str


@dataclass(frozen=True)
class Workspace:
    root: Path
    projects: tuple[Project, ...]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_digests(root: Path) -> dict[str, str]:
    """Every file under root with its digest, in name order. Links are refused."""
    digests = {}
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise WorkspaceError(f"{name} is a link; EWT reads regular files only")
        if path.is_file():
            digests[name] = sha256(path)
    return digests


def _inside(name: object, field: str) -> str:
    if not isinstance(name, str) or not name:
        raise WorkspaceError(f"{field} must be a non-empty string")
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name:
        raise WorkspaceError(f"{field} must stay inside the workspace: {name}")
    return path.as_posix()


def _project(root: Path, entry: object, index: int) -> Project:
    label = f"project[{index}]"
    if not isinstance(entry, dict):
        raise WorkspaceError(f"{label} must be a table")
    unknown = sorted(set(entry) - PROJECT_KEYS)
    if unknown:
        raise WorkspaceError(f"{label} has unknown keys: {', '.join(unknown)}")
    name = entry.get("id")
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        raise WorkspaceError(f"{label}.id must be lower-case letters, digits and hyphens")
    kind = entry.get("kind")
    if kind not in KINDS:
        raise WorkspaceError(f"{label}.kind must be one of: {', '.join(KINDS)}; got {kind}")
    relative = _inside(entry.get("path"), f"{label}.path")
    document = _inside(entry.get("document"), f"{label}.document")
    path = root / relative
    # A link in any part of the path, not only the last, can lead out of the workspace.
    linked = next((part for part in (path, *path.parents)
                   if part != root and part.is_relative_to(root) and part.is_symlink()), None)
    if linked is not None:
        raise WorkspaceError(f"{label}.path goes through a link: {linked.relative_to(root).as_posix()}")
    if not path.is_dir():
        raise WorkspaceError(f"{label}.path is not a folder: {relative}")
    if not (path / document).is_file():
        raise WorkspaceError(f"{label}.document does not exist: {document}")
    return Project(name, kind, path, relative, document)


def load(root: Path) -> Workspace:
    manifest = root / MANIFEST
    try:
        data = tomllib.loads(manifest.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise WorkspaceError(f"no {MANIFEST} in {root}") from None
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise WorkspaceError(f"cannot read {manifest}: {error}") from None
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise WorkspaceError(f"{MANIFEST} must say schema_version = 1")
    entries = data.get("project")
    if not isinstance(entries, list) or not entries:
        raise WorkspaceError(f"{MANIFEST} must list at least one [[project]]")
    projects = tuple(_project(root, entry, index) for index, entry in enumerate(entries, 1))
    if len({project.id for project in projects}) != len(projects):
        raise WorkspaceError("project ids must be unique")
    return Workspace(root, projects)
