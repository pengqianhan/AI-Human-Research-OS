"""Guarded Git for research-project-manager: which Git, `git init` for a project, and one read.

    locate(workspace)                         -> (command, "") or (None, reason)
    init_project(command, folder, projects)   -> "" or reason
    tracked_count(command, workspace, rel)    -> (count, "") or (None, reason)

This is the first place a program runs a Git write for the user, so every
command runs under the guards below, named beside the line that enforces them.
It never commits, never runs `git add`, and writes no config beyond what
`git init` itself writes (never a name or an email). Git's stderr is kept,
capped, for the caller's `log` only; what the user reads is a fixed text.

The twin of os-harness/git_state.py (which Git, the environment, the guard
arguments, the deadline, fixed reasons). The skill is installed by link or
copy into other folders, so it cannot import the harness: the two are
reimplementations of one design, and a change to either is made to both.

The security review of os-build/step3-split-and-git.md §5.6, one line per item
(tests in test_project_git.py; "control" means the test also shows the hostile
thing fires without the guard, and skips when it cannot fire there):
 1. Which repository: explicit --git-dir/--work-tree; the folder's real path is
    <workspace>/projects-folder/<Name> (no link on the way); init only when .git
    is absent, never again; a .git file or link refused; init leaves no
    core.worktree or absolute path. InitTest (test_a_work_tree_elsewhere_...
    is the control for core.worktree; test_new_and_adopt_through_a_linked_path),
    AdoptCliTest.test_git_file_and_link (control), ExampleFlowTest (a project's
    own .git folder is left byte for byte).
 2. Which Git: an absolute PATH entry outside the workspace, not the macOS stub,
    2.45 or later. WhichGitTest, FakeGitTest.test_git_older_than_the_floor,
    HostileCliTest.test_planted_git (control).
 3. Configuration: no global or system config, an empty --template=, -c for
    core.hooksPath, core.fsmonitor, core.attributesFile. HostileCliTest:
    test_global_template_dir_and_default_branch, test_global_hooks_path,
    test_env_git_config_global (controls: a plain init); test_global_fsmonitor
    and test_clean_filter (an init reads no index and adds nothing, so their
    controls are a plain status and a plain add in what new and adopt made);
    TrackedTest.test_hostile_workspace_config (control). Signing: not
    applicable, nothing here commits.
 4. What gets committed: not applicable; nothing is committed or added, so no
    file, link, size, or .env is staged. Every HostileCliTest asserts no commit.
 5. Identity: never written; the new config has no user. entry.
    HostileCliTest.test_global_identity_is_not_written (control: a plain git
    reads the hostile HOME's user.name).
 6. Concurrency: by instruction only. SKILL.md tells the root agent to check
    the Write Lease (`H sessions --json`) before adopt; this file reads no
    harness session.
 7. Environment: every GIT_* variable dropped. CommandTest.test_environment;
    HostileCliTest: test_env_git_template_dir, test_env_git_dir,
    test_env_git_work_tree, test_env_git_config_global (each with its
    control), test_everything_at_once. Line endings and long paths on Windows:
    not applicable to an init with no commit and a read of the index;
    core.autocrlf=false and core.longpaths=true are passed anyway, as the twin does.
 8. Bounds: one deadline per operation, the process group killed at it, stdout
    and stderr capped, Git's stderr to `log` only, fixed texts. FakeGitTest
    (test_the_deadline_bounds_the_lookup_and_the_init, test_entry_cap,
    test_a_failed_init_leaves_no_git), TrackedTest.test_a_config_that_hangs_...
 9. Twin: new and adopt run every Git command through this file, and only
    --version, init, and ls-files; both build the same init argv; none names
    an existing project's .git. RecordingGitTest.
10. Threat model: the project folder (an agent may have written its
    .gitattributes or .git), the user's HOME, and the environment are hostile
    inputs. The workspace's .git/config is the user's own repository, read once
    with the same guards (TrackedTest.test_hostile_workspace_config); a hostile
    one can still make the read fail or time out, which refuses adopt, or hide
    index entries, but it cannot run a program through the read.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

# The harness's floor (git_state.MIN_GIT): --no-lazy-fetch is 2.45, and a project
# made here must be one the harness can read. --initial-branch is 2.28.
MIN_GIT = (2, 45)
DEADLINE = 10.0  # seconds for one operation (lookup, init, or read), every command in it included
KILL_GRACE = 1.0  # seconds to reap a Git killed at the deadline, and again for its pipes
SMALL_CAP = 4 * 1024  # bytes of stdout from --version and init
TOKEN_CAP = 8 * 1024  # bytes in one ls-files entry; a longer one fails the read
STDERR_CAP = 16 * 1024  # bytes of Git's stderr kept for `log`
BRANCH = "main"  # the initial branch, since the user's init.defaultBranch is not read
DEV_NULL = "/dev/null"  # literally, on every platform, as the twin's DEV_NULL
NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
VERSION = re.compile(r"^git version (\d+)\.(\d+)")

# The fixed reasons, and what the user reads for each.
REASONS = {
    "git-not-found": "no Git was found in an absolute PATH entry outside the workspace "
                     "(the macOS Command Line Tools stub does not count)",
    "git-too-old": f"the Git found is older than {MIN_GIT[0]}.{MIN_GIT[1]}",
    "timed-out": f"Git did not finish within {DEADLINE:g} seconds",
    "failed": "Git failed",
    "not-project-folder": "the folder is not a real folder directly under projects-folder/ (it, or a folder above it, is a link)",
    "git-exists": "the folder already has a .git",
    "git-file-or-link": ".git is a file or a link, which points at a repository elsewhere",
    "refused": ".git holds a commondir file, which names another repository's config",
    "no-private-folder": "no folder outside the workspace on the project's file system could be made for the init",
    "moved": "the project folder was moved or replaced while Git ran",
    "moved-git-left": "the project folder was moved while Git ran, and the .git this run moved into it could not be removed",
    "not-moved-in": "the new .git could not be moved into the project folder (a .git appeared there, or the folder refused it)",
    "replaced": "the .git now in the project folder is not the one this run made",
}
LEAVES_GIT = frozenset({"moved-git-left", "replaced"})  # after these, a .git is still in the folder

Log = Callable[[str], None]
Probe = Callable[[List[str], float], int]


def _quiet(line: str) -> None:
    """The default log: Git's stderr is never printed."""


def chooses_the_program(key: str) -> bool:
    """A variable that decides which program runs as `git` behind a path find_git accepted: the macOS
    /usr/bin/git shim follows DEVELOPER_DIR, SDKROOT, and TOOLCHAINS to an xcrun, and the dynamic loader
    takes DYLD_* (macOS) and LD_* (Linux) to load code into it. PATH itself is trusted: find_git takes the
    first absolute entry outside the workspace, as review item 2 allows."""
    key = key.upper()
    return key in ("DEVELOPER_DIR", "SDKROOT", "TOOLCHAINS") or key.startswith(("DYLD_", "LD_"))


def git_env(inherited: Optional[Mapping[str, str]] = None) -> Dict[str, str]:
    """The environment every git command here gets (the twin's git_env)."""
    source = os.environ if inherited is None else inherited
    env = {key: value for key, value in source.items()
           if not key.upper().startswith("GIT_")  # every GIT_* dropped
           and not chooses_the_program(key)}  # nor what picks the program behind an accepted git path
    env["GIT_CONFIG_NOSYSTEM"] = "1"  # no system config
    env["GIT_CONFIG_GLOBAL"] = DEV_NULL  # no global config: no init.templateDir, init.defaultBranch, hooks, or user
    env["GIT_ATTR_NOSYSTEM"] = "1"  # no system attributes
    env["GIT_GRAFT_FILE"] = DEV_NULL  # no info/grafts
    env["GIT_ALLOC_LIMIT"] = "256m"  # no single heap allocation over 256 MiB
    return env


def guard_args(git_dir: Path, work_tree: Path) -> List[str]:
    """Before the subcommand, on every git call that names a repository."""
    return [
        f"--git-dir={git_dir}",  # no discovery: only this .git, never a repository above it
        f"--work-tree={work_tree}",  # and core.worktree is overridden
        "--no-lazy-fetch",  # a partial clone's missing object fails instead of starting a fetch
        "--no-replace-objects",
        "--no-optional-locks",  # no index refresh written
        "--literal-pathspecs",  # a path is a path
        "-c",
        "protocol.allow=never",  # every transport refused
        "-c",
        "core.fsmonitor=false",  # no fsmonitor hook or daemon (reading an index would start one)
        "-c",
        f"core.hooksPath={DEV_NULL}",  # no hook found (init runs reference-transaction)
        "-c",
        f"core.attributesFile={DEV_NULL}",  # no global attributes file
        "-c",
        "core.autocrlf=false",  # line-ending conversion off
        "-c",
        "core.longpaths=true",  # Git for Windows reads paths over 260 characters (ignored elsewhere)
    ]


def init_command(git: Sequence[str], folder: Path) -> List[str]:
    """The one command that makes a project's repository."""
    return [
        *git,
        *guard_args(folder / ".git", folder),
        "init",
        "--quiet",
        "--template=",  # empty: no template copied, so no hooks from init.templateDir or GIT_TEMPLATE_DIR
        f"--initial-branch={BRANCH}",
    ]


def ls_files_command(git: Sequence[str], workspace: Path, rel: str) -> List[str]:
    """The one read: what the workspace's index holds under `rel` (no trailing slash, so a gitlink matches)."""
    return [*git, *guard_args(workspace / ".git", workspace), "ls-files", "-z", "--cached", "--", rel]


# --- Which Git ---------------------------------------------------------------


def is_executable(path: str) -> bool:
    try:
        return os.path.isfile(path) and (os.name == "nt" or os.access(path, os.X_OK))
    except OSError:
        return False


def real_path(path: str) -> Optional[str]:
    try:
        return str(Path(path).resolve(strict=True))
    except (OSError, RuntimeError):
        return None


def xcode_select(command: List[str], timeout: float) -> int:
    """The probe for the macOS stub; tests replace it, since the stub cannot be staged."""
    try:
        return subprocess.run(  # with Git's environment: DEVELOPER_DIR would make the stub look installed
            command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout,
            env=git_env(),
        ).returncode
    except (OSError, subprocess.TimeoutExpired):
        return -1


def find_git(
    env: Optional[Mapping[str, str]] = None,
    outside: Sequence[str] = (),
    platform: str = sys.platform,
    exists: Callable[[str], bool] = is_executable,
    real: Callable[[str], Optional[str]] = real_path,
    probe: Probe = xcode_select,
    timeout: float = DEADLINE,
) -> Optional[str]:
    """The git to run (the twin's find_git): absolute PATH entries only; on Windows
    only git.com or git.exe; never one whose real path lies in a folder of
    `outside`; never the macOS stub /usr/bin/git without the Command Line Tools."""
    source = os.environ if env is None else env
    windows = platform == "win32"
    key = next((k for k in source if (k.upper() == "PATH" if windows else k == "PATH")), None)
    entries = (source.get(key) or "").split(";" if windows else ":") if key else []
    if windows:
        entries = [e[1:-1] if len(e) > 1 and e.startswith('"') and e.endswith('"') else e for e in entries]
        absolute = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\[^\\])")
        entries = [e for e in entries if absolute.match(e)]  # absolute PATH entries only
    else:
        entries = [e for e in entries if e.startswith("/")]  # absolute PATH entries only

    def fold(path: str) -> str:
        return path.lower() if windows else path

    sep = "\\" if windows else "/"
    roots = [fold(real(root) or root) for root in outside]

    def within(path: str) -> bool:
        resolved = real(path)
        if resolved is None:
            return True  # a path that cannot be resolved counts as inside, so it is not used
        resolved = fold(resolved)
        return any(resolved == r or resolved.startswith(r.rstrip("\\/") + sep) for r in roots)

    names = ["git.com", "git.exe"] if windows else ["git"]
    found = None
    for entry in entries:
        for name in names:
            candidate = entry.rstrip("\\/") + sep + name
            if exists(candidate) and not within(candidate):  # not inside the workspace
                found = candidate
                break
        if found:
            break
    if found is None:
        return None
    if platform == "darwin" and found.startswith("/usr/bin/"):
        if probe(["/usr/bin/xcode-select", "-p"], timeout) != 0:  # the stub opens an install dialog when run
            return None
    return found


# --- Running a command within the deadline ------------------------------------


class _Stop(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _kill_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def _close(stream) -> None:
    try:
        stream.close()
    except (OSError, ValueError):
        pass


class _Run:
    """One git process: stdout to `sink` as it arrives, stderr capped, killed at `until`."""

    def __init__(self, command: List[str], cwd: str, env: Dict[str, str], until: float, sink: Callable[[bytes], bool]):
        self.timed_out = False
        self.stopped = False
        self.stderr = bytearray()
        self.proc = subprocess.Popen(
            command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=os.name != "nt",  # its own process group, so the kill ends all of it
            creationflags=NO_WINDOW,
        )
        out = threading.Thread(target=self._read_out, args=(sink,), daemon=True)
        err = threading.Thread(target=self._read_err, daemon=True)
        out.start()
        err.start()
        try:
            self.code = self.proc.wait(timeout=max(0.0, until - time.monotonic()))  # what is left of the deadline
        except subprocess.TimeoutExpired:
            self.timed_out = True
            self._kill()
            try:
                self.code = self.proc.wait(timeout=KILL_GRACE)
            except subprocess.TimeoutExpired:
                self.code = None
        except BaseException:
            self._kill()
            raise
        grace_end = max(until, time.monotonic()) + KILL_GRACE / 2
        for thread in (out, err):
            thread.join(timeout=max(0.0, grace_end - time.monotonic()))
        if out.is_alive() or err.is_alive():  # a pipe still held open, by a child of Git: the answer is not whole
            self.timed_out = True
            self._kill(group=True)  # the leader may be gone while its group lives on
            for thread in (out, err):
                thread.join(timeout=KILL_GRACE / 4)
        # A stream is closed by its own reader when it ends: closing one its reader still blocks on would
        # block here until the child holding the pipe exits (review finding F9).

    def _kill(self, group: bool = False) -> None:
        try:
            if os.name != "nt" and group:
                os.killpg(self.proc.pid, signal.SIGKILL)  # the group outlives its leader while a member lives
            elif self.proc.poll() is None:
                _kill_tree(self.proc.pid)
        except OSError:
            pass

    def _read_out(self, sink: Callable[[bytes], bool]) -> None:
        try:
            while True:
                chunk = self.proc.stdout.read1(65536)
                if not chunk:
                    return
                if not sink(chunk):  # an output cap: stop reading and end the process
                    self.stopped = True
                    self._kill()
                    return
        except (OSError, ValueError):
            return
        finally:
            _close(self.proc.stdout)  # a reader outliving the call closes its own stream

    def _read_err(self) -> None:
        try:
            while True:
                chunk = self.proc.stderr.read1(65536)
                if not chunk:
                    return
                room = STDERR_CAP - len(self.stderr)
                if room > 0:
                    self.stderr += chunk[:room]
        except (OSError, ValueError):
            return
        finally:
            _close(self.proc.stderr)

    def stderr_text(self) -> str:
        return " ".join(self.stderr.decode("utf-8", "replace").split())[:2000]


class _Small:
    def __init__(self):
        self.data = bytearray()

    def __call__(self, chunk: bytes) -> bool:
        self.data += chunk
        return len(self.data) <= SMALL_CAP

    def text(self) -> str:
        return self.data.decode("utf-8", "replace").strip()


class _Count:
    """Counts NUL-terminated entries as they stream; keeps nothing but the count and one partial entry."""

    def __init__(self):
        self.count = 0
        self.pending = 0

    def __call__(self, chunk: bytes) -> bool:
        ends = chunk.count(b"\0")
        self.count += ends
        tail = len(chunk) - (chunk.rfind(b"\0") + 1)
        self.pending = tail if ends else self.pending + tail
        return self.pending <= TOKEN_CAP


def _run(command: List[str], cwd: Path, env: Dict[str, str], until: float, sink: Callable[[bytes], bool],
         step: str, log: Log) -> _Run:
    if time.monotonic() >= until:
        raise _Stop("timed-out")
    try:
        result = _Run(command, str(cwd), env, until, sink)
    except OSError as exc:
        log(f"git {step}: could not start: {exc}")
        raise _Stop("failed")
    if result.timed_out:
        log(f"git {step} passed the deadline")
        raise _Stop("timed-out")
    if result.stopped or result.code != 0:
        log(f"git {step}: exit {result.code}: {result.stderr_text()}")  # stderr to the log only
        raise _Stop("failed")
    return result


# --- The operations ------------------------------------------------------------


def locate(
    workspace: Path,
    env: Optional[Mapping[str, str]] = None,
    git: Optional[Sequence[str]] = None,
    deadline: float = DEADLINE,
    log: Log = _quiet,
) -> Tuple[Optional[List[str]], str]:
    """The git command prefix to run, or None and the reason none is usable. Never raises, never writes."""
    until = time.monotonic() + deadline
    base = git_env(env)
    try:
        if git is None:
            found = find_git(base, outside=(str(workspace),), timeout=deadline)
            if found is None:
                return None, "git-not-found"
            command = [found]
        else:
            command = list(git)
        out = _Small()
        _run(command + ["--version"], workspace, base, until, out, "--version", log)
        match = VERSION.match(out.text())
        if not match:
            log("git --version printed no version")
            return None, "failed"
        if (int(match.group(1)), int(match.group(2))) < MIN_GIT:
            return None, "git-too-old"
        return command, ""
    except _Stop as stop:
        return None, stop.reason
    except Exception as exc:  # any error is the fixed reason
        log(f"git lookup: {type(exc).__name__}: {exc}")
        return None, "failed"


def entry_kind(path: Path) -> str:
    """"absent", "folder" (a real directory, not a link or junction), or "other" (a file, a link, anything else)."""
    try:
        info = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return "absent"
    reparse = getattr(info, "st_file_attributes", 0) & 0x400  # FILE_ATTRIBUTE_REPARSE_POINT: a Windows junction
    if stat.S_ISLNK(info.st_mode) or reparse or not stat.S_ISDIR(info.st_mode):
        return "other"
    return "folder"


def project_folder_ok(folder: Path, projects: Path) -> bool:
    """The folder is a real folder whose real path is exactly <projects>/<its name>, with `projects` already real."""
    return entry_kind(folder) == "folder" and folder.parent == projects and Path(os.path.realpath(folder)) == folder


def identity(info: os.stat_result) -> Tuple[int, int]:
    return info.st_dev, info.st_ino


def is_git_name(name: str) -> bool:
    """`.git` in any case: what a case-insensitive file system, and Git on it, take for `.git`."""
    return name.casefold() == ".git"


def repository_shape(git_dir: Path) -> bool:
    """What Git requires of a .git folder (is_git_directory): a regular HEAD file, and objects/ and refs/ folders, none a link."""
    try:
        return (entry_kind(git_dir) == "folder" and stat.S_ISREG(os.lstat(git_dir / "HEAD").st_mode)
                and entry_kind(git_dir / "objects") == "folder" and entry_kind(git_dir / "refs") == "folder")
    except OSError:
        return False


def _config_is_plain(git_dir: Path) -> bool:
    """What init wrote: bare = false, and no core.worktree, no user, and no absolute path."""
    try:
        text = (git_dir / "config").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    bare_false = False
    for line in text.splitlines():
        stripped = line.strip().lower()
        if stripped.startswith("worktree") or stripped.startswith("[user"):
            return False
        if re.fullmatch(r"bare\s*=\s*false", stripped):
            bare_false = True
        _, sep, value = line.partition("=")
        value = value.strip().strip('"')
        if sep and (value.startswith("/") or value.startswith("\\") or re.match(r"^[A-Za-z]:[\\/]", value)):
            return False
    return bare_false


# --- The init: Git never runs on a path inside the workspace -------------------
#
# On POSIX, the project folder is pinned by a chain of descriptors opened without
# following a link (the workspace root, then projects-folder, then <Name>). Git
# runs only in a private 0700 folder outside the workspace on the project's file
# system; the finished .git is checked there and moved into the pinned folder by
# one rename through its descriptor, which never follows a link at the
# destination (a .git link or file there makes it fail). Cleanup goes through
# the same descriptors and removes only the .git this call moved in. Windows has
# no directory descriptors: there the same steps run by path, with the checks
# before and after, so a swap during the init is not closed there, and nothing
# here has run on Windows.

O_DIR = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
FD_SAFE = (os.name != "nt" and hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NOFOLLOW")
           and os.rename in os.supports_dir_fd and os.stat in os.supports_dir_fd
           and os.listdir in os.supports_fd and shutil.rmtree.avoids_symlink_attacks)
PRIVATE_PREFIX = ".research-os-init-"  # the private folder's name starts so


class _Pinned:
    """The project folder held by descriptors, each opened relative to the last without following a link."""

    def __init__(self, folder: Path, projects: Path):
        self._fds: List[int] = []
        try:
            root = self._open(str(projects.parent), None)
            self.parent = self._open(projects.name, root)
            self.fd = self._open(folder.name, self.parent)
        except OSError:
            self.close()
            raise
        self.name = folder.name
        self.ident = identity(os.fstat(self.fd))

    def _open(self, name: str, dir_fd: Optional[int]) -> int:
        fd = os.open(name, O_DIR, dir_fd=dir_fd)
        self._fds.append(fd)
        return fd

    def names(self) -> List[str]:
        return os.listdir(self.fd)

    def git_ident(self) -> Optional[Tuple[int, int]]:
        try:
            info = os.stat(".git", dir_fd=self.fd, follow_symlinks=False)
        except FileNotFoundError:
            return None
        return identity(info) if stat.S_ISDIR(info.st_mode) else (-1, -1)

    def move_in(self, work: Path) -> None:
        src = os.open(str(work), O_DIR)
        try:
            os.rename(".git", ".git", src_dir_fd=src, dst_dir_fd=self.fd)
        finally:
            os.close(src)

    def remove_git(self) -> None:
        shutil.rmtree(".git", dir_fd=self.fd)

    def still_named(self) -> bool:
        try:
            return identity(os.stat(self.name, dir_fd=self.parent, follow_symlinks=False)) == self.ident
        except OSError:
            return False

    def remove_self(self) -> None:
        shutil.rmtree(self.name, dir_fd=self.parent)

    def close(self) -> None:
        while self._fds:
            os.close(self._fds.pop())


class _ByPath:
    """The same steps by path, where there are no directory descriptors (Windows): not closed against a swap."""

    def __init__(self, folder: Path, projects: Path):
        if not project_folder_ok(folder, projects):
            raise NotADirectoryError(str(folder))
        self.folder, self.name = folder, folder.name
        self.ident = identity(os.lstat(folder))

    def names(self) -> List[str]:
        return os.listdir(self.folder)

    def git_ident(self) -> Optional[Tuple[int, int]]:
        kind = entry_kind(self.folder / ".git")
        return None if kind == "absent" else identity(os.lstat(self.folder / ".git")) if kind == "folder" else (-1, -1)

    def move_in(self, work: Path) -> None:
        os.rename(work / ".git", self.folder / ".git")

    def remove_git(self) -> None:
        shutil.rmtree(self.folder / ".git")

    def still_named(self) -> bool:
        try:
            return project_folder_ok(self.folder, self.folder.parent) and identity(os.lstat(self.folder)) == self.ident
        except OSError:
            return False

    def remove_self(self) -> None:
        shutil.rmtree(self.folder)

    def close(self) -> None:
        pass


def pin(folder: Path, projects: Path):
    """The project folder, pinned (or by path where there are no directory descriptors); OSError when it is not one."""
    if folder.parent != projects:
        raise NotADirectoryError(str(folder))
    return _Pinned(folder, projects) if FD_SAFE else _ByPath(folder, projects)


def pinned_names(folder: Path, projects: Path) -> List[str]:
    """The folder's entries, read through the pinned folder; empty when it cannot be pinned."""
    try:
        place = pin(folder, projects)
    except OSError:
        return []
    try:
        return place.names()
    finally:
        place.close()


def remove_folder(folder: Path, projects: Path, expect: Tuple[int, int]) -> bool:
    """Remove `folder`, a copy the caller just made, through projects-folder's descriptor and only while
    the name is still the folder whose (device, inode) is `expect`; never by following a path."""
    try:
        place = pin(folder, projects)
    except OSError:
        return False
    try:
        if place.ident != expect or not place.still_named():
            return False
        place.remove_self()
        return True
    except OSError:
        return False
    finally:
        place.close()


def private_base(device: int, workspace: Path) -> Optional[Path]:
    """Where the private folder goes: the system temporary folder, else the workspace's parent,
    whichever lies outside the workspace on the file system `device`; None when neither does."""
    workspace = Path(os.path.realpath(workspace))
    for base in (tempfile.gettempdir(), str(workspace.parent)):
        try:
            real = Path(os.path.realpath(base))
            if real == workspace or real.is_relative_to(workspace) or not real.is_dir():
                continue
            if os.stat(real).st_dev == device:
                return real
        except OSError:
            continue
    return None


def _take_out(place, ours: Tuple[int, int], log: Log) -> bool:
    """Remove the .git this call moved in, through the pinned folder, only while it is still the same folder."""
    try:
        if place.git_ident() != ours:
            log("cleanup: the .git in the project folder is not the one this call moved in; left as it is")
            return False
        place.remove_git()
        return place.git_ident() is None
    except OSError as exc:
        log(f"cleanup: could not remove the .git this call moved in: {exc}")
        return False


def init_project(
    git: Sequence[str],
    folder: Path,
    projects: Path,
    env: Optional[Mapping[str, str]] = None,
    deadline: float = DEADLINE,
    log: Log = _quiet,
    expect: Optional[Tuple[int, int]] = None,
) -> str:
    """`git init` for `folder`, with no commit: "" when done, else one of REASONS.

    `projects` is the workspace's real projects-folder/; `expect` is the
    folder's (device, inode) when the caller checked it. Runs only when the
    folder has no `.git` in any case; never re-initialises. After a reason in
    LEAVES_GIT a .git is still in the folder; after any other, none this call made.
    """
    try:
        place = pin(folder, projects)
    except OSError:
        return "not-project-folder"
    try:
        return _init_pinned(place, git, projects.parent, env, time.monotonic() + deadline, log, expect)
    finally:
        place.close()


def _git_entry(place) -> str:
    """"" when the folder holds no `.git` in any case, else the reason that refuses the init."""
    if not any(is_git_name(n) for n in place.names()):
        return ""
    return "git-file-or-link" if place.git_ident() == (-1, -1) else "git-exists"


def _init_pinned(place, git, workspace: Path, env, until: float, log: Log, expect) -> str:
    if expect is not None and place.ident != expect:
        return "moved"
    if _git_entry(place):
        return _git_entry(place)
    base = private_base(place.ident[0], workspace)
    if base is None:
        return "no-private-folder"
    try:
        private = Path(tempfile.mkdtemp(prefix=PRIVATE_PREFIX, dir=base))  # mode 0700
    except OSError as exc:
        log(f"private folder: {exc}")
        return "no-private-folder"
    placed: Optional[Tuple[int, int]] = None  # the moved .git's identity, while this call may still take it out
    try:
        work = private / "w"
        work.mkdir(mode=0o700)
        _run(init_command(git, work), work, git_env(env), until, _Small(), "init", log)  # cwd and paths: private only
        made = work / ".git"
        if not repository_shape(made) or not _config_is_plain(made):
            log("git init: the new repository is not the one asked for (its shape or its config)")
            return "failed"
        ours = identity(os.lstat(made))
        if _git_entry(place):  # again, just before the rename
            return _git_entry(place)
        try:
            place.move_in(work)  # one rename; a .git link or file at the destination makes it fail
        except OSError as exc:
            log(f"rename into the project folder: {exc}")
            return "not-moved-in"
        if place.git_ident() != ours:
            return "replaced"  # nothing removed: it is not provably this call's
        placed = ours
        if not place.still_named():
            gone = _take_out(place, placed, log)
            placed = None
            return "moved" if gone else "moved-git-left"
        placed = None
        return ""
    except _Stop as stop:
        return stop.reason
    except BaseException as exc:
        if placed is not None:
            _take_out(place, placed, log)
        if not isinstance(exc, Exception):
            raise  # KeyboardInterrupt and the like: cleaned up, then propagated
        log(f"git init: {type(exc).__name__}: {exc}")
        return "failed"
    finally:
        shutil.rmtree(private, ignore_errors=True)


def tracked_count(
    git: Sequence[str],
    workspace: Path,
    rel: str,
    env: Optional[Mapping[str, str]] = None,
    deadline: float = DEADLINE,
    log: Log = _quiet,
) -> Tuple[Optional[int], str]:
    """How many index entries the workspace repository holds under `rel`, or None and a reason. Never writes."""
    git_dir = workspace / ".git"
    kind = entry_kind(git_dir)
    if kind != "folder":
        return None, "git-file-or-link"
    if os.path.lexists(git_dir / "commondir"):
        return None, "refused"  # another repository's config would be read
    until = time.monotonic() + deadline
    counter = _Count()
    try:
        _run(ls_files_command(git, workspace, rel), workspace, git_env(env), until, counter, "ls-files", log)
        if counter.pending:
            log("git ls-files: a cut entry")
            return None, "failed"
        return counter.count, ""
    except _Stop as stop:
        return None, stop.reason
    except Exception as exc:
        log(f"git ls-files: {type(exc).__name__}: {exc}")
        return None, "failed"
