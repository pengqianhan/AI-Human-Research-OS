"""The state of the Git repository at a turn's working folder, read and never written.

    read_git(cwd) -> {"head", "branch", "changed", "untracked", "counts", "truncated"}
                  or {"reason": <one of REASONS>}

A turn records it twice (core.run_turn): in its `prompt` record before the
agent starts and in its `done` record after the agent ends. The read is the
Code view's (os-ui/frontend/server/codeGit.ts) ported to one `git status`:
the repository may be hostile (a copied folder, or one an agent wrote), so
nothing it holds may run a program, write to it, stall the turn, or flood the
trace. Every guard is named beside the line that enforces it; the tests in
tests/test_git_state.py pin each, a hostile fixture's with a positive control.

What a hostile .git can still do here is stated in README.md ("Repository
state"): make the read fail or time out, and shape what it lists.

The twin of research-skills-hub/open-paper-skills/research-project-manager/
scripts/project_git.py for which Git, the environment, and the runner; a
change to either is made to both. The lookup alone (find_git, developer_git,
chooses_the_program) is also reimplemented in os-ui/generator/generate.py and
research-skills-hub/open-paper-skills/paper-search/scripts/paper_search.py,
which the desktop client starts. Each of those guards was removed alone on a
scratch copy and the harness's tests run; a test named is one that failed
then, and "second layer" means none did, with the reason it stays:
- On macOS the shim /usr/bin/git, by path and by real path, is never run: the
  Git run is the real path of <xcode-select -p>/usr/bin/git, taken only as
  developer_git says, one line holding an absolute path, a regular executable
  outside the turn's folder and the workspace, not the shim again
  (WhichGitTest.test_the_shim_is_never_run_the_developer_folders_git_is,
  test_a_poisoned_xcrun_cache_does_not_choose_the_git), and none without the
  Command Line Tools (test_the_macos_stub_is_not_git). The probe runs with
  Git's environment (test_the_stub_probe_runs_with_gits_environment) and within
  what is left of the read's deadline (test_the_probe_is_bounded_by_the_deadline).
  Second layer: the probe's output cap (an answer longer than SMALL_CAP is not
  one path, and the one-line rule, or the resolve of a path that long, refuses
  it anyway).
- git_env drops DEVELOPER_DIR, SDKROOT, TOOLCHAINS, xcrun_* in any case,
  DYLD_*, and LD_* (test_variables_that_choose_the_program_are_dropped).
- The runner: each Git in a process group of its own (RunnerTest.test_a_git_
  past_the_deadline_is_killed_with_its_group), killed even after its leader
  exits (test_a_child_left_holding_the_pipe_is_killed_with_the_group); the
  joins end by the deadline and the grace, and the main thread never closes a
  stream a reader still holds (test_a_grandchild_holding_the_pipe_does_not_
  hold_the_call). Second layer: each reader closing its own stream when it
  ends (one left open is closed when its process object is collected, and no
  call waits on it).
Conceded, in the skill's words:
- PATH itself is trusted: the shim is known by its path and real path, so a
  PATH entry that spells /usr/bin in another case on a case-folding volume,
  or holds a copy of the shim, is not recognised as it (whoever sets PATH can
  name any program as git). Likewise the rule that the Git found lies outside
  the turn's folder and the workspace compares resolved paths as strings, so
  on a case-folding volume a PATH entry spelling a folder inside them in
  another case is not recognised as inside, and an entry in a folder the
  expected writer can write (a temporary folder) is accepted like any other.
- The group kill after the leader has been reaped can, if the group is empty
  by then and its id reused within the grace, signal an unrelated group of
  the same user; a wait that does not reap (os.waitid with WNOWAIT) is not in
  Python 3.12 on macOS.
- A process that Git's child started in a session of its own is not in the
  group and outlives the read: the read still ends within the deadline and the
  grace (test_a_grandchild_holding_the_pipe_does_not_hold_the_call), and that
  process keeps running. Under the guards Git starts no program, so only a Git
  named by the trusted PATH could start one.
"""

from __future__ import annotations

import os
import re
import signal
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from core import NO_WINDOW, kill_tree

DEADLINE = 5.0  # seconds for the whole read, every command in it included
KILL_GRACE = 1.0  # seconds to reap a Git killed at the deadline, and again for its pipes
LIST_CAP = 100  # paths kept in `changed`, and in `untracked`; `counts` holds the true numbers
TOKEN_CAP = 8 * 1024  # bytes in one status entry (a path is at most 4 KiB on Linux); a longer one fails the read
SMALL_CAP = 4 * 1024  # bytes of output from --version, rev-parse, and symbolic-ref
STDERR_CAP = 16 * 1024  # bytes of Git's stderr kept for the harness's log
MIN_GIT = (2, 45)  # --no-lazy-fetch is 2.45 (the Code view's floor); --attr-source is 2.40

# The fixed reasons a record holds instead of the state.
REASONS = (
    "git-not-found",  # no git in an absolute PATH entry outside the folder; on macOS none behind the shim
    "git-too-old",  # older than MIN_GIT
    "no-repository",  # <cwd>/.git does not exist: never the enclosing workspace's repository
    "git-file-or-link",  # <cwd>/.git is a file (a linked worktree, a submodule), a link, or not a folder
    "refused",  # .git has commondir or info/attributes, which the guards below cannot make safe
    "timed-out",  # the read passed DEADLINE
    "failed",  # Git failed, printed what this file does not expect, or the read itself broke
)

# The null device as Git documents it for GIT_CONFIG_GLOBAL, literally, on every
# platform, as codeGit.ts's DEV_NULL (whose comment says what Windows does with it).
DEV_NULL = "/dev/null"
# The empty tree, which Git knows without storing it, per object format.
EMPTY_TREE = {
    "sha1": "4b825dc642cb6eb9a060e54bf8d69288fbee4904",
    "sha256": "6ef19b41225c5369f1c104d45d8d85efa9b057b53b14b4b9b939dd74decc5321",
}
FULL = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
VERSION = re.compile(r"^git version (\d+)\.(\d+)")

# The folder that holds the harness: the workspace whose os-harness/ this is.
WORKSPACE = Path(__file__).resolve().parent.parent

Log = Callable[[str], None]
Probe = Callable[[List[str], float], Optional[str]]  # what xcode-select -p printed, or None when it failed
SHIM = "/usr/bin/git"  # macOS: a shim that runs the program its xcrun cache names; never executed here


def _log_stderr(line: str) -> None:
    # The harness's log: a detached worker's stderr is the session's .log file.
    print(f"harness: {line}", file=sys.stderr, flush=True)


def chooses_the_program(key: str) -> bool:
    """A variable that decides which program runs as `git` behind a path find_git accepted, or one that
    xcrun reads (project_git.chooses_the_program, the twin): DEVELOPER_DIR, SDKROOT, and TOOLCHAINS (which
    xcode-select and xcrun follow), xcrun_* in any case (xcrun_db names the cache that maps a tool to a
    program), and DYLD_* (macOS) and LD_* (Linux), which make the dynamic loader load code into it. PATH
    itself is trusted."""
    key = key.upper()
    return key in ("DEVELOPER_DIR", "SDKROOT", "TOOLCHAINS") or key.startswith(("XCRUN_", "DYLD_", "LD_"))


def git_env(inherited: Optional[Mapping[str, str]] = None) -> Dict[str, str]:
    """The environment every git command here gets (codeGit.ts's gitEnv, plus GIT_ATTR_NOSYSTEM, and without
    the variables that choose the program)."""
    source = os.environ if inherited is None else inherited
    env = {key: value for key, value in source.items()
           if not key.upper().startswith("GIT_")  # every GIT_* dropped
           and not chooses_the_program(key)}  # nor what picks the program behind an accepted git path
    env["GIT_CONFIG_NOSYSTEM"] = "1"  # no system config
    env["GIT_CONFIG_GLOBAL"] = DEV_NULL  # no global config (the user's, or one a HOME planted)
    env["GIT_ATTR_NOSYSTEM"] = "1"  # no system attributes, which could pick a filter the repository's config defines
    env["GIT_GRAFT_FILE"] = DEV_NULL  # no info/grafts
    env["GIT_ALLOC_LIMIT"] = "256m"  # no single heap allocation over 256 MiB
    return env


def guard_args(git_dir: Path, top: Path) -> List[str]:
    """Before the subcommand, on every git call that reads the repository."""
    return [
        f"--git-dir={git_dir}",  # no discovery: only <cwd>/.git, never a repository above it
        f"--work-tree={top}",  # and core.worktree is overridden
        "--no-lazy-fetch",  # a partial clone's missing object fails instead of starting a fetch (transport programs)
        "--no-replace-objects",  # HEAD shows its own commit, not a replacement's
        "--no-optional-locks",  # no index refresh written, so no post-index-change hook and no write at all
        "--literal-pathspecs",  # a path is a path
        "-c",
        "protocol.allow=never",  # every transport refused, should a fetch start anyway
        "-c",
        "core.fsmonitor=false",  # no fsmonitor hook or daemon; -c also reaches any git child (GIT_CONFIG_PARAMETERS)
        "-c",
        f"core.hooksPath={DEV_NULL}",  # no hook found, should Git look for one
        "-c",
        f"core.attributesFile={DEV_NULL}",  # no global attributes file (a FIFO there stalls every command)
        "-c",
        "core.warnAmbiguousRefs=false",  # HEAD is not looked for under refs/heads/HEAD and the like
        "-c",
        "core.autocrlf=false",  # line-ending conversion off, whatever the repository's config says
        "-c",
        "core.longpaths=true",  # Git for Windows reads paths over 260 characters (ignored elsewhere)
    ]


def status_command(git: Sequence[str], git_dir: Path, top: Path, object_format: str) -> List[str]:
    """The one command that reads the state (tests remove one guard at a time for their controls)."""
    return [
        *git,
        *guard_args(git_dir, top),
        f"--attr-source={EMPTY_TREE[object_format]}",  # no .gitattributes from the working tree, index, or HEAD
        "status",
        "--porcelain=v2",  # a format that does not change with Git's version or language
        "--branch",  # head and branch: `# branch.oid`, `# branch.head`
        "--no-ahead-behind",  # no walk of the upstream's history
        "-z",  # names unquoted, NUL-terminated
        "--untracked-files=normal",  # an untracked folder is one entry, `name/`, whatever status.showUntrackedFiles says
        "--ignored=no",  # ignored files are not listed
        "--ignore-submodules=all",  # no git child in a nested repository, with its own config and info/attributes
        "--no-renames",  # one path per entry
    ]


# --- Which Git ---------------------------------------------------------------


def is_executable(path: str) -> bool:
    """A regular file this process may run (on Windows, any regular file)."""
    try:
        return os.path.isfile(path) and (os.name == "nt" or os.access(path, os.X_OK))
    except OSError:
        return False


def real_path(path: str) -> Optional[str]:
    """`path` with its links followed, or None when it cannot be resolved."""
    try:
        return str(Path(path).resolve(strict=True))
    except (OSError, RuntimeError):
        return None


def xcode_select(command: List[str], timeout: float) -> Optional[str]:
    """What `xcode-select -p` prints (the developer folder), or None when it fails or prints more than a
    path could be; tests replace it. It reads a link owned by root, and runs with Git's environment, so
    DEVELOPER_DIR, which it would print instead, is dropped (project_git.xcode_select, the twin)."""
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=timeout, env=git_env())
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0 or len(done.stdout) > SMALL_CAP:
        return None
    return done.stdout.decode("utf-8", "replace")


def developer_git(answer: Optional[str], exists: Callable[[str], bool], real: Callable[[str], Optional[str]],
                  within: Callable[[str], bool]) -> Optional[str]:
    """The Git to run in place of the shim: `<developer folder>/usr/bin/git`, for the folder `xcode-select -p`
    printed, as its real path. Accepted only when the answer is one line holding an absolute path, and the
    Git under it is a regular executable file whose real path is outside the turn's folder and the
    workspace and is not the shim itself; None (git-not-found) for anything else (project_git.developer_git)."""
    if answer is None:
        return None
    lines = answer[:-1].split("\n") if answer.endswith("\n") else answer.split("\n")
    if len(lines) != 1 or not lines[0].startswith("/") or "\0" in lines[0] or "\r" in lines[0]:
        return None
    candidate = lines[0].rstrip("/") + "/usr/bin/git"
    resolved = real(candidate)
    if resolved is None or resolved == SHIM or not exists(resolved) or within(candidate):
        return None
    return resolved


def find_git(
    env: Optional[Mapping[str, str]] = None,
    outside: Sequence[str] = (),
    platform: str = sys.platform,
    exists: Callable[[str], bool] = is_executable,
    real: Callable[[str], Optional[str]] = real_path,
    probe: Probe = xcode_select,
    timeout: float = DEADLINE,
) -> Optional[str]:
    """The git to run: the lookup of the desktop client (codeView.ts findGit, process.ts lookupProgram and
    developerGit), which on macOS never runs the shim either (the client knows it by device and inode,
    this lookup by its path and real path).

    Only absolute PATH entries, so neither the working folder nor a relative
    entry can supply one; on Windows only git.com or git.exe, never a .bat or
    .cmd; never one whose real path lies in a folder of `outside` (the turn's
    folder, the workspace). On macOS the shim /usr/bin/git (by path or real
    path), which runs the program an xcrun cache in the temporary folder names,
    is never run: the Git run in its place is the developer folder's
    (developer_git), and without one (the Command Line Tools stub, which opens
    an install dialog when run) there is none. None when there is no such git.
    """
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
        # A path that cannot be resolved counts as inside, so it is not used.
        resolved = real(path)
        if resolved is None:
            return True
        resolved = fold(resolved)
        return any(resolved == r or resolved.startswith(r.rstrip("\\/") + sep) for r in roots)

    names = ["git.com", "git.exe"] if windows else ["git"]
    found = None
    for entry in entries:
        for name in names:
            candidate = entry.rstrip("\\/") + sep + name
            if exists(candidate) and not within(candidate):  # not inside the folder or the workspace
                found = candidate
                break
        if found:
            break
    if found is None:
        return None
    if platform == "darwin" and (found == SHIM or real(found) == SHIM):  # it runs what a writable cache names
        return developer_git(probe(["/usr/bin/xcode-select", "-p"], timeout), exists, real, within)
    return found


# --- Running a command within the deadline ------------------------------------


def _close(stream) -> None:
    try:
        stream.close()
    except (OSError, ValueError):
        pass


class _Run:
    """One git process: stdout to `sink` as it arrives, stderr capped, killed at `until`."""

    def __init__(self, command: List[str], cwd: str, env: Dict[str, str], until: float, sink: Callable[[bytes], bool]):
        self.timed_out = False
        self.stopped = False  # the sink refused more output
        self.stderr = bytearray()
        self.proc = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=os.name != "nt",  # its own process group, so the kill below ends all of it
            creationflags=NO_WINDOW,
        )
        out = threading.Thread(target=self._read_out, args=(sink,), daemon=True)
        err = threading.Thread(target=self._read_err, daemon=True)
        out.start()
        err.start()
        try:
            self.code = self.proc.wait(timeout=max(0.0, until - time.monotonic()))  # a timeout per command: what is left
        except subprocess.TimeoutExpired:
            self.timed_out = True
            self._kill()
            try:
                self.code = self.proc.wait(timeout=KILL_GRACE)
            except subprocess.TimeoutExpired:
                self.code = None
        except BaseException:  # `stop` interrupts the worker mid-read: no Git is left running
            self._kill()
            raise
        grace_end = max(until, time.monotonic()) + KILL_GRACE / 2  # the joins, too, end by the deadline and grace
        for thread in (out, err):
            thread.join(timeout=max(0.0, grace_end - time.monotonic()))
        if out.is_alive() or err.is_alive():  # a pipe still held open, by a child of Git: the answer is not whole
            self.timed_out = True
            self._kill(group=True)  # the leader may be gone while its group lives on
            for thread in (out, err):
                thread.join(timeout=KILL_GRACE / 4)
        # A stream is closed by its own reader when it ends: closing one its reader still blocks on would
        # block here until the child holding the pipe exits (project_git's runner, review finding F9).

    def _kill(self, group: bool = False) -> None:
        try:
            if os.name != "nt" and group:
                os.killpg(self.proc.pid, signal.SIGKILL)  # the group outlives its leader while a member lives
            elif self.proc.poll() is None:
                kill_tree(self.proc.pid)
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
    """A sink for a command that prints one short line."""

    def __init__(self):
        self.data = bytearray()

    def __call__(self, chunk: bytes) -> bool:
        self.data += chunk
        return len(self.data) <= SMALL_CAP

    def text(self) -> str:
        return self.data.decode("utf-8", "replace").strip()


class _Status:
    """A sink that parses `status --porcelain=v2 --branch -z` as it streams, keeping LIST_CAP paths a list."""

    def __init__(self):
        self.pending = b""
        self.oid: Optional[str] = None
        self.head_name: Optional[str] = None
        self.changed: List[str] = []
        self.untracked: List[str] = []
        self.counts = {"changed": 0, "untracked": 0}
        self.problem: Optional[str] = None
        self.skip_next = False  # a rename entry's original path follows it

    def __call__(self, chunk: bytes) -> bool:
        tokens = (self.pending + chunk).split(b"\0")
        self.pending = tokens.pop()
        if len(self.pending) > TOKEN_CAP:  # an output cap: one entry may not grow without end
            self.problem = f"an entry longer than {TOKEN_CAP} bytes"
            return False
        for token in tokens:
            if not self.take(token.decode("utf-8", "replace")):  # invalid UTF-8 in a name arrives as U+FFFD
                return False
        return True

    def add(self, kind: str, path: str) -> None:
        self.counts[kind] += 1
        kept = self.changed if kind == "changed" else self.untracked
        if len(kept) < LIST_CAP:  # the cap on paths recorded per list
            kept.append(path)

    def take(self, token: str) -> bool:
        if self.skip_next:
            self.skip_next = False
            return True
        if token.startswith("# "):
            name, _, value = token[2:].partition(" ")
            if name == "branch.oid":
                self.oid = value
            elif name == "branch.head":
                self.head_name = value
            return True
        kind = token[:2]
        if kind == "1 ":  # 1 <XY> <sub> <mH> <mI> <mW> <hH> <hI> <path>
            fields = token.split(" ", 8)
        elif kind == "2 ":  # 2 ... <X><score> <path>, then the original path (not with --no-renames)
            fields = token.split(" ", 9)
            self.skip_next = True
        elif kind == "u ":  # u <XY> <sub> <m1> <m2> <m3> <mW> <h1> <h2> <h3> <path>
            fields = token.split(" ", 10)
        elif kind == "? ":
            self.add("untracked", token[2:])
            return True
        elif kind == "! ":
            return True
        else:
            self.problem = "an entry of a kind it does not know"
            return False
        expected = {"1 ": 9, "2 ": 10, "u ": 11}[kind]
        if len(fields) != expected or fields[-1] == "":
            self.problem = "an entry it could not read"
            return False
        self.add("changed", fields[-1])
        return True


# --- The read ----------------------------------------------------------------

_VERSIONS: Dict[Tuple[str, ...], Optional[Tuple[int, int]]] = {}  # per git command, for this process


class _Stop(Exception):
    """Ends the read with one of REASONS."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def read_git(
    cwd: str,
    git: Optional[Sequence[str]] = None,
    env: Optional[Mapping[str, str]] = None,
    deadline: float = DEADLINE,
    log: Optional[Log] = None,
) -> dict:
    """The `git` value of a turn's record for the folder `cwd`. Never raises, never writes.

    `git` is a command prefix to run instead of the one find_git picks (tests
    pass a fake); `env` replaces os.environ as the environment Git's is made from.
    """
    log = log or _log_stderr
    until = time.monotonic() + deadline  # one deadline bounds the whole read
    try:
        return _read(Path(cwd), git, env, until, log)
    except _Stop as stop:
        return {"reason": stop.reason}
    except Exception as exc:  # the read never fails a turn: any error is the fixed reason
        log(f"git state of {cwd}: {type(exc).__name__}: {exc}")
        return {"reason": "failed"}


def _read(folder: Path, git: Optional[Sequence[str]], env: Optional[Mapping[str, str]], until: float, log: Log) -> dict:
    git_dir = folder / ".git"
    try:
        info = os.lstat(git_dir)
    except (FileNotFoundError, NotADirectoryError):
        raise _Stop("no-repository")  # only <cwd>/.git counts: no step up to the workspace's repository
    reparse = getattr(info, "st_file_attributes", 0) & 0x400  # FILE_ATTRIBUTE_REPARSE_POINT: a Windows junction
    if stat.S_ISLNK(info.st_mode) or reparse or not stat.S_ISDIR(info.st_mode):
        raise _Stop("git-file-or-link")  # a link or a "gitdir:" file points to a repository elsewhere (codeGit.ts refusal)
    if os.path.lexists(git_dir / "commondir"):
        log(f"git state of {folder}: .git/commondir names another repository's config and refs")
        raise _Stop("refused")  # another repository's config would be read: an alternate config
    if os.path.lexists(git_dir / "info" / "attributes"):
        # --attr-source does not cover info/attributes, so a filter it picks, with its
        # driver in .git/config, would run while status compares the working tree.
        log(f"git state of {folder}: .git/info/attributes can pick a filter that would run")
        raise _Stop("refused")

    base = git_env(env)
    if git is None:
        found = find_git(base, outside=(str(folder), str(WORKSPACE)), timeout=max(0.0, until - time.monotonic()))
        if found is None:
            raise _Stop("git-not-found")
        command: List[str] = [found]
    else:
        command = list(git)
    if time.monotonic() >= until:
        raise _Stop("timed-out")

    def run(args: List[str], step: str, sink: Callable[[bytes], bool]) -> _Run:
        result = _Run(args, str(folder), base, until, sink)
        if result.timed_out:
            log(f"git {step} in {folder} passed the read's deadline")
            raise _Stop("timed-out")
        return result

    def small(args: List[str], step: str, codes: Tuple[int, ...] = (0,)) -> Tuple[int, str]:
        out = _Small()
        result = run(args, step, out)
        if result.stopped or result.code not in codes:
            log(f"git {step} in {folder}: exit {result.code}: {result.stderr_text()}")  # stderr to the log only
            raise _Stop("failed")
        return result.code, out.text()

    key = tuple(command)
    if key not in _VERSIONS:
        _, text = small(command + ["--version"], "--version")
        match = VERSION.match(text)
        _VERSIONS[key] = (int(match.group(1)), int(match.group(2))) if match else None
    version = _VERSIONS[key]
    if version is None:
        log(f"git --version in {folder} printed no version")
        raise _Stop("failed")
    if version < MIN_GIT:
        raise _Stop("git-too-old")

    _, object_format = small(command + guard_args(git_dir, folder) + ["rev-parse", "--show-object-format"], "rev-parse")
    if object_format not in EMPTY_TREE:
        log(f"git rev-parse in {folder}: unknown object format")
        raise _Stop("failed")

    parsed = _Status()
    result = run(status_command(command, git_dir, folder, object_format), "status", parsed)
    if parsed.problem or result.code != 0 or parsed.pending:
        why = parsed.problem or ("a cut entry" if result.code == 0 else f"exit {result.code}")
        log(f"git status in {folder}: {why}: {result.stderr_text()}")
        raise _Stop("failed")
    if parsed.oid is None or parsed.head_name is None or (parsed.oid != "(initial)" and not FULL.match(parsed.oid)):
        log(f"git status in {folder}: no branch header")
        raise _Stop("failed")

    branch: Optional[str] = parsed.head_name
    if branch == "(detached)":
        # A branch may itself be named "(detached)", so ask which it is.
        code, ref = small(command + guard_args(git_dir, folder) + ["symbolic-ref", "--quiet", "HEAD"], "symbolic-ref", (0, 1))
        branch = (ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref) if code == 0 else None

    return {
        "head": None if parsed.oid == "(initial)" else parsed.oid,
        "branch": branch,
        "changed": parsed.changed,
        "untracked": parsed.untracked,
        "counts": dict(parsed.counts),
        "truncated": any(parsed.counts[k] > LIST_CAP for k in parsed.counts),
    }
