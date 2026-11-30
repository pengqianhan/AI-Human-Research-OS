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

The target may not exist yet; if it exists it must be an empty folder (hidden
files count), and it may not be the source or lie inside it. Everything is
built in a new folder beside the target, named BUILD_PREFIX plus random hex,
and renamed onto the target at the end; any failure removes that folder, so
nothing is left at the target. The system's temporary folder is never used.

The workspace is a Git repository with no commit: `git init` on branch main,
with an empty template. Which Git, its environment, its runner, the init's
command line, and the check of what a clean init writes are
research-project-manager's reviewed rule (scripts/project_git.py), loaded from
the source's copy the manifest names; this file writes no twin of it. The
lookup runs before anything is written and starts no Git, so `no-git` writes
nothing; `git --version` and the init run only with the build folder as their
working folder. No `git add`, no commit, no `git config`, no name or email.

Output is data, not sentences (the screen's words belong to the app): one
event per line, JSON with --json. The events, the step names, and the fixed
reason codes are listed in README.md beside this script. Exit 0 when done, 1
on a reason, 2 on a usage error (argparse's own).

Standard library only, Python 3.12.
"""

from __future__ import annotations

import argparse
import errno
import importlib.util
import json
import os
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import time
import traceback
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

FORMAT = 1
TEMPLATE_DIR = ("os-ui", "workspace-template")  # where this script sits below the source root
BUILD_PREFIX = ".new-workspace-"  # the folder built beside the target, before it is renamed onto it
RENDER_TIMEOUT = 120.0  # seconds for one renderer run
STEPS = ("read-manifest", "check-target", "find-git", "git-init", "copy-files", "write-stubs", "make-links", "render-viz",
         "move-into-place")
# research-project-manager's guarded Git, used as it is (the manifest must copy it).
GIT_MODULE = "research-skills-hub/open-paper-skills/research-project-manager/scripts/project_git.py"
# project_git's fixed reasons, as this command's reason codes.
GIT_REASONS = {"git-not-found": "no-git", "git-too-old": "git-too-old", "timed-out": "git-timed-out", "failed": "git-failed"}
NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
O_BINARY = getattr(os, "O_BINARY", 0)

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


# --- The target ------------------------------------------------------------------


def cannot_write(exc: OSError) -> Refused:
    return Refused("cannot-write", os_reason=exc.strerror or str(exc), errno=errno.errorcode.get(exc.errno or 0, ""))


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


def identity(info: os.stat_result) -> Tuple[int, int]:
    return info.st_dev, info.st_ino


def build_name() -> str:
    return BUILD_PREFIX + secrets.token_hex(8)


class BuildFolder:
    """The folder everything is written into, beside the target; removed on failure, only if it is still the
    folder made."""

    def __init__(self, parent: Path):
        self.path = parent / build_name()
        try:
            os.mkdir(self.path, 0o700)  # private while it is built
            self.ident = identity(os.lstat(self.path))
        except OSError as exc:
            raise cannot_write(exc)

    def landed(self, target: Path) -> bool:
        """Whether the rename onto the target completed: the build name is gone and the target is this folder."""
        try:
            return not os.path.lexists(self.path) and identity(os.lstat(target)) == self.ident
        except OSError:
            return False

    def remove(self) -> None:
        with signals_held():  # a second SIGINT or SIGTERM does not cut the removal short
            try:
                info = os.lstat(self.path)
            except OSError:
                return
            if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode) and identity(info) == self.ident:
                shutil.rmtree(self.path, ignore_errors=True)


@contextmanager
def signals_held():
    """SIGINT and SIGTERM ignored while the block runs (main thread only; elsewhere a no-op)."""
    saved = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            saved[sig] = signal.signal(sig, signal.SIG_IGN)
    except ValueError:  # not the main thread
        pass
    try:
        yield
    finally:
        for sig, handler in saved.items():
            signal.signal(sig, handler)


def read_source(root: Path, rel: str) -> Tuple[bytes, bool]:
    """A checked source file's bytes and whether it is executable, opened without following a link."""
    path = root.joinpath(*rel.split("/"))
    try:
        fd = os.open(path, os.O_RDONLY | O_NOFOLLOW | O_BINARY)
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


def write_new(folder: Path, rel: str, data: bytes, executable: bool) -> None:
    """A new file at `rel` inside the build folder; the mode follows the umask, as any new file does."""
    path = folder.joinpath(*rel.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | O_NOFOLLOW | O_BINARY, 0o755 if executable else 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def copy_files(plan: Plan, folder: Path, pairs: List[Tuple[str, str]]) -> None:
    for src, dest in pairs:
        data, executable = read_source(plan.root, src)
        try:
            write_new(folder, dest, data, executable)
        except OSError as exc:
            raise cannot_write(exc)


def make_link(target: str, path: Path) -> None:
    os.symlink(target, path, target_is_directory=True)


def make_links(plan: Plan, folder: Path) -> Tuple[List[str], List[str]]:
    """(linked, copied): each skill link, or, where a link cannot be made, the skill's copies at its path."""
    linked, copied = [], []
    for rel, target in sorted(plan.links.items()):
        path = folder.joinpath(*rel.split("/"))
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise cannot_write(exc)
        try:
            make_link(target, path)
            linked.append(rel)
            continue
        except OSError:
            pass  # no right to make links here (Windows without Developer Mode, some file systems)
        base = link_target(rel, target)
        copy_files(plan, folder, [(c, rel + c[len(base):]) for c in plan.copies if c.startswith(base + "/")])
        copied.append(rel)
    return linked, copied


def render(plan: Plan, folder: Path) -> None:
    """Each generated file, by the workspace's own copy of its renderer, run as this Python."""
    for rel in plan.generated:
        command = [sys.executable, "-I", "-B", RENDERERS[rel], os.path.dirname(rel), "--output", rel]
        try:
            done = subprocess.run(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, timeout=RENDER_TIMEOUT, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            raise Refused("render-failed", path=rel, timed_out=True)
        except OSError as exc:
            raise Refused("render-failed", path=rel, os_reason=exc.strerror or str(exc))
        if done.returncode != 0 or not folder.joinpath(*rel.split("/")).is_file():
            sys.stderr.write((done.stdout + done.stderr).decode("utf-8", "replace")[-8000:])  # for the log only
            raise Refused("render-failed", path=rel, exit=done.returncode)


# --- Git: research-project-manager's guarded rule, used as it is ---------------------------
#
# Each project_git name used here, the private runner (_run, _Small, _Stop) included, is pinned
# by name and call shape in tests/test_git.py, so a change to project_git.py fails that test
# before it can change what this file does. Each guard lives in project_git.py and is
# reviewed there (its docstring, items 1-10 of os-build/step3-split-and-git.md section 5.6).


def _log(line: str) -> None:
    """Git's stderr and the clean check's findings: for the log only, never a result."""
    sys.stderr.write(line.rstrip("\n") + "\n")


def load_git(plan: Plan):
    """project_git.py from the source's copy that the manifest names, checked as any copy is, writing no
    bytecode beside it (the source may be someone's live checkout)."""
    path = check_source(plan.root, GIT_MODULE)
    spec = importlib.util.spec_from_file_location("project_git_for_new_workspace", path)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise Refused("bad-source", rule="git-module", entry=GIT_MODULE, error=type(exc).__name__)
    finally:
        sys.dont_write_bytecode = previous
    return module


def find_git(pg) -> List[str]:
    """The Git to run, by the rule alone: no Git process starts (on macOS, when PATH's first git is the
    /usr/bin/git shim, only /usr/bin/xcode-select -p runs). None is `no-git`, before anything is written."""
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
    command, reason = pg.locate(folder, git=git, deadline=pg.DEADLINE, log=_log)
    if command is None:
        raise git_refused(pg, reason)
    until = time.monotonic() + pg.DEADLINE
    try:
        pg._run(pg.init_command(command, folder), folder, pg.git_env(), until, pg._Small(), "init", _log)
    except pg._Stop as stop:
        raise git_refused(pg, stop.reason)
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


class Output:
    """One event per line: JSON with --json, else the same fields as plain tokens."""

    def __init__(self, as_json: bool):
        self.as_json = as_json
        self.finished = False  # set as the done or failed event is printed; nothing follows it
        self.last = ""

    def end(self, event: dict) -> None:
        if not self.finished:
            self.finished, self.last = True, event["event"]
            self.emit(event)

    def emit(self, event: dict) -> None:
        if self.as_json:
            line = json.dumps(event, ensure_ascii=False)
        else:
            fields = [f"{k}={v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}"
                      for k, v in event.items() if k != "event"]
            line = " ".join([event["event"], *fields])
        print(line, flush=True)

    def step(self, name: str) -> None:
        self.emit({"event": "step", "step": name})


def build(raw_target: str, out: Output, script: Path) -> None:
    """Every step, then the done event. Once the rename has completed, the workspace is whole at the target:
    an interrupt after that point still reports done, and nothing is removed."""
    out.step("read-manifest")
    plan = read_plan(script)
    out.step("check-target")
    target, existed, notes = check_target(raw_target, plan.root)
    for note in notes:
        out.emit({"event": "note", **note})
    out.step("find-git")
    pg = load_git(plan)
    git = find_git(pg)
    folder = BuildFolder(target.parent)
    done: dict = {}
    try:
        out.step("git-init")
        git_init(pg, git, folder.path)
        out.step("copy-files")
        copy_files(plan, folder.path, [(rel, rel) for rel in plan.copies])
        out.step("write-stubs")
        copy_files(plan, folder.path, [(src, dest) for dest, src in sorted(plan.stubs.items())])
        out.step("make-links")
        linked, copied = make_links(plan, folder.path)
        out.step("render-viz")
        render(plan, folder.path)
        done = {"event": "done", "target": str(target), "linked": linked, "copied": copied, "notes": notes}
        out.step("move-into-place")
        check_git(pg, folder.path)  # again: what changed .git during the build is refused here
        move_into_place(folder.path, target, existed)
        out.end(done)
    except BaseException:
        if not (done and folder.landed(target)):
            folder.remove()
            raise
        out.end(done)


class Interrupted(BaseException):
    """SIGTERM, turned into an exception so that the build folder is removed."""


def _on_sigterm(signum, frame):
    raise Interrupted()


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Make a new workspace from this template (see README.md).")
    parser.add_argument("target", help="the new workspace's folder: absent, or an empty folder")
    parser.add_argument("--json", action="store_true", help="one JSON object per line")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None, script: Optional[Path] = None) -> int:
    args = parse_args(argv)
    out = Output(args.json)
    previous = signal.signal(signal.SIGTERM, _on_sigterm)
    try:
        build(args.target, out, script or Path(__file__))
    except Refused as refused:
        out.end({"event": "failed", "reason": refused.reason, **refused.detail})
    except (KeyboardInterrupt, Interrupted):
        out.end({"event": "failed", "reason": "interrupted"})  # nothing, if done was already printed
    except Exception as exc:  # a fault here: the build folder is already removed
        traceback.print_exc(file=sys.stderr)
        out.end({"event": "failed", "reason": "internal", "error": type(exc).__name__})
    finally:
        signal.signal(signal.SIGTERM, previous)
    return 0 if out.finished and out.last == "done" else 1


if __name__ == "__main__":
    raise SystemExit(main())
