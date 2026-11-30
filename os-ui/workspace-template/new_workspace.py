#!/usr/bin/env python3
"""Make a new workspace from this template: the command-line twin of the app's New workspace.

    uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/new_workspace.py <target> [--example nanochat_cpu] [--json]
    uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/new_workspace.py --build-example-bundle <out> [--json]

Start it isolated and without bytecode (`python -I -B`): the start is the caller's, and the app must pass
both too. The script also turns bytecode writing off first thing. What it writes is what manifest.json
beside it names, and nothing else: copies of the source's files (an explicit list of files, never a
folder walk), the stubs kept in stubs/, relative links to the five shipped skills, and paper-wiki/viz.html;
with --example, also the example (below). What lies in the folder after the rename is not guarded
(README.md, Limits).

No program is started from the build folder, and no child Python; nothing is read from the build folder
but its own state (the folder's stat as it is made, renamed, or removed, the clean-init check of its
.git, which follows no link, and, with --example, the example's .git and files, read back without following
a link to be checked). Git is the only program the command starts, and on macOS, when PATH's first git is the /usr/bin/git shim,
/usr/bin/xcode-select -p, which project_git.py runs to find the developer folder's Git. Two files of the
source are read once each, compiled, and executed in this process, never through an import loader, so no
bytecode is read or written: research-project-manager's scripts/project_git.py (which Git, its
environment, its runner, the init's command line, the clean-init check) and paper-wiki-manager's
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

The workspace is a Git repository with no commit: `git init` on branch main, with an empty template.
Git is found before anything is written and finding it starts no Git, so `no-git` writes nothing;
`git --version` and the init run only with the build folder as their working folder (with --example, the
two reads of the source run in the source root, and the example's commands in folders inside the build
folder). No `git add`, no Git-made commit, no `git config`, no name or email.

With --example, the workspace also holds the manifest's example project, a Git repository of one commit whose id
the manifest pins (README.md, "The example"). Its commit is made from the source repository's committed tree,
never the checkout, or taken from a bundle at the manifest's place where the source has no repository. Python
writes the commit object, the refs, the example's files, and its index; Git only inits, writes the bundle to
stdout, unbundles, and lists the objects (cat-file --batch-all-objects --batch), and Python checks every object
by its id, the tree rule, the .git allowlist, and the files against the pinned commit, after the checkout and
again just before the rename. Its registration (the portfolio row, the index bullet, the .gitignore line) and
the idea's bullet are stub editions, byte for byte what `research-project-manager adopt` writes
(check_workspace.py proves it with the real adopt). --build-example-bundle writes that bundle to a new file,
checked out once first, for the installer.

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
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import secrets  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import stat  # noqa: E402
import struct  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
import types  # noqa: E402
import zlib  # noqa: E402
from contextlib import contextmanager  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Dict, List, Optional, Tuple  # noqa: E402

FORMAT = 1
TEMPLATE_DIR = ("os-ui", "workspace-template")  # where this script sits below the source root
BUILD_PREFIX = ".new-workspace-"  # the folder built beside the target, before it is renamed onto it
STEPS = ("read-manifest", "check-target", "find-git", "git-init", "copy-files", "write-stubs", "make-links", "render-viz",
         "move-into-place")
EXAMPLE_STEPS = ("read-manifest", "check-target", "find-git", "git-init", "example-commit", "example-checkout", "copy-files",
                 "write-stubs", "make-links", "render-viz", "move-into-place")
BUNDLE_STEPS = ("read-manifest", "check-target", "find-git", "example-commit", "example-checkout", "move-into-place")
# research-project-manager's guarded Git, used as it is (the manifest must copy it).
GIT_MODULE = "research-skills-hub/open-paper-skills/research-project-manager/scripts/project_git.py"
GIT_NAMES = ("find_git", "git_env", "guard_args", "locate", "init_command", "clean_init_problem_at", "_run", "_Small", "_Stop",
             "DEADLINE", "MIN_GIT")
# The example (README.md, "The example").
EXAMPLE_TEMP = ".example-"  # inside the build folder: the commit's repository and the bundle, removed before the rename
BUNDLE_TEMP = ".example-bundle-"  # beside the bundle-building command's file: everything it makes, removed at the end
EXAMPLE_REF = "refs/heads/main"
LISTING_CAP = 1 << 20  # bytes of `ls-tree` output: the example's listing is about 10 KiB
BUNDLE_CAP = 64 << 20  # bytes of a bundle, read or written: the example's is under 1 MiB
OBJECTS_CAP = 64 << 20  # bytes of `cat-file --batch-all-objects --batch` output: the example's is about 1.5 MiB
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
    copies: List[str]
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
    example, so a source without them (an export with no idea file) still builds a workspace without it."""
    section = data.get("example")
    keys = ("name", "source", "path", "bundle", "commit", "author", "date", "message")
    if (not isinstance(section, dict) or any(not isinstance(section.get(k), str) for k in keys)
            or not isinstance(section.get("copies"), list) or not isinstance(section.get("stubs"), dict)):
        raise Refused("bad-manifest", entry="example", rule="shape")
    if (not NAME.fullmatch(section["name"]) or not HEX40.fullmatch(section["commit"]) or not AUTHOR.fullmatch(section["author"])
            or not DATE.fullmatch(section["date"]) or "\0" in section["message"]):
        raise Refused("bad-manifest", entry="example", rule="shape")
    paths = [section["source"], section["path"], section["bundle"], *section["copies"], *section["stubs"], *section["stubs"].values()]
    for rel in paths:
        problem = path_problem(rel)
        if problem:
            raise Refused("bad-manifest", entry=rel if isinstance(rel, str) else "example", rule=problem)
    return Example(section["name"], section["source"], section["path"], section["bundle"], section["commit"],
                   section["author"], section["date"], section["message"], list(section["copies"]), dict(section["stubs"]))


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
        for rel in ex.copies:
            check_source(root, rel)
        plan.copies += [rel for rel in ex.copies if rel not in plan.copies]
        for dest, src in ex.editions.items():
            if dest not in plan.stubs:
                raise Refused("bad-manifest", entry=dest, rule="edition-not-a-stub")
            check_source(root, f"{template_rel}/{src}")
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

    def __init__(self, parent: Path, name: Optional[str] = None):
        self.path = parent / (name or build_name())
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
    """`git --version` (the floor), then the guarded init, each within project_git's deadline and with the
    build folder as its working folder, then the check that .git holds only what a clean init writes."""
    with stops_deferred():
        command, reason = pg.locate(folder, git=git, deadline=pg.DEADLINE, log=_log)
    if command is None:
        raise git_refused(pg, reason)
    until = time.monotonic() + pg.DEADLINE
    stopped = None
    with stops_deferred():
        try:
            pg._run(pg.init_command(command, folder), folder, pg.git_env(), until, pg._Small(), "init", _log)
        except pg._Stop as stop:
            stopped = stop.reason
    if stopped is not None:
        raise git_refused(pg, stopped)
    check_git(pg, folder)


def check_git(pg, folder: Path) -> None:
    problem = pg.clean_init_problem_at(folder / ".git")
    if problem:
        _log(f"git init: not what a clean init writes: {problem}")
        raise Refused("git-not-clean")


class _Capped:
    """A Git run's stdout, kept whole up to `cap` bytes; past the cap project_git's runner ends the run, which
    then fails (git-failed). _Small's 4 KiB is too small for a listing, a bundle, or the example's objects."""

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
    """project_git's init in `folder`, made here first, then its clean-init check, as for the workspace."""
    until = time.monotonic() + pg.DEADLINE
    stopped = None
    with stops_deferred():
        try:
            pg._run(pg.init_command(git, folder), folder, pg.git_env(), until, pg._Small(), "init", _log)
        except pg._Stop as stop:
            stopped = stop.reason
    if stopped is not None:
        raise git_refused(pg, stopped)
    check_git(pg, folder)


# --- The example: one commit, pinned, from the source's committed tree or a bundle ----------------
#
# Git only reads the source (ls-tree, rev-parse), and in the build folder only inits, writes the bundle to
# stdout, unbundles, and lists the objects. It never writes the working tree, an index, or a ref, and no
# command it runs here fires a hook (read-tree, which writes an index, fires a configured post-index-change
# hook that core.hooksPath does not stop: README.md, Limits). Python writes the commit object, the refs, the
# example's files, and its index, each with write_new.


def object_id(kind: bytes, body: bytes) -> str:
    return hashlib.sha1(kind + b" %d\0" % len(body) + body).hexdigest()


def commit_body(tree: str, ex: Example) -> bytes:
    """The example's one commit, from its tree and the manifest's constants: byte for byte what `git commit-tree`
    writes for them, with no parent."""
    who = ex.author.encode("utf-8") + b" " + ex.date.encode("ascii")
    return b"tree " + tree.encode("ascii") + b"\nauthor " + who + b"\ncommitter " + who + b"\n\n" + ex.message.encode("utf-8")


def example_commit_id(tree: str, ex: Example) -> str:
    return object_id(b"commit", commit_body(tree, ex))


def tree_rule(entries: List[Tuple[str, str, str, str]]) -> None:
    """Each (path below the example, mode, type, id): a folder or a non-executable file (no link, executable, or
    gitlink), a full SHA-1 id, a path of manifest names (so no .git) that is not .env in any case, and no two
    paths equal lower-cased. Refused (example-tree) otherwise."""
    seen = set()
    for rel, mode, kind, oid in entries:
        if ((mode, kind) not in TREE_MODES or not HEX40.fullmatch(oid) or path_problem(rel)
                or any(part.lower() == ".env" for part in rel.split("/")) or rel.lower() in seen):
            raise Refused("example-tree", entry=rel, mode=mode)
        seen.add(rel.lower())


def tree_from_listing(data: bytes, source: str) -> str:
    """The id of the tree at `source` in `ls-tree -r -t -z HEAD -- <source>`'s output, every entry below it held to
    the tree rule. A listing with no record for `source` is a HEAD without the example."""
    tree = None
    entries = []
    for record in data.split(b"\0"):
        if not record:
            continue
        meta, _, raw = record.partition(b"\t")
        parts = meta.decode("ascii", "replace").split(" ")
        path = raw.decode("utf-8", "replace")
        mode, kind, oid = (parts + ["", "", ""])[:3]
        if path == source:
            if (mode, kind) != ("040000", "tree") or not HEX40.fullmatch(oid):
                raise Refused("example-tree", entry="", mode=mode)
            tree = oid
        elif path.startswith(source + "/"):
            entries.append((path[len(source) + 1:], mode, kind, oid))
    if tree is None:
        raise Refused("example-source", rule="not-in-head")
    tree_rule(entries)
    return tree


def alternates_line(answer: bytes) -> bytes:
    """The source's object folder, as `rev-parse --git-path objects` names it, as one line of an alternates file:
    exactly one line, an absolute path, nothing Git would read as a quote or a comment."""
    text = answer[:-1] if answer.endswith(b"\n") else answer
    try:
        path = text.decode("utf-8")
    except UnicodeDecodeError:
        raise Refused("example-source", rule="objects")
    if not path or "\n" in path or "\r" in path or path.startswith(('"', "#")) or not os.path.isabs(path):
        raise Refused("example-source", rule="objects")
    return text + b"\n"


def check_bundle(data: bytes, commit: str) -> None:
    """A v2 bundle of exactly refs/heads/main at the pinned commit, with no prerequisite: its header byte for
    byte, then the pack. Checked before Git reads it."""
    expected = b"# v2 git bundle\n" + commit.encode("ascii") + b" " + EXAMPLE_REF.encode("ascii") + b"\n\n"
    if data.startswith(expected + b"PACK"):
        return
    match = re.match(rb"# v2 git bundle\n([0-9a-f]{40}) refs/heads/main\n\nPACK", data)
    if match:
        raise Refused("example-commit", expected=commit, got=match.group(1).decode("ascii"))
    raise Refused("example-bundle", rule="header")


def make_folder(path: Path, mode: int = 0o777) -> None:
    """A new folder (its parents made as needed); the mode is filtered by the umask, as any new folder's is."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        os.mkdir(path, mode)
    except OSError as exc:
        raise cannot_write(exc)


def remove_folder(path: Path) -> None:
    try:
        shutil.rmtree(path)
    except OSError as exc:
        raise cannot_write(exc)


def write_file(folder: Path, rel: str, data: bytes) -> None:
    try:
        write_new(folder, rel, data, False)
    except OSError as exc:
        raise cannot_write(exc)


def bundle_from_repository(pg, git: List[str], plan: Plan, temp: Path) -> bytes:
    """The example's bundle, made from the source repository's committed tree at HEAD: two reads of the source,
    then, in a repository at `temp`/commit that borrows the source's objects, the commit object and its ref
    written by Python (no Git command writes an object where the alternates name the source) and the bundle
    written by Git to stdout. That repository goes once the bundle is read."""
    root, ex = plan.root, plan.example
    listing = _Capped(LISTING_CAP)
    run_git(pg, git, root, ["ls-tree", "-r", "-t", "-z", "HEAD", "--", ex.source], listing, "ls-tree")
    tree = tree_from_listing(bytes(listing.data), ex.source)
    answer = pg._Small()
    run_git(pg, git, root, ["rev-parse", "--git-path", "objects"], answer, "rev-parse")
    objects = alternates_line(bytes(answer.data))
    body = commit_body(tree, ex)
    got = object_id(b"commit", body)
    if got != ex.commit:
        raise Refused("example-commit", expected=ex.commit, got=got)
    repo = temp / "commit"
    make_folder(repo, 0o700)
    init_repo(pg, git, repo)
    write_file(repo, ".git/objects/info/alternates", objects)
    write_file(repo, f".git/objects/{got[:2]}/{got[2:]}", zlib.compress(b"commit %d\0" % len(body) + body))
    write_file(repo, ".git/refs/heads/main", got.encode("ascii") + b"\n")
    out = _Capped(BUNDLE_CAP)
    run_git(pg, git, repo, ["bundle", "create", "--quiet", "--version=2", "-", EXAMPLE_REF], out, "bundle create")
    remove_folder(repo)  # the one file naming the source's objects goes now
    data = bytes(out.data)
    check_bundle(data, ex.commit)
    return data


def bundle_from_file(plan: Plan) -> bytes:
    """The bundle a source with no repository keeps at the manifest's place: read once, without following a link
    at its name, at most BUNDLE_CAP bytes, and its header checked. No bundle there is example-source `none`."""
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
    data = b"".join(chunks)
    check_bundle(data, ex.commit)
    return data


def example_bundle(pg, git: List[str], plan: Plan, temp: Path, repository_only: bool = False) -> Tuple[bytes, str]:
    """(the bundle's bytes, "repository" or "bundle"). A source whose root holds a .git (a folder, or a linked
    worktree's file) is read through Git and its bundle made; only a source with none uses the bundle at the
    manifest's place. A failing repository is never replaced by that bundle."""
    if os.path.lexists(plan.root / ".git"):
        return bundle_from_repository(pg, git, plan, temp), "repository"
    if repository_only:
        raise Refused("example-source", rule="no-repository")
    return bundle_from_file(plan), "bundle"


def not_clean(finding: str) -> Refused:
    _log(f"example: {finding}")
    return Refused("example-not-clean")


def parse_objects(data: bytes) -> Dict[str, Tuple[bytes, bytes]]:
    """`cat-file --batch` output: id -> (type, bytes), every object's bytes hashing to its id, none twice."""
    objects: Dict[str, Tuple[bytes, bytes]] = {}
    at = 0
    while at < len(data):
        end = data.find(b"\n", at)
        head = data[at:end].split(b" ") if end >= 0 else []
        if len(head) != 3 or not HEX40.fullmatch(head[0].decode("ascii", "replace")) or not head[2].isdigit():
            raise not_clean(f"objects: a header that is not one object's: {data[at:at + 80]!r}")
        oid, kind, size = head[0].decode("ascii"), head[1], int(head[2])
        body = data[end + 1:end + 1 + size]
        if len(body) != size or data[end + 1 + size:end + 2 + size] != b"\n":
            raise not_clean(f"objects: {oid} cut short")
        if object_id(kind, body) != oid or oid in objects:
            raise not_clean(f"objects: {oid} does not hash to its id, or is listed twice")
        objects[oid] = (kind, body)
        at = end + 2 + size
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


def tree_bytes(items: List[Tuple[bytes, bytes, str]]) -> bytes:
    """A tree object's bytes from (mode, name, id), in Git's order (a folder's name sorts as if it ended in /)."""
    order = sorted(items, key=lambda item: item[1] + (b"/" if item[0] == b"40000" else b""))
    return b"".join(mode + b" " + name + b"\0" + bytes.fromhex(oid) for mode, name, oid in order)


def example_files(data: bytes, ex: Example) -> List[Tuple[str, bytes]]:
    """The files of the pinned commit, from Git's listing of every object in the example's repository: each
    object checked by its id, the commit exactly what the manifest's constants make for its tree, each tree in
    Git's own form and held to the tree rule, and the objects listed exactly the ones the commit reaches."""
    objects = parse_objects(data)
    kind, body = objects.get(ex.commit, (b"", b""))
    match = re.match(rb"tree ([0-9a-f]{40})\n", body)
    if kind != b"commit" or not match:
        raise not_clean(f"objects: no commit {ex.commit}")
    tree = match.group(1).decode("ascii")
    if body != commit_body(tree, ex):
        raise Refused("example-commit", expected=ex.commit, got=example_commit_id(tree, ex))
    reached, entries, files = {ex.commit}, [], []

    def walk(tree_id: str, prefix: str) -> None:
        kind, body = objects.get(tree_id, (b"", b""))
        if kind != b"tree":
            raise not_clean(f"objects: no tree {tree_id}")
        reached.add(tree_id)
        items = parse_tree(body)
        for mode, name, oid in items:
            rel = prefix + name.decode("utf-8", "replace")
            folder = mode == b"40000"
            entries.append((rel, "040000" if folder else mode.decode("ascii", "replace"), "tree" if folder else "blob", oid))
            tree_rule(entries[-1:])
            if folder:
                walk(oid, rel + "/")
            else:
                blob_kind, content = objects.get(oid, (b"", b""))
                if blob_kind != b"blob":
                    raise not_clean(f"objects: no blob {oid} for {rel}")
                reached.add(oid)
                files.append((rel, content))
        if tree_bytes(items) != body:
            raise Refused("example-tree", entry=prefix.rstrip("/"), mode="040000")

    walk(tree, "")
    tree_rule(entries)
    if set(objects) != reached:
        raise not_clean(f"objects: {len(set(objects) - reached)} listed that the commit does not reach")
    return files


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

    def read(self, name: str, info: os.stat_result) -> Optional[bytes]:
        """The regular file `name` looked at as `info`: opened without blocking or following a link, and
        confirmed by fstat to be that file; None when it is not."""
        flags = os.O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_BINARY
        fd = os.open(name, flags, dir_fd=self.fd) if self.fd is not None else os.open(self.path / name, flags)
        try:
            seen = os.fstat(fd)
            if not stat.S_ISREG(seen.st_mode) or identity(seen) != identity(info):
                return None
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


def _kind(info: os.stat_result) -> str:
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        return "link"
    return "dir" if stat.S_ISDIR(info.st_mode) else "file" if stat.S_ISREG(info.st_mode) else "other"


def work_tree_problem(place: Path, ex: Example) -> str:
    """"" when the example's folder, `.git` aside, is exactly the pinned commit's files: recomputed here from the
    bytes on disk, each a regular file without the owner's execute bit, each folder holding something, no link,
    no `.git` in any case below the top, and the commit the manifest's constants make for that tree the pin."""
    def tree_of(folder: _Folder, prefix: str) -> str:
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
                if info.st_mode & stat.S_IXUSR or info.st_nlink != 1:
                    raise ValueError(f"{rel}: executable, or more than one name")
                data = folder.read(name, info)
                if data is None:
                    raise ValueError(f"{rel}: changed while read")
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
        return f"files: {exc}"
    got = example_commit_id(tree, ex)
    return "" if got == ex.commit else f"files: the commit for the tree on disk is {got}, not {ex.commit}"


@dataclass
class ExampleState:
    """What the example's .git holds once checked: the bytes of HEAD, config, the index, and the ref (each known
    before it is looked at), and the pack's files, recorded at the first check and held to it at the second."""

    config: bytes
    index: bytes
    packs: Dict[str, str] = field(default_factory=dict)  # objects/pack/<name> -> sha256 of its bytes


PACK_NAME = re.compile(r"pack-([0-9a-f]{40})\.(pack|idx|rev)")


def git_dir_problem(place: Path, ex: Example, state: ExampleState, record: bool) -> str:
    """"" when the example's .git is exactly: HEAD on refs/heads/main; the config the clean init wrote; the index
    written here; objects/ holding an empty info/ and a pack/ of one pack's .pack, .idx, and optional .rev; refs/
    holding heads/main at the pin and an empty tags/; nothing else (no logs, packed-refs, FETCH_HEAD, ORIG_HEAD,
    description, info/, hooks/, alternates, or loose object), every entry a folder or a single-named regular file,
    never a link. With `record`, the pack's files are recorded; otherwise they must be the ones recorded."""
    exact = {"HEAD": HEAD_MAIN, "config": state.config, "index": state.index,
             "refs/heads/main": ex.commit.encode("ascii") + b"\n"}
    folders = {"objects", "objects/info", "objects/pack", "refs", "refs/heads", "refs/tags"}
    packs: Dict[str, str] = {}
    seen = set()

    def walk(folder: _Folder, prefix: str) -> None:
        for name in folder.names():
            rel = prefix + name
            info = folder.lstat(name)
            kind = _kind(info)
            seen.add(rel)
            if kind == "dir" and rel in folders:
                sub = folder.child(name)
                try:
                    walk(sub, rel + "/")
                finally:
                    sub.close()
                continue
            in_pack = prefix == "objects/pack/" and PACK_NAME.fullmatch(name)
            if kind != "file" or (rel not in exact and not in_pack):
                raise ValueError(f"{rel} ({kind})")
            if info.st_nlink != 1 or info.st_size > BUNDLE_CAP:
                raise ValueError(f"{rel}: {info.st_nlink} names, {info.st_size} bytes")
            data = folder.read(name, info)
            if data is None:
                raise ValueError(f"{rel}: changed while read")
            if rel in exact and data != exact[rel]:
                raise ValueError(f"{rel}: not the bytes written")
            if in_pack:
                packs[name] = hashlib.sha256(data).hexdigest()

    try:
        top = _Folder(place / ".git")
        try:
            walk(top, "")
        finally:
            top.close()
    except (OSError, ValueError) as exc:
        return f".git: {exc}"
    missing = sorted((set(exact) | folders) - seen)
    if missing:
        return f".git: {missing[0]} missing"
    names = {PACK_NAME.fullmatch(n).group(1) for n in packs}
    kinds = sorted(PACK_NAME.fullmatch(n).group(2) for n in packs)
    if len(names) != 1 or kinds not in (["idx", "pack"], ["idx", "pack", "rev"]):
        return f".git: objects/pack holds {sorted(packs)}"
    if record:
        state.packs = packs
    elif packs != state.packs:
        return ".git: the pack's files changed since they were checked"
    return ""


def check_example(place: Path, ex: Example, state: ExampleState, record: bool = False) -> None:
    problem = git_dir_problem(place, ex, state, record) or work_tree_problem(place, ex)
    if problem:
        raise not_clean(problem)


def example_checkout(pg, git: List[str], plan: Plan, temp: Path, place: Path, data: bytes) -> ExampleState:
    """The example's repository at `place`, from the bundle's bytes (already checked): init and its clean check,
    the bundle (a copy in `temp`) unbundled, then, by Python, the ref, the files of the commit Git lists, and the
    index; then the example's checks."""
    ex = plan.example
    write_file(temp, f"{ex.name}.bundle", data)
    make_folder(place)
    init_repo(pg, git, place)
    try:
        info = os.lstat(place / ".git" / "config")
        top = _Folder(place / ".git")
        try:
            config = top.read("config", info)
        finally:
            top.close()
    except OSError as exc:
        raise not_clean(f".git/config: {exc}")
    if config is None:
        raise not_clean(".git/config changed while read")
    check_git(pg, place)  # again, after the read: the bytes kept are a clean init's, and held to it from here
    answer = pg._Small()
    run_git(pg, git, place, ["bundle", "unbundle", str(temp / f"{ex.name}.bundle")], answer, "bundle unbundle")
    if bytes(answer.data) != f"{ex.commit} {EXAMPLE_REF}\n".encode("ascii"):
        raise not_clean(f"bundle unbundle printed {bytes(answer.data)[:200]!r}")
    write_file(place, ".git/refs/heads/main", ex.commit.encode("ascii") + b"\n")
    listed = _Capped(OBJECTS_CAP)
    run_git(pg, git, place, ["cat-file", "--batch-all-objects", "--batch"], listed, "cat-file")
    files = example_files(bytes(listed.data), ex)
    for rel, content in sorted(files):
        write_file(place, rel, content)
    state = ExampleState(config, index_bytes([(rel, object_id(b"blob", content)) for rel, content in files]))
    write_file(place, ".git/index", state.index)
    check_example(place, ex, state, record=True)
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
            ex = plan.example
            out.step("example-commit")
            temp = folder.path / (EXAMPLE_TEMP + secrets.token_hex(8))
            make_folder(temp, 0o700)
            data, origin = example_bundle(pg, git, plan, temp)
            out.step("example-checkout")
            state = example_checkout(pg, git, plan, temp, folder.path.joinpath(*ex.path.split("/")), data)
            remove_folder(temp)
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
    """The bundle-building command's file, with its parent's real path: its parent a folder, never inside a folder
    named .git in any case (a repository's own files), and nothing at the name yet, a link included."""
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


def place_bundle(bundle: Path, target: Path) -> None:
    """The bundle at the target by a hard link: an exclusive create, which never follows a link at the target."""
    try:
        os.link(bundle, target)
    except FileExistsError:
        raise Refused("out-exists")
    except OSError as exc:
        raise cannot_write(exc)


def build_bundle(raw_out: str, out: Output, script: Path, example: Optional[str] = None) -> None:
    """The bundle-building command: the example's bundle, made from the source repository and checked out once,
    in a folder made beside the file and removed, then linked at the file. Once the link exists the bundle is
    whole at the file: an interrupt after that point still reports done."""
    out.step("read-manifest")
    plan = read_plan(script, example, bundle=True)
    pg = load_git(plan)
    ex = plan.example
    out.step("check-target")
    target = check_out(raw_out)
    out.step("find-git")
    git = find_git(pg)
    folder: Optional[BuildFolder] = None
    done: dict = {}
    placed: Optional[Tuple[int, int]] = None
    try:
        with signals_held(defer=True):
            folder = BuildFolder(target.parent, BUNDLE_TEMP + secrets.token_hex(8))
        out.step("example-commit")
        data, _ = example_bundle(pg, git, plan, folder.path, repository_only=True)
        out.step("example-checkout")
        example_checkout(pg, git, plan, folder.path, folder.path / "checkout", data)
        out.step("move-into-place")
        bundle = folder.path / f"{ex.name}.bundle"
        done = {"event": "done", "bundle": str(target), "commit": ex.commit}
        placed = identity(os.lstat(bundle))
        place_bundle(bundle, target)
        raise _Placed()  # the folder goes in one place, below, whether the bundle landed or not
    except BaseException as exc:
        with signals_held():  # no further signal cuts the decision or the removal short
            left = folder.remove() if folder is not None else None
            try:
                landed = placed is not None and identity(os.lstat(target)) == placed
            except OSError:
                landed = False
            if not (done and landed):
                out.left = left
                if isinstance(exc, _Placed):
                    raise Refused("out-exists")  # linked, then replaced at once by something else
                raise
            if left:
                done["left"] = left  # the bundle is in place; the folder beside it could not be removed
                _log(f"new_workspace: the folder beside the bundle could not be removed: {left}")
            out.end(done)


class _Placed(BaseException):
    """The bundle is linked at its file: the end of the bundle-building command's work, taken through its cleanup."""


def _on_stop(signum, frame):
    block_stops()  # before the raise: no second stop can land between it and the cleanup
    if not _final:  # once the last event is printing, the outcome is decided
        raise Interrupted()


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Make a new workspace from this template (see README.md).")
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("target", nargs="?", help="the new workspace's folder: absent, or an empty folder")
    where.add_argument("--build-example-bundle", metavar="OUT")
    parser.add_argument("--example", metavar="NAME")
    parser.add_argument("--json", action="store_true", help="one JSON object per line")
    return parser.parse_args(argv)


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
