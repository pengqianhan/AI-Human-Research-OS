#!/usr/bin/env python3
"""Make a new workspace from this template: the command-line twin of the app's New workspace.

    uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/new_workspace.py <target> [--example nanochat_cpu] [--json]
    uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/new_workspace.py --build-example-bundle <out> [--json]
    uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/new_workspace.py --refresh <workspace> [--dry-run] [--json]

Start it isolated and without bytecode (`python -I -B`): the start is the caller's, and the app must pass
both too. The script also turns bytecode writing off first thing. What it writes is what manifest.json
beside it names, and nothing else: copies of the source's files (an explicit list of files, never a
folder walk), the stubs kept in stubs/, relative links to the five shipped skills, and paper-wiki/viz.html;
with --example, also the example (below). What lies in the folder after the rename is not guarded
(README.md, Limits).

This code starts no program from the build folder and no child Python, and reads nothing from the build folder
but its own state (the folder's stat as it is made, renamed, or removed, the clean-init check of its
.git, which follows no link, and, with --example, the example's .git and files, read back without following
a link to be checked). Git is the only program the command itself starts, and on macOS, when PATH's first git
is the /usr/bin/git shim, /usr/bin/xcode-select -p, which project_git.py runs to find the developer folder's
Git. No Git runs `init`: the workspace's empty repository, and the example's, are written by project_git.py's
make_empty_repository in this process, so no Git reads a .git planted in the build folder. The one Git command
with the build folder as its working folder is `git --version`, the floor's check; under a planted .git it
started nothing on the Gits it was run with (README.md, Limits). Two files of the
source are read once each, compiled, and executed in this process, never through an import loader, so no
bytecode is read or written: research-project-manager's scripts/project_git.py (which Git, its
environment, its runner, the empty repository's writer, the clean-init check) and paper-wiki-manager's
scripts/generate_viz.py, whose functions render viz.html, as its generate_visualization chains them, from
the template's own wiki stubs in the source. The workspace's copy of each is written from the same bytes.
Every name used from them is pinned by tests/test_git.py and tests/test_render.py.

Each file is created exclusively, and never through a link at its own name; a folder on the way is not
guarded, so whoever can write the target's parent can redirect writes through a folder link (README.md,
Limits).

The source root. This script reads only the folder whose os-ui/workspace-template/ holds it, found from
its own place, never from an argument: in a checkout that is the repository root, and in the installer's
folder (PR 7) the same rule holds when that folder keeps every path the manifest names at the same
relative path, this script and its manifest included. A script whose folder is not
os-ui/workspace-template/ refuses to run.

The target may not exist yet; if it exists it must be an empty folder (hidden files count), and it may
not be the source or lie inside it. Everything is built in a new folder beside the target, named
BUILD_PREFIX plus random hex, and renamed onto the target at the end. After every failure the command
sees, and after SIGINT, SIGTERM, SIGHUP, or SIGQUIT (even back to back, even when started with them
blocked), it removes that folder, so nothing is left at the target; if the removal fails, the failed
event names the folder (`left`). Any other terminating signal (SIGKILL, SIGUSR1, SIGALRM, ...) and a power
loss leave it beside the target. A stop during a Git run is recorded and takes effect when the run has
returned, within project_git.py's deadline, so a stop never leaves Git running (a SIGKILL sent sooner than
that deadline, while Git hangs, does: README.md). The system's temporary folder is never used.

The workspace is a Git repository with no commit, on branch main: the .git a guarded `git init` with an empty
template writes, written by Python. Git is found before anything is written and finding it starts no Git, so
`no-git` writes nothing; then `git --version` holds it to the floor with the build folder as its working folder
(with --example, the two reads of the source run in the source root). No `git init`, no `git add`, no
Git-made commit, no `git config`, no name or email.

With --example, the workspace also holds the manifest's example project, a Git repository of one commit whose id
the manifest pins (README.md, "The example"). Git runs two read-only commands in the source (from a repository
only): `git rev-parse --verify --end-of-options HEAD:<source>`, the committed tree's id, and `git archive
--format=tar HEAD:<source>`, its files; in the build folder it runs nothing but `--version`. Python makes the
objects and the commit from that archive (its tree must be the committed one, example-converted otherwise, and
then the commit the pin, example-commit otherwise), writes the bundle (a pack with
no deltas), and is the bundle's only reader, also of a bundle at the manifest's place where the source has no
repository. It writes the example's objects (loose), its ref, its files, and its index, and checks every object
file by its content, the tree rule, the .git allowlist, and the files against the pinned commit, after the
checkout and again just before the rename. Its registration (the portfolio row, the index bullet, the
.gitignore line) and the idea's bullet are stub editions, byte for byte what `research-project-manager adopt`
writes (check_workspace.py proves it with the real adopt). --build-example-bundle writes that bundle to a new
file, created exclusively from the bytes in memory, for the installer.

--refresh <workspace> makes each file the manifest names under copies equal to the source's (bytes and the
executable bit) in an existing workspace, and changes nothing else: never a stub, the example or its idea file,
the generated file, a link, anything under a .git, or a file the manifest does not name (README.md, "Refresh a
workspace"). It starts no program and executes no source file. The workspace is the person's own: a process
writing it while the refresh runs is outside the claim. Against what is in it when the refresh starts, nothing
is written outside it: a link at a copy's name or at a folder on the way is refused, never followed. A look
pass reads every source and looks at every copy's place before anything is written; then each changed or
missing copy is written as a new file beside its name and renamed onto it, so a stop or a kill of the process
leaves the name holding the old file or the new one (nothing is claimed about a power loss), and each is
reported as it lands. An unchanged copy is never written. --dry-run is the look pass
alone.

Output is data, not sentences (the screen's words belong to the app): one event per line, JSON with
--json (ASCII, every control character escaped), else the same fields as tokens with every character that
is not printable, and the backslash, escaped. The events, the step names, and the fixed reason codes are
listed in README.md. The exit status agrees with the last event: 0 after `done`, 1 after `failed`, which
every failure prints, a fault of the command's own included; from the moment the build has ended, a stop
changes neither (where the platform can block signals; Windows has not run). A usage error exits 2
(argparse's own message).

Standard library only, Python 3.12.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True  # first thing: whatever the start, no bytecode is written by this process

import argparse  # noqa: E402
import errno  # noqa: E402
import hashlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import secrets  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import stat  # noqa: E402
import struct  # noqa: E402
import tarfile  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
import types  # noqa: E402
import zlib  # noqa: E402
from contextlib import contextmanager  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Callable, Dict, List, Optional, Tuple  # noqa: E402

FORMAT = 1
TEMPLATE_DIR = ("os-ui", "workspace-template")  # where this script sits below the source root
BUILD_PREFIX = ".new-workspace-"  # the folder built beside the target, before it is renamed onto it
STEPS = ("read-manifest", "check-target", "find-git", "git-init", "copy-files", "write-stubs", "make-links", "render-viz",
         "move-into-place")
EXAMPLE_STEPS = ("read-manifest", "check-target", "find-git", "git-init", "example-commit", "example-checkout", "copy-files",
                 "write-stubs", "make-links", "render-viz", "move-into-place")
BUNDLE_STEPS = ("read-manifest", "check-target", "find-git", "example-commit", "example-checkout", "move-into-place")
REFRESH_STEPS = ("read-manifest", "check-target", "compare", "write")  # a dry run ends after compare
REFRESH_PREFIX = ".new-workspace-refresh-"  # a copy's new file, beside its name until renamed onto it
MARKERS = ("AGENTS.md", "os-harness/harness.py", "os-ui/generator/generate.py")  # a workspace, as the app tells one
# research-project-manager's guarded Git, used as it is (the manifest must copy it).
GIT_MODULE = "research-skills-hub/open-paper-skills/research-project-manager/scripts/project_git.py"
GIT_NAMES = ("find_git", "git_env", "guard_args", "locate", "make_empty_repository", "clean_init_problem_at", "_run", "_Small",
             "_Stop", "DEADLINE", "MIN_GIT")
# The example (README.md, "The example").
EXAMPLE_REF = "refs/heads/main"
TAR_CAP = 64 << 20  # bytes of `git archive` output: the example's is about 1.5 MiB
BUNDLE_CAP = 64 << 20  # bytes of a bundle file read from the source: the example's is about 0.6 MiB
OBJECTS_CAP = 64 << 20  # bytes of objects, inflated, in a bundle or a .git: the example's are about 1.5 MiB
OBJECT_COUNT_CAP = 1 << 16  # objects in a bundle, members in an archive: the example has 88 of each
TREE_DEPTH_CAP = 256  # names in an example's path: the example's deepest is 5
DECIMAL = re.compile(rb"0|[1-9][0-9]*")  # an object header's length, as Git writes it: no sign, no leading zero
HEX40 = re.compile(r"[0-9a-f]{40}")
AUTHOR = re.compile(r"[^<>\n\0]+ <[^<>\n\0]+>")
DATE = re.compile(r"[0-9]+ [+-][0-9]{4}")
TREE_MODES = {("040000", "tree"), ("100644", "blob")}  # the example holds folders and non-executable files only
HEAD_MAIN = b"ref: refs/heads/main\n"
# project_git's fixed reasons, as this command's reason codes.
GIT_REASONS = {"git-not-found": "no-git", "git-too-old": "git-too-old", "timed-out": "git-timed-out", "failed": "git-failed"}
# What each generated path is rendered by; the manifest may name only these.
RENDERERS = {
    "paper-wiki/viz.html": "research-skills-hub/open-paper-skills/paper-wiki-manager/scripts/generate_viz.py",
}
RENDERER_NAMES = ("_walk_concepts", "_build_graph", "_load_localized_notes", "_render_html")
BUNDLE_NAME = "Paper Wiki"  # generate_viz.py main()'s --bundle-name default
# The signals that stop a build, its build folder removed: each handled as a stop, where the platform has it.
STOP_SIGNALS = tuple(getattr(signal, name) for name in ("SIGINT", "SIGTERM", "SIGHUP", "SIGQUIT") if hasattr(signal, name))
CAN_BLOCK = hasattr(signal, "pthread_sigmask")  # POSIX: block all of them in one call
# A manifest name: each component of these characters, not ending with "." (".." only as a link target's lead).
NAME = re.compile(r"[A-Za-z0-9._-]+")
# Windows device names, refused as a component in any case and with any extension ("con.md", "NUL", "com1.txt").
DEVICES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}
# The errors by which the OS says links cannot be made here; only these take the copy fallback.
NO_LINKS = {errno.EPERM, getattr(errno, "ENOTSUP", -1), getattr(errno, "EOPNOTSUPP", -1), getattr(errno, "ENOSYS", -1)}
WINDOWS_NO_PRIVILEGE = 1314  # ERROR_PRIVILEGE_NOT_HELD: a link needs Developer Mode or the right
O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
O_NONBLOCK = getattr(os, "O_NONBLOCK", 0)  # opening a FIFO swapped in returns at once; fstat then refuses it
O_BINARY = getattr(os, "O_BINARY", 0)


class Refused(Exception):
    """A fixed reason code and its data; never a sentence."""

    def __init__(self, reason: str, **detail: object):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


class Interrupted(BaseException):
    """SIGTERM, SIGHUP, or SIGQUIT, turned into an exception so that the build folder is removed."""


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
    """Why `rel` is not a relative POSIX path of manifest names, or None. A name is ASCII letters, digits,
    ".", "_", and "-", not ending with "."; so destinations need compare only lower-cased, as a
    case-folding file system compares such names."""
    if not isinstance(rel, str) or not rel or "\0" in rel or "\\" in rel:
        return "not-a-path"
    if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        return "absolute"
    parts = rel.split("/")
    if ".." in parts:
        return "dotdot"
    if any(p in ("", ".") for p in parts):
        return "not-a-path"
    if any(not NAME.fullmatch(p) or p.endswith(".") or p.split(".")[0].lower() in DEVICES for p in parts):
        return "not-a-name"
    if any(p.lower() == ".git" for p in parts):
        return "git-path"  # nothing is ever read from or written into a .git
    return None


def _within(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def check_source(root: Path, rel: str) -> Path:
    """The source file `rel` names: a relative path of plain names, whose real path is its own spelling under
    the source root (so neither it nor any folder on the way is a link), a regular file. Refused otherwise;
    nothing is read here."""
    problem = path_problem(rel)
    if problem:
        raise Refused("bad-manifest", entry=rel, rule=problem)
    path = root.joinpath(*rel.split("/"))
    if os.path.islink(path):
        raise Refused("bad-manifest", entry=rel, rule="link")
    real = os.path.realpath(path)
    if not _within(real, str(root)):
        raise Refused("bad-manifest", entry=rel, rule="outside")
    if real != str(path):
        raise Refused("bad-manifest", entry=rel, rule="link-in-path")  # a folder on the way is a link
    if not os.path.lexists(path):
        raise Refused("bad-manifest", entry=rel, rule="missing")
    if not path.is_file():
        raise Refused("bad-manifest", entry=rel, rule="not-a-file")
    return path


@dataclass
class Example:
    """The manifest's example: where its committed folder is in the source, where it goes in a workspace, where a
    source with no repository keeps its bundle, the pinned commit and the constants it is made with, and what a
    workspace with it gets besides (the idea's copy, and stub editions in place of stubs)."""

    name: str
    source: str
    path: str
    bundle: str
    commit: str
    author: str
    date: str
    message: str
    copies: Dict[str, str]  # workspace path -> its source, relative to the template folder
    editions: Dict[str, str]  # workspace path of a stub -> its edition, relative to the template folder


@dataclass
class Plan:
    """What one workspace gets, checked whole before anything is written."""

    root: Path
    copies: List[str] = field(default_factory=list)
    stubs: Dict[str, str] = field(default_factory=dict)  # workspace path -> source path (root-relative)
    links: Dict[str, str] = field(default_factory=dict)  # workspace path -> link target
    generated: List[str] = field(default_factory=list)
    read: Dict[str, Tuple[bytes, bool]] = field(default_factory=dict)  # source files read once: executed and copied
    example: Optional[Example] = None  # set only when the command asks for the example


def _section(data: dict, name: str, key: str, kind: type):
    section = data.get(name)
    value = section.get(key) if isinstance(section, dict) else None
    if not isinstance(value, kind):
        raise Refused("bad-manifest", entry=name, rule="shape")
    return value


def read_example(data: dict) -> Example:
    """The manifest's example section, by its shape alone: its files are checked only when a command asks for the
    example, so a source without them still builds a workspace without it."""
    section = data.get("example")
    keys = ("name", "source", "path", "bundle", "commit", "author", "date", "message")
    if (not isinstance(section, dict) or any(not isinstance(section.get(k), str) for k in keys)
            or not isinstance(section.get("copies"), dict) or not isinstance(section.get("stubs"), dict)):
        raise Refused("bad-manifest", entry="example", rule="shape")
    if (not NAME.fullmatch(section["name"]) or not HEX40.fullmatch(section["commit"]) or not AUTHOR.fullmatch(section["author"])
            or not DATE.fullmatch(section["date"]) or "\0" in section["message"]):
        raise Refused("bad-manifest", entry="example", rule="shape")
    paths = [section["source"], section["path"], section["bundle"], *section["copies"], *section["copies"].values(), *section["stubs"],
             *section["stubs"].values()]
    for rel in paths:
        problem = path_problem(rel)
        if problem:
            raise Refused("bad-manifest", entry=rel if isinstance(rel, str) else "example", rule=problem)
    return Example(section["name"], section["source"], section["path"], section["bundle"], section["commit"],
                   section["author"], section["date"], section["message"], dict(section["copies"]), dict(section["stubs"]))


def read_plan(script: Path, example: Optional[str] = None, bundle: bool = False) -> Plan:
    """The manifest beside `script`, every entry checked; Refused on the first problem. With `example` (its name),
    the example's copies and stub editions are checked and planned too; with `bundle`, the example is planned for
    the bundle-building command alone."""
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
    if GIT_MODULE not in plan.copies:
        raise Refused("bad-manifest", entry=GIT_MODULE, rule="git-module-not-copied")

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

    ex = read_example(data)
    if example is not None and example != ex.name:
        raise Refused("unknown-example")
    extra: List[str] = []
    if example is not None and not bundle:
        for src in ex.copies.values():
            check_source(root, f"{template_rel}/{src}")
        for dest, src in ex.editions.items():
            if dest not in plan.stubs:
                raise Refused("bad-manifest", entry=dest, rule="edition-not-a-stub")
            check_source(root, f"{template_rel}/{src}")
            plan.stubs[dest] = f"{template_rel}/{src}"
        for dest, src in ex.copies.items():  # written as a stub is, from its source in this folder
            if dest in plan.stubs:
                raise Refused("bad-manifest", entry=dest, rule="duplicate")
            plan.stubs[dest] = f"{template_rel}/{src}"
        extra = [ex.path]
    if example is not None or bundle:
        plan.example = ex

    _check_destinations(plan, extra)
    return plan


def _folders(paths) -> set:
    return {"/".join(rel.split("/")[:i]) for rel in paths for i in range(1, rel.count("/") + 1)}


def _check_destinations(plan: Plan, extra: List[str] = ()) -> None:
    """Every workspace path: manifest names, written once, and never inside another written path, each
    compared lower-cased, as a case-folding file system compares manifest names. `extra` holds the example's
    folder, which no other path may lie in or hold."""
    seen: Dict[str, str] = {}  # lower-cased -> as written
    for paths in (plan.copies, plan.stubs, plan.links, plan.generated, extra):
        for rel in paths:
            problem = path_problem(rel)
            if problem:
                raise Refused("bad-manifest", entry=rel, rule=problem)
            if rel.lower() in seen:
                raise Refused("bad-manifest", entry=rel, rule="duplicate")
            seen[rel.lower()] = rel
    lowered_folders = {f.lower() for f in _folders(seen.values())}
    for key in sorted(set(seen) & lowered_folders):
        raise Refused("bad-manifest", entry=seen[key], rule="file-and-folder")  # a path under a link included
    copied_folders = _folders(plan.copies)
    for rel, target in plan.links.items():
        if link_target(rel, target) not in copied_folders:  # a folder of copies, in exactly its spelling
            raise Refused("bad-manifest", entry=rel, rule="link-target")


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


def read_source(root: Path, rel: str) -> Tuple[bytes, bool]:
    """A checked source file's bytes and whether it is executable, opened without following a link."""
    path = root.joinpath(*rel.split("/"))
    try:
        fd = os.open(path, os.O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_BINARY)
    except OSError as exc:
        raise Refused("bad-source", rule="unreadable", entry=rel, os_reason=exc.strerror or str(exc))
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise Refused("bad-manifest", entry=rel, rule="not-a-file")
        chunks = []
        while True:
            chunk = os.read(fd, 1 << 20)
            if not chunk:
                break
            chunks.append(chunk)
    except OSError as exc:
        raise Refused("bad-source", rule="unreadable", entry=rel, os_reason=exc.strerror or str(exc))
    finally:
        os.close(fd)
    return b"".join(chunks), bool(info.st_mode & stat.S_IXUSR)


def exec_source(plan: Plan, rel: str, rule: str, names: Tuple[str, ...]) -> types.ModuleType:
    """A source file of the manifest's copies, read once, compiled, and executed as a new module: never an
    import loader, so no bytecode is read or written, and its copy is written from the same bytes.
    `__file__` is its source path, so files it reads beside itself come from the source."""
    path = check_source(plan.root, rel)
    data, executable = read_source(plan.root, rel)
    name = f"{Path(rel).stem}_for_new_workspace_{secrets.token_hex(4)}"
    module = types.ModuleType(name)
    module.__file__ = str(path)
    try:
        code = compile(data, str(path), "exec", dont_inherit=True)
        sys.modules[name] = module  # a dataclass looks its module up while its class is made
        try:
            exec(code, module.__dict__)
        finally:
            sys.modules.pop(name, None)
    except Interrupted:
        raise
    except BaseException as exc:  # an exit, or a KeyboardInterrupt the file raised itself (SIGINT is a stop here)
        raise Refused("bad-source", rule=rule, entry=rel, error=type(exc).__name__)
    missing = [n for n in names if not hasattr(module, n)]
    if missing:
        raise Refused("bad-source", rule=rule, entry=rel, missing=missing[0])
    plan.read[rel] = (data, executable)
    return module


# --- The target ------------------------------------------------------------------


def cannot_write(exc: OSError) -> Refused:
    return Refused("cannot-write", os_reason=exc.strerror or str(exc), errno=errno.errorcode.get(exc.errno or 0, ""))


def identity(info: os.stat_result) -> Tuple[int, int]:
    return info.st_dev, info.st_ino


def inside(target: Path, root: Path) -> bool:
    """Whether `target` is the source root or lies below it, by (device, inode) of the target and of each
    folder above it, so that a spelling in another case on a case-folding volume is recognised too."""
    try:
        source = identity(os.stat(root))
    except OSError:
        return True  # a source that cannot be looked at counts as containing the target
    for folder in (target, *target.parents):
        try:
            if identity(os.stat(folder)) == source:
                return True
        except FileNotFoundError:
            continue  # the target itself may not exist yet
        except OSError:
            return True
    return False


def enclosing_repository(folder: Path) -> Optional[Path]:
    """The nearest folder at or above `folder` holding a `.git` entry, by the file system alone (no Git runs)."""
    for candidate in (folder, *folder.parents):
        if os.path.lexists(candidate / ".git"):
            return candidate
    return None


def check_target(raw: str, root: Path) -> Tuple[Path, bool, List[dict]]:
    """(the target with its parent's real path, whether it exists as an empty folder, notes); Refused when
    it cannot be one."""
    given = Path(os.path.abspath(raw))
    if not given.name:
        raise Refused("no-parent")  # the top of the file system
    try:
        if not stat.S_ISDIR(os.stat(given.parent).st_mode):
            raise Refused("no-parent")
    except (FileNotFoundError, NotADirectoryError):
        raise Refused("no-parent")
    except OSError as exc:
        raise cannot_write(exc)
    target = Path(os.path.realpath(given.parent)) / given.name
    if inside(target, root):
        raise Refused("target-inside-source")
    try:
        info = os.lstat(target)
    except FileNotFoundError:
        existed = False
    except OSError as exc:
        raise cannot_write(exc)
    else:
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise Refused("not-a-folder")
        try:
            if os.listdir(target):  # hidden files count
                raise Refused("not-empty")
        except OSError as exc:
            raise cannot_write(exc)
        existed = True
    notes = []
    repository = enclosing_repository(target.parent)
    if repository is not None:
        notes.append({"code": "inside-git-repository", "path": str(repository)})
    return target, existed, notes


# --- Building beside the target ------------------------------------------------------


def build_name() -> str:
    return BUILD_PREFIX + secrets.token_hex(8)


def block_stops() -> List[int]:
    """Block the stop signals in one call where the platform can; the mask before, to restore."""
    return list(signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)) if CAN_BLOCK else []


def drop_pending_stops() -> None:
    """Discard every pending stop signal: a signal ignored while pending is discarded (POSIX)."""
    if not CAN_BLOCK:
        return
    for sig in set(signal.sigpending()) & set(STOP_SIGNALS):
        previous = signal.signal(sig, signal.SIG_IGN)
        signal.signal(sig, previous)


@contextmanager
def signals_held(defer: bool = False):
    """The stop signals held while the block runs. Where the platform can block signals, all are blocked in
    one call and the mask before is restored afterwards, so signals blocked before stay blocked; elsewhere
    (Windows) their handlers are swapped, main thread only. A stop that arrives is dropped, or, with
    `defer`, delivered once the block has ended, as Interrupted."""
    if CAN_BLOCK:
        before = block_stops()
        try:
            yield
        finally:
            if not defer:
                drop_pending_stops()
            signal.pthread_sigmask(signal.SIG_SETMASK, before)  # a deferred stop is delivered here
        return
    caught: List[int] = []
    handler = (lambda signum, frame: caught.append(signum)) if defer else signal.SIG_IGN
    saved = {}
    try:
        for sig in STOP_SIGNALS:
            saved[sig] = signal.signal(sig, handler)
    except ValueError:  # not the main thread
        pass
    try:
        yield
    finally:
        for sig, previous in saved.items():
            signal.signal(sig, previous)
    if caught:
        raise Interrupted()


@contextmanager
def stops_deferred():
    """A Git run with the stops recorded, not raised, and raised as Interrupted once it has returned. So a stop
    can never leave Git started but not yet held by project_git's runner, which ends it at its deadline: the
    stop waits for the run, at most that deadline. Handlers are swapped, the mask is left alone: Git would
    inherit a blocked or an ignored signal, while a Python handler becomes the default again at exec."""
    caught: List[int] = []
    saved = {}
    try:
        for sig in STOP_SIGNALS:
            saved[sig] = signal.signal(sig, lambda signum, frame: caught.append(signum))
    except ValueError:  # not the main thread
        pass
    try:
        yield
    finally:
        for sig, previous in saved.items():
            signal.signal(sig, previous)
        if caught:
            block_stops()
            raise Interrupted()


class BuildFolder:
    """The folder everything is written into, beside the target; removed on failure, only if it is still the
    folder made."""

    def __init__(self, parent: Path):
        self.path = parent / build_name()
        try:
            os.mkdir(self.path, 0o700)  # private to its owner while it is built
        except OSError as exc:
            raise cannot_write(exc)
        try:
            self.ident = identity(os.lstat(self.path))
        except BaseException as exc:  # made, but not yet known by identity: the empty folder goes now
            try:
                os.rmdir(self.path)
            except OSError:
                pass
            if isinstance(exc, OSError):
                raise cannot_write(exc)
            raise

    def landed(self, target: Path) -> bool:
        """Whether the rename onto the target completed: the build name is gone and the target is this folder."""
        try:
            return not os.path.lexists(self.path) and identity(os.lstat(target)) == self.ident
        except OSError:
            return False

    def remove(self) -> Optional[str]:
        """Remove the folder if it is still the one made; the path when a folder made here is left after it."""
        try:
            info = os.lstat(self.path)
        except OSError:
            return None
        if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode) and identity(info) == self.ident:
            shutil.rmtree(self.path, ignore_errors=True)
            try:
                if identity(os.lstat(self.path)) == self.ident:
                    return str(self.path)  # the removal failed, in part or whole
            except OSError:
                pass
        return None


def write_new(folder: Path, rel: str, data: bytes, executable: bool) -> None:
    """A new file at `rel` inside the build folder, never one already there and never through a link at its
    name; the mode follows the umask, as any new file does."""
    path = folder.joinpath(*rel.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | O_NOFOLLOW | O_BINARY, 0o755 if executable else 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def copy_files(plan: Plan, folder: Path, pairs: List[Tuple[str, str]]) -> None:
    for src, dest in pairs:
        if src not in plan.read:
            plan.read[src] = read_source(plan.root, src)  # each source read once; its bytes are what is copied
        data, executable = plan.read[src]
        try:
            write_new(folder, dest, data, executable)
        except OSError as exc:
            raise cannot_write(exc)


def make_link(target: str, path: Path) -> None:
    os.symlink(target, path, target_is_directory=True)


def links_cannot_be_made(exc: OSError) -> bool:
    """The OS saying that links cannot be made here (no privilege, or a file system without links)."""
    return getattr(exc, "winerror", None) == WINDOWS_NO_PRIVILEGE or exc.errno in NO_LINKS


def make_links(plan: Plan, folder: Path) -> Tuple[List[str], List[str]]:
    """(linked, copied): each skill link, or, only where the OS says links cannot be made here, the skill's
    copies at its path. Any other error, "exists" and "no such" among them, is cannot-write."""
    linked, copied = [], []
    for rel, target in sorted(plan.links.items()):
        path = folder.joinpath(*rel.split("/"))
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            make_link(target, path)
            linked.append(rel)
            continue
        except OSError as exc:
            if not links_cannot_be_made(exc):
                raise cannot_write(exc)
        base = link_target(rel, target)
        copy_files(plan, folder, [(c, rel + c[len(base):]) for c in plan.copies if c.startswith(base + "/")])
        copied.append(rel)
    return linked, copied


def render_input(plan: Plan, rel: str) -> Path:
    """The folder `rel`'s wiki is rendered from: the template's own stubs for it in the source, held to the
    manifest's stub list. Each stub written under the wiki's folder must have its source at the same path
    under stubs/; that folder must hold exactly those files, each a regular file (no link, no FIFO, nothing
    else) with the bytes copied into the workspace. Nothing is read from the build folder."""
    wiki = os.path.dirname(rel)
    template = "/".join(TEMPLATE_DIR)
    expected: Dict[str, str] = {}
    for dest, src in plan.stubs.items():
        if dest.startswith(wiki + "/"):
            if src != f"{template}/stubs/{dest}":
                raise Refused("bad-manifest", entry=dest, rule="render-input")
            expected[dest[len(wiki) + 1:]] = src
    base = plan.root.joinpath(*template.split("/"), "stubs", *wiki.split("/"))
    found = set()
    for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
        for name in [*dirnames, *filenames]:
            path = Path(dirpath) / name
            kind = os.lstat(path).st_mode
            if stat.S_ISDIR(kind):
                continue
            entry = path.relative_to(base).as_posix()
            if not stat.S_ISREG(kind):
                raise Refused("bad-source", rule="render-input", entry=f"{template}/stubs/{wiki}/{entry}")
            found.add(entry)
    for entry in sorted(found ^ set(expected)):
        raise Refused("bad-source", rule="render-input", entry=f"{template}/stubs/{wiki}/{entry}")
    for entry, src in sorted(expected.items()):
        if src not in plan.read or read_source(plan.root, src)[0] != plan.read[src][0]:
            raise Refused("bad-source", rule="render-input", entry=src)
    return base


def render(plan: Plan, viz: types.ModuleType, folder: Path) -> None:
    """paper-wiki/viz.html, in this process, by the source's generate_viz.py (read once), from the template's
    own wiki stubs (render_input): its functions as its generate_visualization chains them, with the bundle
    name its main uses, and the text encoded as that function's write_text writes it on this platform.
    Written with write_new."""
    for rel in plan.generated:
        wiki = render_input(plan, rel)
        try:
            concepts = viz._walk_concepts(wiki)
            graph = viz._build_graph(concepts)
            graph["localizedNotes"] = viz._load_localized_notes(wiki, set(graph["bodies"]))
            html = viz._render_html(BUNDLE_NAME, graph)
        except Interrupted:
            raise
        except BaseException as exc:  # an exit or a KeyboardInterrupt the renderer raised itself counts too
            traceback.print_exc(file=sys.stderr)  # for the log only
            raise Refused("render-failed", path=rel, error=type(exc).__name__)
        try:
            write_new(folder, rel, html.replace("\n", os.linesep).encode("utf-8"), False)
        except OSError as exc:
            raise cannot_write(exc)


# --- Git: research-project-manager's guarded rule, used as it is ---------------------------
#
# Each project_git name used here, the private runner (_run, _Small, _Stop) included, is pinned
# by name and call shape in tests/test_git.py, so a change to project_git.py fails that test
# before it can change what this file does. Each guard lives in project_git.py and is
# reviewed there (its docstring, items 1-10 of os-build/step3-split-and-git.md section 5.6).


def _log(line: str) -> None:
    """Git's stderr and the clean check's findings: for the log only, never a result."""
    sys.stderr.write(line.rstrip("\n") + "\n")


def load_git(plan: Plan) -> types.ModuleType:
    return exec_source(plan, GIT_MODULE, "git-module", GIT_NAMES)


def load_renderer(plan: Plan) -> types.ModuleType:
    return exec_source(plan, RENDERERS["paper-wiki/viz.html"], "renderer-module", RENDERER_NAMES)


def find_git(pg) -> List[str]:
    """The Git to run, by the rule alone: no Git process starts (on macOS, when PATH's first git is the
    /usr/bin/git shim, only /usr/bin/xcode-select -p runs). None is `no-git`, before anything is written."""
    with stops_deferred():
        found = pg.find_git(pg.git_env(), timeout=pg.DEADLINE)
    if found is None:
        raise Refused("no-git")
    return [found]


def git_refused(pg, reason: str) -> Refused:
    if reason == "git-too-old":
        return Refused("git-too-old", floor=f"{pg.MIN_GIT[0]}.{pg.MIN_GIT[1]}")
    return Refused(GIT_REASONS.get(reason, "git-failed"))


def git_init(pg, git: List[str], folder: Path) -> None:
    """`git --version` (the floor), within project_git's deadline and with the build folder as its working folder,
    then the empty repository Python writes (write_repository: no Git runs init) and its clean-init check."""
    with stops_deferred():
        command, reason = pg.locate(folder, git=git, deadline=pg.DEADLINE, log=_log)
    if command is None:
        raise git_refused(pg, reason)
    write_repository(pg, folder)


def write_repository(pg, folder: Path) -> None:
    """project_git's make_empty_repository in `folder`, then the check that .git holds only what a clean init writes.
    A .git or an entry already in the way is git-not-clean, as is what the check refuses; any other refusal of the OS
    is cannot-write. The stops are deferred across the write as across a Git run: a second layer (a stop raised in it
    would leave a half-written .git in the build folder, which the cleanup removes anyway; no test fails without it)."""
    problem, refused = "", None
    with stops_deferred():
        try:
            problem = pg.make_empty_repository(folder)
        except OSError as exc:
            refused = exc
    if refused is not None:
        raise cannot_write(refused)
    if problem:
        _log(f"empty repository: {problem}")
        raise Refused("git-not-clean")
    check_git(pg, folder)


def check_git(pg, folder: Path) -> None:
    problem = pg.clean_init_problem_at(folder / ".git")
    if problem:
        _log(f"git init: not what a clean init writes: {problem}")
        raise Refused("git-not-clean")


class _Capped:
    """A Git run's stdout, kept whole up to `cap` bytes; past the cap project_git's runner ends the run, which
    then fails (git-failed). _Small's 4 KiB is too small for the example's archive."""

    def __init__(self, cap: int):
        self.cap = cap
        self.data = bytearray()

    def __call__(self, chunk: bytes) -> bool:
        self.data += chunk
        return len(self.data) <= self.cap


def run_git(pg, git: List[str], repo: Path, args: List[str], sink, step: str) -> None:
    """One guarded Git run on `repo` (`--git-dir=<repo>/.git --work-tree=<repo>` and project_git's guard
    arguments), with `repo` as its working folder and its own deadline, the stops deferred across it as
    git_init's are."""
    until = time.monotonic() + pg.DEADLINE
    stopped = None
    with stops_deferred():
        try:
            pg._run([*git, *pg.guard_args(repo / ".git", repo), *args], repo, pg.git_env(), until, sink, step, _log)
        except pg._Stop as stop:
            stopped = stop.reason
    if stopped is not None:
        raise git_refused(pg, stopped)


def init_repo(pg, git: List[str], folder: Path) -> None:
    """The example's empty repository in `folder`, made here first, as for the workspace (write_repository).
    `git` is not used: no Git runs there."""
    write_repository(pg, folder)


# --- The example: one commit, pinned, from the source's committed tree or a bundle ----------------
#
# With the example, Git runs two read-only commands in the source (`rev-parse --verify --end-of-options
# HEAD:<source>` and `archive --format=tar HEAD:<source>`, from a repository only) and nothing in the build folder
# but `--version`. Python makes the objects and the commit from the archive, holds its tree to the committed one,
# writes the bundle, and is the bundle's only reader; it writes the example's objects (loose),
# its ref, its files, and its index, each with write_new, and checks every object file by its content, after
# the checkout and again just before the rename.


def object_id(kind: bytes, body: bytes) -> str:
    return hashlib.sha1(kind + b" %d\0" % len(body) + body).hexdigest()


def commit_body(tree: str, ex: Example) -> bytes:
    """The example's one commit, from its tree and the manifest's constants: byte for byte what `git commit-tree`
    writes for them, with no parent."""
    who = ex.author.encode("utf-8") + b" " + ex.date.encode("ascii")
    return b"tree " + tree.encode("ascii") + b"\nauthor " + who + b"\ncommitter " + who + b"\n\n" + ex.message.encode("utf-8")


def example_commit_id(tree: str, ex: Example) -> str:
    return object_id(b"commit", commit_body(tree, ex))


def tree_rule(entries: List[Tuple[str, str, str]]) -> None:
    """Each (path below the example, mode, type): a folder or a non-executable file (no link, executable, or
    gitlink), a path of manifest names (so no .git) at most TREE_DEPTH_CAP names deep that is not .env in any
    case, and no two paths equal lower-cased. Refused (example-tree) otherwise. A name holding "/" is refused
    where trees are parsed. Every walk down a tree takes this rule before it descends, so the depth cap bounds
    the walk (Python's own recursion limit is 1,000)."""
    seen = set()
    for rel, mode, kind in entries:
        if ((mode, kind) not in TREE_MODES or path_problem(rel) or rel.count("/") >= TREE_DEPTH_CAP
                or any(part.lower() == ".env" for part in rel.split("/")) or rel.lower() in seen):
            raise Refused("example-tree", entry=rel, mode=mode)
        seen.add(rel.lower())


def tree_bytes(items: List[Tuple[bytes, bytes, str]]) -> bytes:
    """A tree object's bytes from (mode, name, id), in Git's order (a folder's name sorts as if it ended in /)."""
    order = sorted(items, key=lambda item: item[1] + (b"/" if item[0] == b"40000" else b""))
    return b"".join(mode + b" " + name + b"\0" + bytes.fromhex(oid) for mode, name, oid in order)


def files_from_tar(data: bytes) -> Dict[str, bytes]:
    """The example's files from `git archive --format=tar`'s output, read from memory and never extracted: only
    regular files and folders. A file with an execute bit, a link, or any other member is refused (example-tree),
    as is a name given twice or more than OBJECT_COUNT_CAP members, and every path is held to the tree rule."""
    files: Dict[str, bytes] = {}
    entries: List[Tuple[str, str, str]] = []
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
            for member in tar:
                name = member.name
                if len(entries) >= OBJECT_COUNT_CAP:
                    raise Refused("example-tree", entry=name, mode="")
                if member.isdir():
                    entries.append((name, "040000", "tree"))
                    continue
                if member.issym() or member.islnk():
                    raise Refused("example-tree", entry=name, mode="120000")
                if not member.isreg():
                    raise Refused("example-tree", entry=name, mode=f"tar-{member.type.decode('ascii', 'replace')}")
                if member.mode & 0o111:
                    raise Refused("example-tree", entry=name, mode="100755")
                if name in files:
                    raise Refused("example-tree", entry=name, mode="100644")
                handle = tar.extractfile(member)
                files[name] = handle.read() if handle is not None else b""
                entries.append((name, "100644", "blob"))
    except tarfile.TarError:
        raise Refused("example-tree", entry="", mode="tar")
    tree_rule(entries)
    return files


def objects_for(files: Dict[str, bytes], ex: Example) -> Tuple[str, str, Dict[str, Tuple[bytes, bytes]]]:
    """(the top tree's id, the commit's id, every object): each file a blob, each folder a tree in Git's form, and
    the commit the manifest's constants make for the top tree. A path both a file and a folder is refused
    (example-tree). Callers pass paths the tree rule has held to TREE_DEPTH_CAP, which bounds the recursion."""
    objects: Dict[str, Tuple[bytes, bytes]] = {}
    top: dict = {}
    for rel, data in files.items():
        node = top
        parts = rel.split("/")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
            if not isinstance(node, dict):
                raise Refused("example-tree", entry=rel, mode="100644")
        if parts[-1] in node:
            raise Refused("example-tree", entry=rel, mode="100644")
        node[parts[-1]] = data

    def tree_of(node: dict) -> str:
        items = []
        for name, value in node.items():
            if isinstance(value, dict):
                items.append((b"40000", name.encode("utf-8"), tree_of(value)))
            else:
                blob = object_id(b"blob", value)
                objects[blob] = (b"blob", value)
                items.append((b"100644", name.encode("utf-8"), blob))
        body = tree_bytes(items)
        tree = object_id(b"tree", body)
        objects[tree] = (b"tree", body)
        return tree

    tree = tree_of(top)
    body = commit_body(tree, ex)
    commit = object_id(b"commit", body)
    objects[commit] = (b"commit", body)
    return tree, commit, objects


PACK_TYPES = {b"commit": 1, b"tree": 2, b"blob": 3}
PACK_KINDS = {number: kind for kind, number in PACK_TYPES.items()}


def bundle_header(commit: str) -> bytes:
    return b"# v2 git bundle\n" + commit.encode("ascii") + b" " + EXAMPLE_REF.encode("ascii") + b"\n\n"


def write_bundle(commit: str, objects: Dict[str, Tuple[bytes, bytes]]) -> bytes:
    """The example's bundle: the v2 header of exactly refs/heads/main at `commit`, then a version-2 pack of the
    objects with no deltas, in a fixed order (the commit, then the trees by id, then the blobs by id): per object
    its type-and-size header and one zlib stream, then the pack's SHA-1."""
    order = ([commit] + sorted(oid for oid, (kind, _) in objects.items() if kind == b"tree")
             + sorted(oid for oid, (kind, _) in objects.items() if kind == b"blob"))
    parts = [b"PACK", struct.pack(">II", 2, len(order))]
    for oid in order:
        kind, body = objects[oid]
        size = len(body)
        byte = (PACK_TYPES[kind] << 4) | (size & 0x0F)
        size >>= 4
        head = bytearray()
        while size:
            head.append(byte | 0x80)
            byte = size & 0x7F
            size >>= 7
        head.append(byte)
        parts += [bytes(head), zlib.compress(body)]
    pack = b"".join(parts)
    return bundle_header(commit) + pack + hashlib.sha1(pack).digest()


def bad_pack(what: str) -> Refused:
    _log(f"example: bundle: {what}")
    return Refused("example-bundle", rule="pack")


def _pack_object_header(pack, at: int, end: int) -> Tuple[bytes, int, int]:
    """(type, size, where the zlib stream starts) of the pack object at `at`: a commit, a tree, or a blob only, its
    size written in as few bytes as write_bundle writes it (no trailing group of zero bits)."""
    if at >= end:
        raise bad_pack("cut short")
    byte = pack[at]
    at += 1
    number, size, shift = (byte >> 4) & 7, byte & 0x0F, 4
    while byte & 0x80:
        if at >= end or shift > 35:
            raise bad_pack("an object's size header too long or cut short")
        byte = pack[at]
        at += 1
        size |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x7F and not byte & 0x80:
            raise bad_pack("an object's size header longer than its size needs")
    if number not in PACK_KINDS:
        raise bad_pack(f"an object of type {number} (a delta, a tag, or no type)")
    return PACK_KINDS[number], size, at


def _inflate(pack, at: int, end: int, size: int) -> Tuple[bytes, int]:
    """One zlib stream at `at`, inflated to exactly `size` bytes and never past it; (the bytes, where it ends)."""
    stream = zlib.decompressobj()
    out = bytearray()
    pos, pending = at, b""
    try:
        while not stream.eof:
            if not pending:
                if pos >= end:
                    raise bad_pack("an object cut short")
                pending = pack[pos:min(end, pos + 65536)]
                pos += len(pending)
            out += stream.decompress(pending, size + 1 - len(out))
            if len(out) > size:
                raise bad_pack("an object inflating past its declared size")
            pending = stream.unconsumed_tail
    except zlib.error:
        raise bad_pack("an object that does not inflate")
    if len(out) != size:
        raise bad_pack("an object short of its declared size")
    return bytes(out), pos - len(stream.unused_data)


def read_bundle(data: bytes, ex: Example) -> Dict[str, Tuple[bytes, bytes]]:
    """The objects of a bundle such as write_bundle writes, and nothing else: its header byte for byte; a
    version-2 pack whose SHA-1 is its last 20 bytes, of at most OBJECT_COUNT_CAP objects, each a commit, a tree,
    or a blob (no delta, no tag), each one zlib stream inflating to exactly its declared size, OBJECTS_CAP bytes
    in all, none twice, and no byte after the last but the SHA-1. Refused (example-bundle, or example-commit for
    a bundle of another commit) otherwise."""
    header = bundle_header(ex.commit)
    if not data.startswith(header):
        match = re.match(rb"# v2 git bundle\n([0-9a-f]{40}) refs/heads/main\n\n", data)
        if match:
            raise Refused("example-commit", expected=ex.commit, got=match.group(1).decode("ascii"))
        raise Refused("example-bundle", rule="header")
    pack = memoryview(data)[len(header):]
    if len(pack) < 32 or bytes(pack[:8]) != b"PACK\0\0\0\2":
        raise bad_pack("not a version 2 pack")
    end = len(pack) - 20
    if hashlib.sha1(pack[:end]).digest() != bytes(pack[end:]):
        raise bad_pack("the last 20 bytes are not the pack's SHA-1")
    count = struct.unpack(">I", pack[8:12])[0]
    if count > OBJECT_COUNT_CAP:
        raise bad_pack(f"{count} objects")
    objects: Dict[str, Tuple[bytes, bytes]] = {}
    at, total = 12, 0
    for _ in range(count):
        kind, size, at = _pack_object_header(pack, at, end)
        if size > OBJECTS_CAP - total:
            raise bad_pack("objects over the cap")
        body, at = _inflate(pack, at, end, size)
        total += size
        oid = object_id(kind, body)
        if oid in objects:
            raise bad_pack(f"{oid} twice")
        objects[oid] = (kind, body)
    if at != end:
        raise bad_pack("bytes after the last object")
    return objects


def parse_tree(body: bytes) -> List[Tuple[bytes, bytes, str]]:
    """A tree object's entries, (mode, name, id), as stored."""
    items, at = [], 0
    while at < len(body):
        space = body.find(b" ", at)
        nul = body.find(b"\0", space + 1) if space >= 0 else -1
        if space < 0 or nul < 0 or nul + 21 > len(body):
            raise Refused("example-tree", entry="", mode="")
        items.append((body[at:space], body[space + 1:nul], body[nul + 1:nul + 21].hex()))
        at = nul + 21
    return items


def example_files(objects: Dict[str, Tuple[bytes, bytes]], ex: Example) -> List[Tuple[str, bytes]]:
    """The files of the pinned commit, walked from it through its trees to its blobs: the commit exactly what the
    manifest's constants make for its tree (example-commit otherwise), each tree in Git's own form, each entry
    held to the tree rule and no name holding "/" (example-tree), and the objects exactly the ones the commit
    reaches, none missing and none more (example-bundle, rule objects)."""
    kind, body = objects.get(ex.commit, (b"", b""))
    match = re.match(rb"tree ([0-9a-f]{40})\n", body)
    if kind != b"commit" or not match:
        raise Refused("example-bundle", rule="objects")
    tree = match.group(1).decode("ascii")
    if body != commit_body(tree, ex):
        raise Refused("example-commit", expected=ex.commit, got=example_commit_id(tree, ex))
    reached, entries, files = {ex.commit}, [], []

    def walk(tree_id: str, prefix: str) -> None:
        kind, body = objects.get(tree_id, (b"", b""))
        if kind != b"tree":
            raise Refused("example-bundle", rule="objects")
        reached.add(tree_id)
        items = parse_tree(body)
        if tree_bytes(items) != body:
            raise Refused("example-tree", entry=prefix.rstrip("/"), mode="040000")
        for mode, name, oid in items:
            rel = prefix + name.decode("utf-8", "replace")
            folder = mode == b"40000"
            entry = (rel, "040000" if folder else mode.decode("ascii", "replace"), "tree" if folder else "blob")
            if b"/" in name:
                raise Refused("example-tree", entry=rel, mode=entry[1])
            tree_rule([entry])
            entries.append(entry)
            if folder:
                walk(oid, rel + "/")
                continue
            blob_kind, content = objects.get(oid, (b"", b""))
            if blob_kind != b"blob":
                raise Refused("example-bundle", rule="objects")
            reached.add(oid)
            files.append((rel, content))

    walk(tree, "")
    tree_rule(entries)
    if set(objects) != reached:
        _log(f"example: bundle: {len(set(objects) - reached)} object(s) the commit does not reach")
        raise Refused("example-bundle", rule="objects")
    return files


def bundle_from_repository(pg, git: List[str], plan: Plan) -> bytes:
    """The example's bundle, made in this process from two read-only commands in the source: `git rev-parse
    --verify --end-of-options HEAD:<source>` (the committed tree's id) and `git archive --format=tar
    HEAD:<source>` (its files). The tree Python recomputes from the archive must be that committed tree
    (example-converted otherwise: an attribute or the source's config changed what the archive wrote, which no
    pin may take), and only then the commit the manifest's constants make for it the pin (example-commit). The
    form `HEAD:<source>^{tree}` would be read as part of the path."""
    ex = plan.example
    answer = pg._Small()
    run_git(pg, git, plan.root, ["rev-parse", "--verify", "--end-of-options", f"HEAD:{ex.source}"], answer, "rev-parse")
    committed = answer.text()
    if not HEX40.fullmatch(committed):
        _log(f"git rev-parse printed {committed[:80]!r}, not one SHA-1 id")
        raise Refused("git-failed")
    out = _Capped(TAR_CAP)
    run_git(pg, git, plan.root, ["archive", "--format=tar", f"HEAD:{ex.source}"], out, "archive")
    tree, commit, objects = objects_for(files_from_tar(bytes(out.data)), ex)
    if tree != committed:
        raise Refused("example-converted", committed=committed, archived=tree)
    if commit != ex.commit:
        raise Refused("example-commit", expected=ex.commit, got=commit)
    return write_bundle(commit, objects)


def bundle_from_file(plan: Plan) -> bytes:
    """The bundle a source with no repository keeps at the manifest's place: read once, without following a link
    at its name, at most BUNDLE_CAP bytes. No bundle there is example-source `none`."""
    ex = plan.example
    path = plan.root.joinpath(*ex.bundle.split("/"))
    if not os.path.lexists(path):
        raise Refused("example-source", rule="none")
    try:
        check_source(plan.root, ex.bundle)
    except Refused:
        raise Refused("example-bundle", rule="not-a-file")
    try:
        fd = os.open(path, os.O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_BINARY)
    except OSError as exc:
        raise Refused("bad-source", rule="unreadable", entry=ex.bundle, os_reason=exc.strerror or str(exc))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise Refused("example-bundle", rule="not-a-file")
        chunks, size = [], 0
        while True:
            chunk = os.read(fd, 1 << 20)
            if not chunk:
                break
            size += len(chunk)
            if size > BUNDLE_CAP:
                raise Refused("example-bundle", rule="size")
            chunks.append(chunk)
    except OSError as exc:
        raise Refused("bad-source", rule="unreadable", entry=ex.bundle, os_reason=exc.strerror or str(exc))
    finally:
        os.close(fd)
    return b"".join(chunks)


def example_bundle(pg, git: List[str], plan: Plan, repository_only: bool = False) -> Tuple[bytes, str]:
    """(the bundle's bytes, "repository" or "bundle"). A source whose root holds a .git (a folder, or a linked
    worktree's file) is read through Git and its bundle made; only a source with none uses the bundle at the
    manifest's place. A failing repository is never replaced by that bundle."""
    if os.path.lexists(plan.root / ".git"):
        return bundle_from_repository(pg, git, plan), "repository"
    if repository_only:
        raise Refused("example-source", rule="no-repository")
    return bundle_from_file(plan), "bundle"


def not_clean(finding: str) -> Refused:
    _log(f"example: {finding}")
    return Refused("example-not-clean")


def index_bytes(files: List[Tuple[str, str]]) -> bytes:
    """A version 2 index of (path, blob id), each a non-executable file with no stat data, as `git read-tree`
    writes its entries (it adds a cache-tree extension, which Git rebuilds when it needs one)."""
    parts = [b"DIRC", struct.pack(">II", 2, len(files))]
    for rel, oid in sorted(files, key=lambda item: item[0].encode("utf-8")):
        name = rel.encode("utf-8")
        entry = struct.pack(">10I", 0, 0, 0, 0, 0, 0, 0o100644, 0, 0, 0) + bytes.fromhex(oid)
        entry += struct.pack(">H", min(len(name), 0xFFF)) + name
        parts.append(entry + b"\0" * (8 - len(entry) % 8))
    body = b"".join(parts)
    return body + hashlib.sha1(body).digest()


def loose_object(kind: bytes, body: bytes) -> bytes:
    return zlib.compress(kind + b" %d\0" % len(body) + body)


def inflate_loose(data: bytes) -> Tuple[bytes, bytes]:
    """(type, body) of a loose object file: one whole zlib stream inflating within OBJECTS_CAP to `<type> <size>\\0`
    and exactly that many bytes, the type a commit, a tree, or a blob. ValueError otherwise."""
    stream = zlib.decompressobj()
    try:
        raw = stream.decompress(data, OBJECTS_CAP + 64)
    except zlib.error:
        raise ValueError("does not inflate")
    if not stream.eof or stream.unused_data or stream.unconsumed_tail:
        raise ValueError("is not one whole zlib stream within the cap")
    head, sep, body = raw.partition(b"\0")
    kind, _, size = head.partition(b" ")
    if not sep or kind not in PACK_TYPES or not DECIMAL.fullmatch(size) or int(size) != len(body):
        raise ValueError("has no header `<commit, tree, or blob> <its length, no leading zero>`")
    return kind, body


O_DIR_NOFOLLOW = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | O_NOFOLLOW
WALK_BY_FD = os.name != "nt" and hasattr(os, "O_DIRECTORY") and os.stat in os.supports_dir_fd and os.listdir in os.supports_fd


class _Folder:
    """A folder of the build folder, read without following a link: by descriptors, each level opened relative to
    the last, where the platform has them (not Windows, where it goes by path and the swap is not closed)."""

    def __init__(self, path: Path, fd: Optional[int] = None):
        self.path = path
        self.fd = fd if fd is not None else (os.open(path, O_DIR_NOFOLLOW) if WALK_BY_FD else None)

    def names(self) -> List[str]:
        return sorted(os.listdir(self.fd if self.fd is not None else self.path))

    def lstat(self, name: str) -> os.stat_result:
        if self.fd is not None:
            return os.stat(name, dir_fd=self.fd, follow_symlinks=False)
        return os.lstat(self.path / name)

    def child(self, name: str) -> "_Folder":
        if self.fd is not None:
            return _Folder(self.path / name, os.open(name, O_DIR_NOFOLLOW, dir_fd=self.fd))
        return _Folder(self.path / name)

    def read(self, name: str, info: os.stat_result, rule: Callable[[os.stat_result], str], rel: str) -> bytes:
        """The file `name`, opened without blocking or following a link, judged by the fstat of that very
        descriptor (a regular file, and whatever `rule` says of it), and read from it: what is checked is what is
        read. ValueError, naming `rel`, otherwise. A file whose identity is not the one `info` saw (the look
        before) is refused too, a second layer only: a file deleted and made again can keep its inode number."""
        flags = os.O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_BINARY
        fd = os.open(name, flags, dir_fd=self.fd) if self.fd is not None else os.open(self.path / name, flags)
        try:
            seen = os.fstat(fd)
            problem = "not a regular file" if not stat.S_ISREG(seen.st_mode) else rule(seen)
            if problem:
                raise ValueError(f"{rel}: {problem}")
            if identity(seen) != identity(info):
                raise ValueError(f"{rel}: changed while read")
            chunks = []
            while True:
                chunk = os.read(fd, 1 << 20)
                if not chunk:
                    return b"".join(chunks)
                chunks.append(chunk)
        finally:
            os.close(fd)

    def close(self) -> None:
        if self.fd is not None:
            os.close(self.fd)


def _work_file_rule(seen: os.stat_result) -> str:
    """An example's file: one name, and no execute bit for its owner."""
    if seen.st_mode & stat.S_IXUSR or seen.st_nlink != 1:
        return "executable, or more than one name"
    return ""


def _git_file_rule(seen: os.stat_result) -> str:
    """A file of the example's .git: one name, and at most OBJECTS_CAP bytes."""
    if seen.st_nlink != 1 or seen.st_size > OBJECTS_CAP:
        return f"{seen.st_nlink} names, {seen.st_size} bytes"
    return ""


def _kind(info: os.stat_result) -> str:
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        return "link"
    return "dir" if stat.S_ISDIR(info.st_mode) else "file" if stat.S_ISREG(info.st_mode) else "other"


def work_tree_commit(place: Path, ex: Example) -> Tuple[Optional[str], str]:
    """(the commit the manifest's constants make for the example's folder as it is on disk, `.git` aside; "") or
    (None, the problem): recomputed here from the bytes on disk, each a regular file of one name without the
    owner's execute bit, each folder holding something, at most TREE_DEPTH_CAP names deep, no link, and no
    `.git` in any case below the top. Every level is opened following no link (by descriptor where the platform
    has them), and each file is opened without following a link at its name, judged by the fstat of that
    descriptor, and read from it."""
    def tree_of(folder: _Folder, prefix: str) -> str:
        if prefix.count("/") >= TREE_DEPTH_CAP:
            raise ValueError(f"{prefix.rstrip('/')}: deeper than {TREE_DEPTH_CAP} names")
        items = []
        for name in folder.names():
            if not prefix and name == ".git":
                continue
            rel = prefix + name
            if name.lower() == ".git":
                raise ValueError(f"{rel}: a .git below the top")
            info = folder.lstat(name)
            kind = _kind(info)
            if kind == "dir":
                sub = folder.child(name)
                try:
                    items.append((b"40000", name.encode("utf-8"), tree_of(sub, rel + "/")))
                finally:
                    sub.close()
            elif kind == "file":
                data = folder.read(name, info, _work_file_rule, rel)
                items.append((b"100644", name.encode("utf-8"), object_id(b"blob", data)))
            else:
                raise ValueError(f"{rel}: a {kind}")
        if prefix and not items:
            raise ValueError(f"{prefix.rstrip('/')}: an empty folder")
        return object_id(b"tree", tree_bytes(items))

    try:
        top = _Folder(place)
        try:
            tree = tree_of(top, "")
        finally:
            top.close()
    except (OSError, ValueError) as exc:
        return None, f"files: {exc}"
    return example_commit_id(tree, ex), ""


def work_tree_problem(place: Path, ex: Example) -> str:
    """"" when the example's files on disk recompute to the pinned commit (work_tree_commit), else why not."""
    got, problem = work_tree_commit(place, ex)
    if problem:
        return problem
    return "" if got == ex.commit else f"files: the commit for the tree on disk is {got}, not {ex.commit}"


@dataclass
class ExampleState:
    """What the build wrote into the example's .git: the bytes of the config the clean init wrote, of the index,
    and the ids of the objects written."""

    config: bytes
    index: bytes
    ids: set


LOOSE_FOLDER = re.compile(r"[0-9a-f]{2}")
LOOSE_FILE = re.compile(r"[0-9a-f]{38}")


def git_dir_problem(place: Path, ex: Example, state: Optional[ExampleState] = None) -> str:
    """"" when the example's .git is exactly: HEAD on refs/heads/main; config; index; objects/ holding an empty
    info/, an empty pack/, and loose objects only; refs/ holding heads/main at the pin and an empty tags/; and
    nothing else (no logs, packed-refs, FETCH_HEAD, ORIG_HEAD, description, info/, hooks/, alternates, or pack),
    every entry a folder or a regular file of one name, never a link, read without following one. Every object
    file is read again, inflated within OBJECTS_CAP, and hashed to its name. With `state` (the build's two
    checks), the objects are the ones written and config and index the bytes written; without (check_workspace.py,
    on a finished workspace), the objects must be exactly those the pinned commit reaches, found by reading them,
    the index the one their files give, and the config one a clean init writes is checked by the caller."""
    fixed = {"HEAD": HEAD_MAIN, "refs/heads/main": ex.commit.encode("ascii") + b"\n", "config": None, "index": None}
    folders = {"objects", "objects/info", "objects/pack", "refs", "refs/heads", "refs/tags"}
    read: Dict[str, bytes] = {}
    objects: Dict[str, Tuple[bytes, bytes]] = {}
    seen = set()

    def walk(folder: _Folder, prefix: str) -> None:
        for name in folder.names():
            rel = prefix + name
            info = folder.lstat(name)
            kind = _kind(info)
            seen.add(rel)
            if kind == "dir" and (rel in folders or (prefix == "objects/" and LOOSE_FOLDER.fullmatch(name))):
                sub = folder.child(name)
                try:
                    walk(sub, rel + "/")
                finally:
                    sub.close()
                continue
            loose = (prefix.startswith("objects/") and LOOSE_FOLDER.fullmatch(prefix[len("objects/"):-1])
                     and LOOSE_FILE.fullmatch(name))
            if kind != "file" or (rel not in fixed and not loose):
                raise ValueError(f"{rel} ({kind})")
            data = folder.read(name, info, _git_file_rule, rel)
            if loose:
                oid = prefix[len("objects/"):-1] + name
                kind_, body = inflate_loose(data)
                if object_id(kind_, body) != oid:
                    raise ValueError(f"{rel}: does not hash to its name")
                objects[oid] = (kind_, body)
            else:
                read[rel] = data

    try:
        top = _Folder(place / ".git")
        try:
            walk(top, "")
        finally:
            top.close()
    except (OSError, ValueError) as exc:
        return f".git: {exc}"
    missing = sorted((set(fixed) | folders) - seen)
    if missing:
        return f".git: {missing[0]} missing"
    for rel, data in fixed.items():
        if data is not None and read[rel] != data:
            return f".git: {rel}: not the bytes written"
    if state is not None:
        if read["config"] != state.config or read["index"] != state.index:
            return ".git: the config or the index is not the bytes written"
        if set(objects) != state.ids:
            return f".git: the objects are not the {len(state.ids)} written"
        return ""
    try:
        files = example_files(objects, ex)
    except Refused as refused:
        return f".git: the objects: {refused.reason} {refused.detail}"
    if read["index"] != index_bytes([(rel, object_id(b"blob", content)) for rel, content in files]):
        return ".git: the index is not the one the commit's files give"
    return ""


def check_example(place: Path, ex: Example, state: ExampleState) -> None:
    problem = git_dir_problem(place, ex, state) or work_tree_problem(place, ex)
    if problem:
        raise not_clean(problem)


def make_folder(path: Path) -> None:
    """A new folder (its parents made as needed), its mode filtered by the umask as any new folder's is."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        os.mkdir(path)
    except OSError as exc:
        raise cannot_write(exc)


def write_file(folder: Path, rel: str, data: bytes) -> None:
    try:
        write_new(folder, rel, data, False)
    except OSError as exc:
        raise cannot_write(exc)


def example_checkout(pg, git: List[str], plan: Plan, place: Path, data: bytes) -> ExampleState:
    """The example's repository at `place`, from the bundle's bytes: read by read_bundle and example_files before
    anything is written; then the empty repository (init_repo) and its clean check, the config read and checked clean again,
    and, by Python, every object loose, the ref, the files, and the index; then the example's checks."""
    ex = plan.example
    objects = read_bundle(data, ex)
    files = example_files(objects, ex)
    make_folder(place)
    init_repo(pg, git, place)
    try:
        info = os.lstat(place / ".git" / "config")
        top = _Folder(place / ".git")
        try:
            config = top.read("config", info, _git_file_rule, ".git/config")
        finally:
            top.close()
    except (OSError, ValueError) as exc:
        raise not_clean(f".git/config: {exc}")
    check_git(pg, place)  # again, after the read: the bytes kept are a clean init's, and held to it from here
    for oid in sorted(objects):
        write_file(place, f".git/objects/{oid[:2]}/{oid[2:]}", loose_object(*objects[oid]))
    write_file(place, ".git/refs/heads/main", ex.commit.encode("ascii") + b"\n")
    for rel, content in sorted(files):
        write_file(place, rel, content)
    state = ExampleState(config, index_bytes([(rel, object_id(b"blob", content)) for rel, content in files]), set(objects))
    write_file(place, ".git/index", state.index)
    check_example(place, ex, state)
    return state


def move_into_place(folder: Path, target: Path, existed: bool) -> None:
    """One rename onto the target; on POSIX it fails when the target is no longer an empty folder."""
    mask = os.umask(0)
    os.umask(mask)
    try:
        os.chmod(folder, 0o777 & ~mask)  # the mode a folder made by hand would have
        if existed and os.name == "nt":  # Windows cannot rename onto a folder; not run here
            os.rmdir(target)
            try:
                os.rename(folder, target)
            except OSError:
                os.mkdir(target)
                raise
        else:
            os.rename(folder, target)
    except OSError as exc:
        if exc.errno in (errno.ENOTEMPTY, errno.EEXIST):
            raise Refused("not-empty")
        if exc.errno == errno.ENOTDIR:
            raise Refused("not-a-folder")
        raise cannot_write(exc)


# --- The command ---------------------------------------------------------------------


def plain(value: object) -> str:
    """A value as one token-safe piece of one line: every character that is not printable (a newline, a
    carriage return, a line or paragraph separator, any other control) and the backslash escaped."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return "".join(c if c.isprintable() and c != "\\" else json.dumps(c)[1:-1] for c in text)


_final = False  # set as the last event is about to print: from then on a stop changes nothing


class Output:
    """One event per line: JSON with --json (ASCII, so no character of a value can end the line), else the
    same fields as key=value tokens, escaped by `plain`."""

    def __init__(self, as_json: bool):
        self.as_json = as_json
        self.finished = False  # set as the done or failed event is printed; nothing follows it
        self.last = ""
        self.left: Optional[str] = None  # a build folder whose removal failed

    def end(self, event: dict) -> None:
        global _final
        if not self.finished:
            if event["event"] == "failed" and self.left:
                event = {**event, "left": self.left}
                _log(f"new_workspace: the build folder could not be removed: {self.left}")
            _final = True
            self.finished, self.last = True, event["event"]
            self.emit(event)

    def emit(self, event: dict) -> None:
        if self.as_json:
            line = json.dumps(event, ensure_ascii=True)
        else:
            line = " ".join([event["event"], *(f"{k}={plain(v)}" for k, v in event.items() if k != "event")])
        print(line, flush=True)

    def step(self, name: str) -> None:
        self.emit({"event": "step", "step": name})


def build(raw_target: str, out: Output, script: Path, example: Optional[str] = None) -> None:
    """Every step, then the done event. Once the rename has completed, the workspace is whole at the target:
    an interrupt after that point still reports done, and nothing is removed."""
    out.step("read-manifest")
    plan = read_plan(script, example)
    pg = load_git(plan)
    viz = load_renderer(plan)
    out.step("check-target")
    target, existed, notes = check_target(raw_target, plan.root)
    for note in notes:
        out.emit({"event": "note", **note})
    out.step("find-git")
    git = find_git(pg)
    folder: Optional[BuildFolder] = None
    done: dict = {}
    state: Optional[ExampleState] = None
    try:
        with signals_held(defer=True):  # from the mkdir until `folder` is bound, inside this try
            folder = BuildFolder(target.parent)
        out.step("git-init")
        git_init(pg, git, folder.path)
        if plan.example is not None:
            out.step("example-commit")
            data, origin = example_bundle(pg, git, plan)
            out.step("example-checkout")
            state = example_checkout(pg, git, plan, folder.path.joinpath(*plan.example.path.split("/")), data)
        out.step("copy-files")
        copy_files(plan, folder.path, [(rel, rel) for rel in plan.copies])
        out.step("write-stubs")
        copy_files(plan, folder.path, [(src, dest) for dest, src in sorted(plan.stubs.items())])
        out.step("make-links")
        linked, copied = make_links(plan, folder.path)
        out.step("render-viz")
        render(plan, viz, folder.path)
        done = {"event": "done", "target": str(target), "linked": linked, "copied": copied, "notes": notes}
        if plan.example is not None:
            done["example"] = {"name": plan.example.name, "commit": plan.example.commit, "from": origin}
        out.step("move-into-place")
        check_git(pg, folder.path)  # again: what changed .git during the build is refused here
        if state is not None:  # and the example, again
            check_example(folder.path.joinpath(*plan.example.path.split("/")), plan.example, state)
        move_into_place(folder.path, target, existed)
        out.end(done)
    except BaseException:
        with signals_held():  # no further signal cuts the decision or the removal short
            if not (done and folder is not None and folder.landed(target)):
                if folder is not None:
                    out.left = folder.remove()
                raise
            out.end(done)


def check_out(raw: str) -> Path:
    """The bundle-building command's file, with its parent's real path: named without a trailing separator, its
    parent a folder, never inside a folder named .git in any case (a repository's own files), and nothing at the
    name yet, a link included."""
    if raw.endswith(("/", os.sep)) or (os.altsep and raw.endswith(os.altsep)):
        raise Refused("out-not-a-file")
    given = Path(os.path.abspath(raw))
    if not given.name:
        raise Refused("no-parent")
    try:
        if not stat.S_ISDIR(os.stat(given.parent).st_mode):
            raise Refused("no-parent")
    except (FileNotFoundError, NotADirectoryError):
        raise Refused("no-parent")
    except OSError as exc:
        raise cannot_write(exc)
    target = Path(os.path.realpath(given.parent)) / given.name
    if any(part.casefold() == ".git" for part in target.parts):
        raise Refused("out-in-git")
    if os.path.lexists(target):
        raise Refused("out-exists")
    return target


def open_out(target: Path) -> Tuple[int, Tuple[int, int]]:
    """(descriptor, identity) of the bundle's file, created here: exclusively and never through a link at its name."""
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | O_NOFOLLOW | O_BINARY, 0o644)
    except FileExistsError:
        raise Refused("out-exists")
    except OSError as exc:
        raise cannot_write(exc)
    try:
        return fd, identity(os.fstat(fd))
    except BaseException:
        os.close(fd)
        raise


def remove_out(target: Path, made: Tuple[int, int]) -> Optional[str]:
    """Remove the bundle's file only while its name is still the file made here; the path when something stays."""
    try:
        info = os.lstat(target)
    except OSError:
        return None
    if stat.S_ISREG(info.st_mode) and identity(info) == made:
        try:
            os.unlink(target)
            return None
        except OSError:
            pass
    return str(target)


def git_version(pg, git: List[str], folder: Path) -> None:
    """`git --version` and the floor, as git_init checks them, with `folder` as the working folder."""
    with stops_deferred():
        command, reason = pg.locate(folder, git=git, deadline=pg.DEADLINE, log=_log)
    if command is None:
        raise git_refused(pg, reason)


def build_bundle(raw_out: str, out: Output, script: Path, example: Optional[str] = None) -> None:
    """The bundle-building command: Git found and its floor checked, the two reads of the source repository, the
    bundle made in this process and read back through the reader, then written to its file, created exclusively.
    Nothing else is written: no folder beside the file, no repository. Once the file is whole and closed, an
    interrupt still reports done; before that, a failure or a stop removes the file while it is still the one
    made, and names it in `left` when something stays."""
    out.step("read-manifest")
    plan = read_plan(script, example, bundle=True)
    pg = load_git(plan)
    ex = plan.example
    out.step("check-target")
    target = check_out(raw_out)
    out.step("find-git")
    git = find_git(pg)
    git_version(pg, git, plan.root)
    out.step("example-commit")
    data, _ = example_bundle(pg, git, plan, repository_only=True)
    out.step("example-checkout")
    example_files(read_bundle(data, ex), ex)  # its own bytes, back through the reader
    out.step("move-into-place")
    done = {"event": "done", "bundle": str(target), "commit": ex.commit}
    fd: Optional[int] = None
    made: Optional[Tuple[int, int]] = None
    whole = False
    try:
        with signals_held(defer=True):  # from the create until `fd` and `made` are bound, inside this try
            fd, made = open_out(target)
        view = memoryview(data)
        while view:
            try:
                view = view[os.write(fd, view):]
            except OSError as exc:
                raise cannot_write(exc)
        os.close(fd)
        fd = None
        whole = True
        out.end(done)
    except BaseException:
        with signals_held():  # no further signal cuts the decision or the removal short
            if fd is not None:
                os.close(fd)
            if whole:
                out.end(done)
                return
            if made is not None:
                out.left = remove_out(target, made)
            raise


# --- Refresh: the copies of an existing workspace -----------------------------------------------
#
# The workspace is the person's own, and a process writing it while the refresh runs is outside the claim: no
# step here tries to win a race. Against what is in the workspace when the refresh starts, nothing is written
# outside it, because every name is reached from the workspace's own folder one name at a time, never through a
# link. No program is started and no source file is executed: the sources are read, and the copies written.


def holds(folder: Path, root: Path) -> bool:
    """Whether the source root is `folder` or lies below it, by (device, inode) of the root and of each folder above
    it, as `inside` compares; a folder that cannot be looked at counts as holding it."""
    try:
        wanted = identity(os.lstat(folder))
    except OSError:
        return True
    for each in (root, *root.parents):
        try:
            if identity(os.stat(each)) == wanted:
                return True
        except OSError:
            return True
    return False


def _walk_to(top: _Folder, rel: str, make: bool = False) -> Tuple[Optional[_Folder], str]:
    """(the folder holding `rel`, the name in it), reached from `top` one name at a time without following a link;
    (None, name) where a folder on the way is missing, or, with `make`, that folder made (never through a link).
    A link or a non-folder on the way is refused (refresh-blocked). The caller closes the folder unless it is
    `top`."""
    parts = rel.split("/")
    folder = top
    try:
        for i, part in enumerate(parts[:-1]):
            try:
                info = folder.lstat(part)
            except FileNotFoundError:
                if not make:
                    if folder is not top:
                        folder.close()
                    return None, parts[-1]
                if folder.fd is not None:
                    os.mkdir(part, dir_fd=folder.fd)
                else:
                    os.mkdir(folder.path / part)
                info = folder.lstat(part)
            kind = _kind(info)
            if kind != "dir":
                raise Refused("refresh-blocked", path="/".join(parts[:i + 1]), rule="link" if kind == "link" else "not-a-folder")
            below = folder.child(part)
            if folder is not top:
                folder.close()
            folder = below
    except BaseException:
        if folder is not top:
            folder.close()
        raise
    return folder, parts[-1]


def open_workspace(raw: str, root: Path) -> Tuple[Path, _Folder]:
    """(the workspace, with its parent's real path; its folder, opened without following a link): an existing folder,
    itself no link, not inside a folder named .git in any case, neither the source root nor inside it nor holding
    it, holding the client's three markers as regular files reached without a link. Refused otherwise; nothing
    is ever made here."""
    given = Path(os.path.abspath(raw))
    target = Path(os.path.realpath(given.parent)) / given.name if given.name else given
    try:
        info = os.lstat(target)
    except (FileNotFoundError, NotADirectoryError):
        raise Refused("no-workspace")
    except OSError as exc:
        raise cannot_write(exc)
    if _kind(info) != "dir":
        raise Refused("not-a-folder")
    if any(part.casefold() == ".git" for part in target.parts):
        raise Refused("target-in-git")
    if inside(target, root):
        raise Refused("target-inside-source")
    if holds(target, root):
        raise Refused("source-inside-target")
    try:
        top = _Folder(target)
    except OSError as exc:
        raise cannot_write(exc)
    try:
        for marker in MARKERS:
            try:
                folder, name = _walk_to(top, marker)
            except Refused:
                raise Refused("not-a-workspace", marker=marker)
            if folder is None:
                raise Refused("not-a-workspace", marker=marker)
            try:
                kind = _kind(folder.lstat(name))
            except FileNotFoundError:
                kind = "missing"
            finally:
                if folder is not top:
                    folder.close()
            if kind != "file":
                raise Refused("not-a-workspace", marker=marker)
    except OSError as exc:
        top.close()
        raise cannot_write(exc)
    except BaseException:
        top.close()
        raise
    return target, top


def link_notes(plan: Plan, top: _Folder) -> List[dict]:
    """A note for each skill link's path that holds something other than a link: where links could not be made,
    the build copied the skill there, and those files are not refreshed. Nothing there is written or read."""
    notes = []
    for rel in sorted(plan.links):
        try:
            folder, name = _walk_to(top, rel)
        except Refused:
            continue  # a link or a file on the way: no copies of the build's at the link's path
        if folder is None:
            continue
        try:
            kind = _kind(folder.lstat(name))
        except FileNotFoundError:
            kind = "missing"
        finally:
            if folder is not top:
                folder.close()
        if kind not in ("link", "missing"):
            notes.append({"code": "link-holds-copies", "path": rel})
    return notes


def _any_file(seen: os.stat_result) -> str:
    """A copy in the workspace: any regular file, whatever its link count (the rename replaces only its name)."""
    return ""


def look(top: _Folder, rel: str, data: bytes, executable: bool) -> str:
    """"unchanged", "changed", or "missing" for the copy at `rel`, against the source's bytes and executable bit.
    A link at its name or at a folder on the way, anything but a regular file at its name, or a non-folder on the
    way is refused (refresh-blocked). A file of another size or executable bit is changed unread."""
    folder, name = _walk_to(top, rel)
    if folder is None:
        return "missing"
    try:
        try:
            info = folder.lstat(name)
        except FileNotFoundError:
            return "missing"
        kind = _kind(info)
        if kind != "file":
            raise Refused("refresh-blocked", path=rel, rule="link" if kind == "link" else "not-a-file")
        if info.st_size != len(data) or bool(info.st_mode & stat.S_IXUSR) != executable:
            return "changed"
        try:
            held = folder.read(name, info, _any_file, rel)
        except ValueError:
            raise Refused("refresh-blocked", path=rel, rule="not-a-file")
        return "unchanged" if held == data else "changed"
    finally:
        if folder is not top:
            folder.close()


def write_copy(top: _Folder, rel: str, data: bytes, executable: bool, out: Output, event: str) -> None:
    """The copy at `rel` written as a new file beside its name (created exclusively, never through a link) and
    renamed onto the name, so a stop or a kill of the process leaves the name holding the old file or the new one
    (nothing is claimed about a power loss); missing folders on the way made, never through a link. Only a new
    file this call created is removed on a failure. The stops are held across it, and its event is printed before they are let through: after a
    stop, the copy is whole and reported, and no new file is left beside it."""
    with signals_held(defer=True):
        folder, name = _walk_to(top, rel, make=True)
        try:
            new = REFRESH_PREFIX + secrets.token_hex(8)
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | O_NOFOLLOW | O_BINARY
            mode = 0o755 if executable else 0o644  # filtered by the umask, as any new file is
            fd = os.open(new, flags, mode, dir_fd=folder.fd) if folder.fd is not None else os.open(folder.path / new, flags, mode)
            try:
                try:
                    view = memoryview(data)
                    while view:
                        view = view[os.write(fd, view):]
                finally:
                    os.close(fd)
                if folder.fd is not None:
                    os.rename(new, name, src_dir_fd=folder.fd, dst_dir_fd=folder.fd)
                else:
                    os.replace(folder.path / new, folder.path / name)
            except BaseException:
                try:
                    os.unlink(new, dir_fd=folder.fd) if folder.fd is not None else os.unlink(folder.path / new)
                except OSError:
                    pass
                raise
            out.emit({"event": event, "path": rel})
        finally:
            if folder is not top:
                folder.close()


def refresh(raw_target: str, out: Output, script: Path, dry_run: bool = False) -> None:
    """The refresh: the manifest and every source checked (as for a build), the workspace checked, then a look at
    every copy's place before anything is written, then each changed or missing copy written and reported as it
    lands, then the done event with the counts. --dry-run stops after the look, naming what would change."""
    out.step("read-manifest")
    plan = read_plan(script)
    out.step("check-target")
    target, top = open_workspace(raw_target, plan.root)
    try:
        out.step("compare")
        notes = link_notes(plan, top)
        for note in notes:
            out.emit({"event": "note", **note})
        looked = []
        for rel in plan.copies:
            data, executable = read_source(plan.root, rel)
            looked.append((rel, data, executable, look(top, rel, data, executable)))
        counts = {state: sum(1 for *_, seen in looked if seen == state) for state in ("changed", "missing", "unchanged")}
        if not dry_run:
            out.step("write")
        for rel, data, executable, state in looked:
            if state == "unchanged":
                continue
            if dry_run:
                out.emit({"event": "would-change" if state == "changed" else "would-create", "path": rel})
            else:
                try:
                    write_copy(top, rel, data, executable, out, "changed" if state == "changed" else "created")
                except OSError as exc:  # the copy being written is named: the copies before it were each reported
                    raise Refused("cannot-write", path=rel, **cannot_write(exc).detail)
        out.end({"event": "done", "target": str(target), "changed": counts["changed"], "created": counts["missing"],
                 "unchanged": counts["unchanged"], "dry_run": dry_run, "notes": notes})
    except OSError as exc:
        raise cannot_write(exc)
    finally:
        top.close()


def _on_stop(signum, frame):
    block_stops()  # before the raise: no second stop can land between it and the cleanup
    if not _final:  # once the last event is printing, the outcome is decided
        raise Interrupted()


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Make a new workspace from this template (see README.md).")
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("target", nargs="?", help="the new workspace's folder: absent, or an empty folder")
    where.add_argument("--build-example-bundle", metavar="OUT")
    where.add_argument("--refresh", metavar="WORKSPACE")
    parser.add_argument("--example", metavar="NAME")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true", help="one JSON object per line")
    args = parser.parse_args(argv)
    if args.refresh is not None and args.example is not None:  # in argparse's own words for an exclusive pair
        parser.error("argument --example: not allowed with argument --refresh")
    if args.dry_run and args.refresh is None:
        parser.error("argument --dry-run: not allowed with argument "
                     + ("--build-example-bundle" if args.build_example_bundle is not None else "target"))
    return args


def main(argv: Optional[List[str]] = None, script: Optional[Path] = None, leave_stops_blocked: bool = False) -> int:
    """The command. The exit status always agrees with the last event: 0 after done, 1 after failed. From
    the moment `build` has ended, the stops are blocked and what is pending is dropped; run as a script
    (`leave_stops_blocked`), they stay blocked until the process has exited, and called in a process that
    goes on (the tests), the mask and handlers found are restored."""
    global _final
    _final = False
    args = parse_args(argv)
    out = Output(args.json)
    # A start with the stops blocked can still be stopped, and Git, started from here, inherits no block.
    mask = list(signal.pthread_sigmask(signal.SIG_UNBLOCK, STOP_SIGNALS)) if CAN_BLOCK else []
    previous = {sig: signal.signal(sig, _on_stop) for sig in STOP_SIGNALS}
    try:
        try:
            if args.build_example_bundle is not None:
                build_bundle(args.build_example_bundle, out, script or Path(__file__), args.example)
            elif args.refresh is not None:
                refresh(args.refresh, out, script or Path(__file__), args.dry_run)
            else:
                build(args.target, out, script or Path(__file__), args.example)
        finally:
            block_stops()  # the outcome is decided: a stop from here on changes nothing
    except Refused as refused:
        out.end({"event": "failed", "reason": refused.reason, **refused.detail})
    except (KeyboardInterrupt, Interrupted):
        out.end({"event": "failed", "reason": "interrupted"})  # nothing, if done was already printed
    except BaseException as exc:  # a fault of the command's own, an exit included: never without an event
        traceback.print_exc(file=sys.stderr)
        out.end({"event": "failed", "reason": "internal", "error": type(exc).__name__})
    finally:
        block_stops()
        drop_pending_stops()
        if not leave_stops_blocked:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
            if CAN_BLOCK:
                signal.pthread_sigmask(signal.SIG_SETMASK, mask)
    return 0 if out.finished and out.last == "done" else 1


if __name__ == "__main__":
    raise SystemExit(main(leave_stops_blocked=True))  # the stops stay blocked until the process has exited
