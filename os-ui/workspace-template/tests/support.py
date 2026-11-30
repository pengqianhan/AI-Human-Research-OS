"""Helpers shared by the template's tests. Standard library only.

Git is found only by research-project-manager's reviewed rule (scripts/project_git.py:
never the macOS /usr/bin/git shim, its environment, its guard arguments), loaded
from the source root without writing bytecode beside it, and run read-only.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent
ROOT = TEMPLATE.parent.parent  # the source root these tests check
TEMPLATE_REL = "os-ui/workspace-template"
SCRIPT_REL = f"{TEMPLATE_REL}/new_workspace.py"
KIT = ROOT / "os-build" / "import"
PROJECT_GIT = ROOT / "research-skills-hub/open-paper-skills/research-project-manager/scripts/project_git.py"
FIVE = ("paper-search", "paper-wiki-manager", "project-dispatch", "research-project-manager", "research-skill-installer")


def manifest(template: Path = TEMPLATE) -> dict:
    return json.loads((template / "manifest.json").read_text(encoding="utf-8"))


def not_copied(m: dict) -> List[str]:
    return [rel for group in m["not_copied"]["groups"] for rel in group["files"]]


def load_module(path: Path, name: str):
    """Import a file by path, writing no __pycache__ beside it."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        sys.modules[name] = module
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def template_files(m: dict) -> List[str]:
    """The template's own files a source needs: the script, its manifest, and every stub."""
    return [SCRIPT_REL, f"{TEMPLATE_REL}/manifest.json", *(f"{TEMPLATE_REL}/{src}" for src in m["stubs"]["files"].values())]


def make_source(base: Path, extra: Tuple[str, ...] = ()) -> Path:
    """A plain-folder source under `base`: the manifest's copies and the template's files, copied from this
    checkout by the manifest's own list (no folder walk), plus `extra` files of this checkout."""
    m = manifest()
    src = base / "source"
    for rel in [*m["copies"]["files"], *template_files(m), *extra]:
        dest = src / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, dest)
    return src


def edit_manifest(src: Path, change) -> None:
    path = src / TEMPLATE_REL / "manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def run(src: Path, *args: str, env: Optional[Dict[str, str]] = None, timeout: float = 120) -> Tuple[int, List[dict], str]:
    """Run a source's new_workspace.py with --json: (exit code, events, stderr). Every stdout line must be JSON."""
    done = subprocess.run(
        [sys.executable, "-B", str(src / SCRIPT_REL), *args, "--json"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, env=env,
    )
    events = [json.loads(line) for line in done.stdout.splitlines()]
    return done.returncode, events, done.stderr


def tree(root: Path) -> Dict[str, Tuple[str, object]]:
    """Every file and link under `root` by relative path: ("file", (bytes, executable)) or ("link", target).
    Links are never followed."""
    found: Dict[str, Tuple[str, object]] = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in list(dirnames):
            if os.path.islink(os.path.join(dirpath, name)):
                dirnames.remove(name)
                filenames.append(name)
        for name in filenames:
            path = Path(dirpath) / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                found[rel] = ("link", os.readlink(path))
            else:
                found[rel] = ("file", (path.read_bytes(), bool(path.stat().st_mode & 0o100)))
    return found


# --- Relative links in Markdown (the import kit's dangling_links logic is the model) ---

LINK_MD = re.compile(r"\]\((<[^>]+>|[^)\s]+)")
LINK_REF = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(\S+)", re.M)
LINK_HTML = re.compile(r'(?:href|src|srcset)="([^"]+)"')


def relative_links(text: str) -> List[str]:
    """Relative link targets outside fenced blocks and inline code, without anchors or queries."""
    found: List[str] = []
    fenced = False
    for line in text.split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        parts = line.split("`")
        for k in range(0, len(parts), 2):
            for pattern in (LINK_MD, LINK_REF, LINK_HTML):
                found.extend(pattern.findall(parts[k]))
    out = []
    for raw in found:
        bare = raw[1:-1] if raw.startswith("<") else raw
        if re.match(r"^[a-z][a-z0-9+.-]*:", bare, re.I) or not re.match(r"^[\w.~%-]", bare) or re.search(r"['\"]", bare):
            continue  # an address, an anchor, an absolute path, or text that only looks like a link
        path = bare.split("#", 1)[0].split("?", 1)[0]
        if path:
            out.append(unquote(path))
    return out


def workspace_paths(m: dict) -> set:
    """Every path a built workspace holds by the manifest, folders included, and the paths reached through
    each skill link."""
    files = set(m["copies"]["files"]) | set(m["stubs"]["files"]) | set(m["generated"]["files"])
    for link, target in m["links"]["files"].items():
        files.add(link)
        base = os.path.normpath(os.path.join(os.path.dirname(link), target)).replace(os.sep, "/")
        files |= {link + rel[len(base):] for rel in m["copies"]["files"] if rel.startswith(base + "/")}
    folders = {"/".join(p.split("/")[:i]) for p in files for i in range(1, p.count("/") + 1)}
    return files | folders


def dangling(rel: str, text: str, paths: set) -> List[str]:
    """The relative links of the Markdown file at workspace path `rel` that `paths` does not hold."""
    base = os.path.dirname(rel)
    out = []
    for target in relative_links(text):
        norm = os.path.normpath(os.path.join(base, target)).replace(os.sep, "/")
        if norm == ".":
            continue
        if norm == ".." or norm.startswith("../") or norm.rstrip("/") not in paths:
            out.append(norm)
    return out


# --- Git, read-only, by the reviewed rule ---------------------------------------

_LISTING: Optional[Dict[str, Tuple[str, str]]] = None


def tracked() -> Dict[str, Tuple[str, str]]:
    """Every path the source's Git index holds: path -> (mode, blob id). Skips the calling test, with the
    reason, where the source is not a Git checkout or no Git is found by the rule."""
    global _LISTING
    if _LISTING is not None:
        return _LISTING
    if not os.path.lexists(ROOT / ".git"):
        raise unittest.SkipTest("the source is not a Git checkout")
    if not PROJECT_GIT.is_file():
        raise unittest.SkipTest("the source has no project_git.py to find Git by")
    pg = load_module(PROJECT_GIT, "project_git_for_template_tests")
    command, reason = pg.locate(ROOT)
    if command is None:
        raise unittest.SkipTest(f"no Git by project_git's rule ({reason})")
    argv = [*command, *pg.guard_args(ROOT / ".git", ROOT), "ls-files", "-z", "--stage", "--", "."]
    done = subprocess.run(argv, cwd=ROOT, env=pg.git_env(), stdin=subprocess.DEVNULL, capture_output=True, timeout=pg.DEADLINE)
    if done.returncode != 0:
        raise AssertionError(f"git ls-files failed: {done.stderr.decode(errors='replace')[:400]}")
    listing: Dict[str, Tuple[str, str]] = {}
    for record in done.stdout.split(b"\0"):
        if record:
            meta, path = record.split(b"\t", 1)
            mode, oid, _stage = meta.decode().split()
            listing[path.decode("utf-8")] = (mode, oid)
    _LISTING = listing
    return listing


def blob_id(data: bytes) -> str:
    import hashlib

    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def kit_b_entries() -> List[dict]:
    """The class B entries of the import kit's manifest; skips where the kit is absent (it does not go to the
    product repository)."""
    path = KIT / "manifest.json"
    if not path.is_file():
        raise unittest.SkipTest("os-build/import/manifest.json is absent (the import kit stays in the workspace repository)")
    return [e for e in json.loads(path.read_text(encoding="utf-8"))["named"] if e["class"] == "B"]


def kit_matches(entry: dict, rel: str) -> bool:
    return rel == entry["path"] if "path" in entry else rel.startswith(entry["prefix"])
