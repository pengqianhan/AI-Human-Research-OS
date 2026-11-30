#!/usr/bin/env python3
"""Make a new workspace from this template: the command-line twin of the app's New workspace.

    uv run --no-project --python 3.12 -- python os-ui/workspace-template/new_workspace.py <target> [--json]

It writes exactly what manifest.json beside it names: copies of the source's
files (an explicit list of files, never a folder walk), the stubs kept in
stubs/, relative links to the five shipped skills, and paper-wiki/viz.html,
rendered by the workspace's own copy of the paper-wiki-manager renderer.

The source root. This script reads only the folder whose
os-ui/workspace-template/ holds it, found from its own place, never from an
argument: in a checkout that is the repository root, and in the installer's
folder (PR 7) the same rule holds when that folder keeps every path the
manifest names at the same relative path, this script and its manifest
included. A script whose folder is not os-ui/workspace-template/ refuses to run.

Standard library only, Python 3.12.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

FORMAT = 1
TEMPLATE_DIR = ("os-ui", "workspace-template")  # where this script sits below the source root

# What each generated path is rendered by; the manifest may name only these.
RENDERERS = {
    "paper-wiki/viz.html": "research-skills-hub/open-paper-skills/paper-wiki-manager/scripts/generate_viz.py",
}


class Refused(Exception):
    """A fixed reason code and its data; never a sentence."""

    def __init__(self, reason: str, **detail: object):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


# --- The source root and the manifest ---------------------------------------------


def source_root(script: Path) -> tuple[Path, Path]:
    """(source root, template folder), both real paths, from the script's own place."""
    template = script.resolve().parent
    if (template.parent.name, template.name) != TEMPLATE_DIR:
        raise Refused("bad-source", rule="layout")
    return template.parent.parent, template


def read_manifest(template: Path) -> dict:
    try:
        data = json.loads((template / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise Refused("bad-source", rule="manifest")
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise Refused("bad-source", rule="manifest")
    return data


def path_problem(rel: object) -> Optional[str]:
    """Why `rel` is not a relative POSIX path of plain names, or None."""
    if not isinstance(rel, str) or not rel or "\0" in rel or "\\" in rel:
        return "not-a-path"
    if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        return "absolute"
    parts = rel.split("/")
    if ".." in parts:
        return "dotdot"
    if any(p in ("", ".") for p in parts):
        return "not-a-path"
    if any(p.casefold() == ".git" for p in parts):
        return "git-path"  # nothing is ever read from or written into a .git
    return None


def _within(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def check_source(root: Path, rel: str) -> Path:
    """The source file `rel` names: a relative path of plain names, not itself a link, and resolving (links
    followed) to a regular file inside the source root. Refused otherwise; nothing is read here."""
    problem = path_problem(rel)
    if problem:
        raise Refused("bad-manifest", entry=rel, rule=problem)
    path = root.joinpath(*rel.split("/"))
    if os.path.islink(path):
        raise Refused("bad-manifest", entry=rel, rule="link")
    if not _within(os.path.realpath(path), str(root)):
        raise Refused("bad-manifest", entry=rel, rule="outside")
    if not os.path.lexists(path):
        raise Refused("bad-manifest", entry=rel, rule="missing")
    if not path.is_file():
        raise Refused("bad-manifest", entry=rel, rule="not-a-file")
    return path


@dataclass
class Plan:
    """What one workspace gets, checked whole before anything is written."""

    root: Path
    copies: List[str] = field(default_factory=list)
    stubs: Dict[str, str] = field(default_factory=dict)  # workspace path -> source path (root-relative)
    links: Dict[str, str] = field(default_factory=dict)  # workspace path -> link target
    generated: List[str] = field(default_factory=list)

    def destinations(self) -> List[str]:
        return sorted([*self.copies, *self.stubs, *self.links, *self.generated])


def _section(data: dict, name: str, key: str, kind: type):
    section = data.get(name)
    value = section.get(key) if isinstance(section, dict) else None
    if not isinstance(value, kind):
        raise Refused("bad-manifest", entry=name, rule="shape")
    return value


def read_plan(script: Path) -> Plan:
    """The manifest beside `script`, every entry checked; Refused on the first problem."""
    root, template = source_root(script)
    data = read_manifest(template)
    plan = Plan(root=root)

    plan.copies = list(_section(data, "copies", "files", list))
    for rel in plan.copies:
        check_source(root, rel)

    template_rel = "/".join(TEMPLATE_DIR)
    for dest, src in _section(data, "stubs", "files", dict).items():
        problem = path_problem(src)
        if problem:
            raise Refused("bad-manifest", entry=src, rule=problem)
        check_source(root, f"{template_rel}/{src}")
        plan.stubs[dest] = f"{template_rel}/{src}"

    plan.links = dict(_section(data, "links", "files", dict))
    plan.generated = list(_section(data, "generated", "files", dict))
    for rel in plan.generated:
        if rel not in RENDERERS:
            raise Refused("bad-manifest", entry=rel, rule="no-renderer")
        if RENDERERS[rel] not in plan.copies:
            raise Refused("bad-manifest", entry=RENDERERS[rel], rule="renderer-not-copied")

    not_copied = set()
    for group in _section(data, "not_copied", "groups", list):
        files = group.get("files") if isinstance(group, dict) else None
        if not isinstance(files, list) or not isinstance(group.get("reason"), str) or not group["reason"]:
            raise Refused("bad-manifest", entry="not_copied", rule="shape")
        for rel in files:
            problem = path_problem(rel)
            if problem:
                raise Refused("bad-manifest", entry=rel, rule=problem)
            not_copied.add(rel)
    for rel in sorted(not_copied & set(plan.copies)):
        raise Refused("bad-manifest", entry=rel, rule="copied-and-not-copied")

    example = data.get("example")
    if not isinstance(example, dict) or example.get("path") is not None:
        raise Refused("bad-manifest", entry="example", rule="not-in-this-stage")

    _check_destinations(plan)
    return plan


def _check_destinations(plan: Plan) -> None:
    """Every workspace path: plain relative names, written once, and never inside another written path."""
    seen: Dict[str, str] = {}
    for kind, paths in (("copy", plan.copies), ("stub", plan.stubs), ("link", plan.links), ("generated", plan.generated)):
        for rel in paths:
            problem = path_problem(rel)
            if problem:
                raise Refused("bad-manifest", entry=rel, rule=problem)
            if rel in seen:
                raise Refused("bad-manifest", entry=rel, rule="duplicate")
            seen[rel] = kind
    folders = {"/".join(rel.split("/")[:i]) for rel in seen for i in range(1, rel.count("/") + 1)}
    for rel in sorted(folders & set(seen)):
        raise Refused("bad-manifest", entry=rel, rule="file-and-folder")  # a copy under a link included
    copied_folders = {"/".join(rel.split("/")[:i]) for rel in plan.copies for i in range(1, rel.count("/") + 1)}
    for rel, target in plan.links.items():
        if link_target(rel, target) not in copied_folders:
            raise Refused("bad-manifest", entry=rel, rule="link-target")  # a folder of copies, inside the workspace


def link_target(rel: str, target: object) -> Optional[str]:
    """The workspace path a link at `rel` to `target` names: leading '..' steps, then plain names, staying
    inside the workspace; None for any other target."""
    if not isinstance(target, str):
        return None
    parts = target.split("/")
    up = 0
    while up < len(parts) and parts[up] == "..":
        up += 1
    rest = "/".join(parts[up:])
    base = rel.split("/")[:-1]
    if path_problem(rest) or up > len(base):
        return None
    return "/".join(base[: len(base) - up] + parts[up:])
