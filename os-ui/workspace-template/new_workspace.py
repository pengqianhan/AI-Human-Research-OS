#!/usr/bin/env python3
"""Make a new workspace from this template: the command-line twin of the app's New workspace.

    uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/new_workspace.py <target> [--json]

Start it isolated and without bytecode (`python -I -B`): the start is the caller's, and the app must pass
both too. The script also turns bytecode writing off first thing. What it writes is what manifest.json
beside it names, and nothing else: copies of the source's files (an explicit list of files, never a
folder walk), the stubs kept in stubs/, relative links to the five shipped skills, and paper-wiki/viz.html.
What lies in the folder after the rename is not guarded (README.md, Limits).

This code starts no program from the build folder and no child Python, and reads nothing from the build folder
but its own state (the folder's stat as it is made, renamed, or removed, and the clean-init check of its
.git, which follows no link). Git is the only program the command starts (what a planted .git can make
`git init` itself start is in README.md, Limits), and on macOS, when PATH's first git is the /usr/bin/git shim,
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
`git --version` and the init run only with the build folder as their working folder. No `git add`, no
commit, no `git config`, no name or email.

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
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import secrets  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import stat  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
import types  # noqa: E402
from contextlib import contextmanager  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Dict, List, Optional, Tuple  # noqa: E402

FORMAT = 1
TEMPLATE_DIR = ("os-ui", "workspace-template")  # where this script sits below the source root
BUILD_PREFIX = ".new-workspace-"  # the folder built beside the target, before it is renamed onto it
STEPS = ("read-manifest", "check-target", "find-git", "git-init", "copy-files", "write-stubs", "make-links", "render-viz",
         "move-into-place")
# research-project-manager's guarded Git, used as it is (the manifest must copy it).
GIT_MODULE = "research-skills-hub/open-paper-skills/research-project-manager/scripts/project_git.py"
GIT_NAMES = ("find_git", "git_env", "locate", "init_command", "clean_init_problem_at", "_run", "_Small", "_Stop",
             "DEADLINE", "MIN_GIT")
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
class Plan:
    """What one workspace gets, checked whole before anything is written."""

    root: Path
    copies: List[str] = field(default_factory=list)
    stubs: Dict[str, str] = field(default_factory=dict)  # workspace path -> source path (root-relative)
    links: Dict[str, str] = field(default_factory=dict)  # workspace path -> link target
    generated: List[str] = field(default_factory=list)
    read: Dict[str, Tuple[bytes, bool]] = field(default_factory=dict)  # source files read once: executed and copied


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

    example = data.get("example")
    if not isinstance(example, dict) or example.get("path") is not None:
        raise Refused("bad-manifest", entry="example", rule="not-in-this-stage")

    _check_destinations(plan)
    return plan


def _folders(paths) -> set:
    return {"/".join(rel.split("/")[:i]) for rel in paths for i in range(1, rel.count("/") + 1)}


def _check_destinations(plan: Plan) -> None:
    """Every workspace path: manifest names, written once, and never inside another written path, each
    compared lower-cased, as a case-folding file system compares manifest names."""
    seen: Dict[str, str] = {}  # lower-cased -> as written
    for paths in (plan.copies, plan.stubs, plan.links, plan.generated):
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


def build(raw_target: str, out: Output, script: Path) -> None:
    """Every step, then the done event. Once the rename has completed, the workspace is whole at the target:
    an interrupt after that point still reports done, and nothing is removed."""
    out.step("read-manifest")
    plan = read_plan(script)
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
    try:
        with signals_held(defer=True):  # from the mkdir until `folder` is bound, inside this try
            folder = BuildFolder(target.parent)
        out.step("git-init")
        git_init(pg, git, folder.path)
        out.step("copy-files")
        copy_files(plan, folder.path, [(rel, rel) for rel in plan.copies])
        out.step("write-stubs")
        copy_files(plan, folder.path, [(src, dest) for dest, src in sorted(plan.stubs.items())])
        out.step("make-links")
        linked, copied = make_links(plan, folder.path)
        out.step("render-viz")
        render(plan, viz, folder.path)
        done = {"event": "done", "target": str(target), "linked": linked, "copied": copied, "notes": notes}
        out.step("move-into-place")
        check_git(pg, folder.path)  # again: what changed .git during the build is refused here
        move_into_place(folder.path, target, existed)
        out.end(done)
    except BaseException:
        with signals_held():  # no further signal cuts the decision or the removal short
            if not (done and folder is not None and folder.landed(target)):
                if folder is not None:
                    out.left = folder.remove()
                raise
            out.end(done)


def _on_stop(signum, frame):
    block_stops()  # before the raise: no second stop can land between it and the cleanup
    if not _final:  # once the last event is printing, the outcome is decided
        raise Interrupted()


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Make a new workspace from this template (see README.md).")
    parser.add_argument("target", help="the new workspace's folder: absent, or an empty folder")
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
            build(args.target, out, script or Path(__file__))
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
