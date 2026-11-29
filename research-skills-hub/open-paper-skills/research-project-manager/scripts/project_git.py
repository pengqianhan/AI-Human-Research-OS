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
}

Log = Callable[[str], None]
Probe = Callable[[List[str], float], int]


def _quiet(line: str) -> None:
    """The default log: Git's stderr is never printed."""


def git_env(inherited: Optional[Mapping[str, str]] = None) -> Dict[str, str]:
    """The environment every git command here gets (the twin's git_env)."""
    source = os.environ if inherited is None else inherited
    env = {key: value for key, value in source.items() if not key.upper().startswith("GIT_")}  # every GIT_* dropped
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
        return subprocess.run(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout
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
        for thread in (out, err):
            thread.join(timeout=KILL_GRACE / 2)
            if thread.is_alive():  # a pipe still held open: the answer is not whole
                self.timed_out = True
        for stream in (self.proc.stdout, self.proc.stderr):
            try:
                stream.close()
            except OSError:
                pass

    def _kill(self) -> None:
        try:
            if self.proc.poll() is None:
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


def _config_is_plain(git_dir: Path) -> bool:
    """What init wrote holds no core.worktree, no user, and no absolute path."""
    try:
        text = (git_dir / "config").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    for line in text.splitlines():
        stripped = line.strip().lower()
        if stripped.startswith("worktree") or stripped.startswith("[user"):
            return False
        _, sep, value = line.partition("=")
        value = value.strip().strip('"')
        if sep and (value.startswith("/") or value.startswith("\\") or re.match(r"^[A-Za-z]:[\\/]", value)):
            return False
    return True


def init_project(
    git: Sequence[str],
    folder: Path,
    projects: Path,
    env: Optional[Mapping[str, str]] = None,
    deadline: float = DEADLINE,
    log: Log = _quiet,
) -> str:
    """`git init` in `folder` with no commit: "" when done, else a reason, with no .git left behind.

    `projects` is the workspace's real projects-folder/. Runs only when the
    folder has no .git at all; never re-initialises.
    """
    git_dir = folder / ".git"
    if not project_folder_ok(folder, projects):
        return "not-project-folder"
    kind = entry_kind(git_dir)
    if kind == "other":
        return "git-file-or-link"
    if kind == "folder":
        return "git-exists"
    until = time.monotonic() + deadline
    try:
        _run(init_command(git, folder), folder, git_env(env), until, _Small(), "init", log)
        # HEAD is not read: with the reftable ref format it holds refs/heads/.invalid.
        if entry_kind(git_dir) != "folder" or not _config_is_plain(git_dir):
            log("git init: the new repository is not the one asked for (a link, or its config)")
            raise _Stop("failed")
        return ""
    except _Stop as stop:
        _remove_new_git(git_dir, log)
        return stop.reason
    except Exception as exc:
        log(f"git init: {type(exc).__name__}: {exc}")
        _remove_new_git(git_dir, log)
        return "failed"


def _remove_new_git(git_dir: Path, log: Log) -> None:
    """Take back a .git this call made (it did not exist before): a plain folder only, never through a link."""
    if entry_kind(git_dir) == "folder":
        try:
            shutil.rmtree(git_dir)
        except OSError as exc:
            log(f"could not remove the partial {git_dir}: {exc}")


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
