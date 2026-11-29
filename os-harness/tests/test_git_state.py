"""Offline tests: the repository state a turn records (git_state.py).

Every repository here is made by the test in a temporary folder, with Git's
identity on the command line and no user or system config. A hostile
fixture's test first runs a positive control, the guarded command with one
guard removed (or a plain discovering `git status`), and shows the planted
program writes its marker; then the guarded read, and no marker.
"""

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import git_state  # noqa: E402
import harness  # noqa: E402
from adapter_claude import ClaudeAdapter  # noqa: E402
from adapter_codex import CodexAdapter  # noqa: E402
from core import SessionStore, event, run_turn  # noqa: E402
from git_state import LIST_CAP, find_git, git_env, read_git, status_command  # noqa: E402

FAKE_CLAUDE = [sys.executable, str(HERE / "fake_claude.py")]
FAKE_CODEX = [sys.executable, str(HERE / "fake_codex.py")]
TEMP = Path(tempfile.mkdtemp(prefix="os-harness-git-")).resolve()  # every fixture lives here
HOME = TEMP / "home"
HOME.mkdir()
(HOME / "empty.gitconfig").write_text("", encoding="utf-8")
IDENTITY = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
FIXED = ["-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]


def fixture_env() -> dict:
    """For the Git that builds fixtures: no GIT_* variable, no user or system config, a throwaway HOME."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(HOME=str(HOME), USERPROFILE=str(HOME), XDG_CONFIG_HOME=str(HOME / ".config"))
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(HOME / "empty.gitconfig"))
    return env


_home = mock.patch.dict(os.environ, {"HOME": str(HOME), "USERPROFILE": str(HOME), "XDG_CONFIG_HOME": str(HOME / ".config")})


def setUpModule():
    # The read keeps HOME, so Git's default ignore file (~/.config/git/ignore) is the throwaway one.
    _home.start()


def tearDownModule():
    _home.stop()
    shutil.rmtree(TEMP, ignore_errors=True)


FOUND = find_git()  # the git the read itself will run
GIT = FOUND  # the fixtures' Git is the same program: on macOS never the /usr/bin/git shim


def _version():
    if GIT is None:
        return None
    out = subprocess.run([GIT, "--version"], capture_output=True, text=True, env=fixture_env()).stdout
    match = git_state.VERSION.match(out)
    return (int(match.group(1)), int(match.group(2))) if match else None


VERSION = _version()
GIT_OK = VERSION is not None and VERSION >= git_state.MIN_GIT and FOUND is not None
needs_git = unittest.skipUnless(
    GIT_OK,
    f"needs Git {'.'.join(map(str, git_state.MIN_GIT))} or later on PATH (found {VERSION}, read would run {FOUND})",
)


def git(cwd, *args) -> str:
    """Fixture Git, in a temporary folder only."""
    assert Path(cwd).resolve().is_relative_to(TEMP), cwd
    run = subprocess.run([GIT, *IDENTITY, *FIXED, *args], cwd=cwd, env=fixture_env(), capture_output=True, text=True)
    if run.returncode != 0:
        raise AssertionError(f"fixture git {args} failed: {run.stderr}")
    return run.stdout


def folder() -> Path:
    return Path(tempfile.mkdtemp(dir=TEMP))


def repo(files=None, commit=True) -> Path:
    d = folder()
    git(d, "init", "-q", "--template=", ".")
    for name, text in (files if files is not None else {"a.txt": "a\n"}).items():
        path = d / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        git(d, "add", name)
    if commit:
        git(d, "commit", "-qm", "one")
    return d


def head(d: Path) -> str:
    return git(d, "rev-parse", "HEAD").strip()


def stale(path: Path, when: int = 946684800) -> None:
    """Give a file a modification time its index entry does not have, so status compares its content."""
    os.utime(path, (when, when))


def planted(name: str):
    """A program that writes a marker when it runs, and the marker's path."""
    marker = TEMP / f"{name}-{os.urandom(4).hex()}.marker"
    script = TEMP / f"{name}-{os.urandom(4).hex()}.sh"
    script.write_text(f'#!/bin/sh\ntouch "{marker.as_posix()}"\nexit 1\n', encoding="utf-8")
    script.chmod(0o755)
    return script, marker


def poison_xcrun_cache(path: Path, program: Path) -> bool:
    """Rewrite every `git|...` entry of a scratch xcrun cache to name `program` (the skill's test of the same
    name, from the review's poison.py). The format as read there: b"XR1L", a 4-byte version and an 8-byte
    string-table size (little-endian), 16-byte (key offset, value offset) pairs, then the NUL-ended strings.
    False when the file does not parse so, or names no git entry."""
    assert path.resolve().is_relative_to(TEMP), path
    data = path.read_bytes()
    if len(data) < 16 or data[:4] != b"XR1L":
        return False
    version, size = struct.unpack_from("<IQ", data, 4)
    if size > len(data) - 16 or (len(data) - 16 - size) % 16:
        return False
    strings = data[len(data) - size:]
    pairs = [struct.unpack_from("<QQ", data, 16 + 16 * i) for i in range((len(data) - 16 - size) // 16)]

    def at(offset: int) -> bytes:
        end = strings.find(b"\0", offset)
        if offset >= len(strings) or end < 0:
            raise ValueError(offset)
        return strings[offset:end]

    try:
        entries = [(at(key), at(value)) for key, value in pairs]
    except ValueError:
        return False
    if not any(key.startswith(b"git|") for key, _ in entries):
        return False
    entries = [(key, os.fsencode(program) if key.startswith(b"git|") else value) for key, value in entries]
    blob, offsets = b"", []
    for key, value in entries:
        offsets.append((len(blob), len(blob) + len(key) + 1))
        blob += key + b"\0" + value + b"\0"
    path.write_bytes(b"XR1L" + struct.pack("<IQ", version, len(blob))
                     + b"".join(struct.pack("<QQ", a, b) for a, b in offsets) + blob)
    return True


def without(command, *guards):
    """The guarded command with guards removed: a flag, or a ("-c", "key=value") pair."""
    out = list(command)
    for guard in guards:
        if isinstance(guard, tuple):
            i = next(i for i in range(len(out) - 1) if out[i] == guard[0] and out[i + 1] == guard[1])
            del out[i : i + 2]
        else:
            out.remove(guard)
    return out


def guarded(d: Path, object_format: str = "sha1"):
    return status_command([FOUND], d / ".git", d, object_format)


def control(command, cwd: Path) -> None:
    subprocess.run(command, cwd=cwd, env=git_env(), capture_output=True)


def clean_state(**fields) -> dict:
    state = {"changed": [], "untracked": [], "counts": {"changed": 0, "untracked": 0}, "truncated": False}
    state.update(fields)
    return state


@needs_git
class ReadTest(unittest.TestCase):
    def test_clean(self):
        d = repo()
        self.assertEqual(read_git(str(d)), clean_state(head=head(d), branch="main"))

    def test_changed_untracked_and_ignored(self):
        d = repo({"a.txt": "a\n", "d.txt": "d\n", ".gitignore": "*.log\n"})
        (d / "a.txt").write_text("changed\n", encoding="utf-8")
        (d / "d.txt").unlink()
        (d / "n.txt").write_text("n\n", encoding="utf-8")
        (d / "sub").mkdir()
        (d / "sub" / "x.txt").write_text("x\n", encoding="utf-8")
        (d / "debug.log").write_text("ignored\n", encoding="utf-8")
        (d / "staged.txt").write_text("s\n", encoding="utf-8")
        git(d, "add", "staged.txt")
        state = read_git(str(d))
        self.assertEqual(state["head"], head(d))
        self.assertEqual(state["changed"], ["a.txt", "d.txt", "staged.txt"])
        self.assertEqual(state["untracked"], ["n.txt", "sub/"])  # a folder is one entry
        self.assertEqual(state["counts"], {"changed": 3, "untracked": 2})
        self.assertNotIn("debug.log", json.dumps(state))

    def test_no_commit_yet(self):
        d = repo({"s.txt": "s\n"}, commit=False)
        (d / "u.txt").write_text("u\n", encoding="utf-8")
        # With no commit, changed is what the index holds against the empty tree.
        expected = clean_state(head=None, branch="main", changed=["s.txt"], untracked=["u.txt"])
        expected["counts"] = {"changed": 1, "untracked": 1}
        self.assertEqual(read_git(str(d)), expected)

    def test_no_repository(self):
        d = folder()
        (d / "file.txt").write_text("x", encoding="utf-8")
        self.assertEqual(read_git(str(d)), {"reason": "no-repository"})
        self.assertEqual(read_git(str(d / "gone")), {"reason": "no-repository"})

    def test_a_project_without_git_inside_a_workspace_with_one(self):
        workspace = repo({"AGENTS.md": "x\n"})
        project = workspace / "projects-folder" / "P"
        project.mkdir(parents=True)
        (project / "notes.txt").write_text("n\n", encoding="utf-8")
        self.assertEqual(read_git(str(workspace))["head"], head(workspace))  # the workspace has a commit to find
        state = read_git(str(project))
        self.assertEqual(state, {"reason": "no-repository"})
        self.assertNotIn(head(workspace), json.dumps(state))

    def test_detached_head_and_a_branch_named_detached(self):
        d = repo()
        git(d, "checkout", "-q", "--detach")
        self.assertEqual(read_git(str(d)), clean_state(head=head(d), branch=None))
        git(d, "switch", "-q", "-c", "(detached)")  # status prints the same header for this branch
        self.assertEqual(read_git(str(d)), clean_state(head=head(d), branch="(detached)"))

    def test_cap_keeps_the_first_paths_and_the_true_counts(self):
        tracked = {f"t{i:03}.txt": "t\n" for i in range(LIST_CAP + 20)}
        d = repo({}, commit=False)
        for name, text in tracked.items():
            (d / name).write_text(text, encoding="utf-8")
        git(d, "add", ".")
        git(d, "commit", "-qm", "many")
        for name in tracked:
            (d / name).write_text("changed\n", encoding="utf-8")
        for i in range(LIST_CAP + 30):
            (d / f"u{i:03}.txt").write_text("u\n", encoding="utf-8")
        state = read_git(str(d))
        self.assertEqual(state["counts"], {"changed": LIST_CAP + 20, "untracked": LIST_CAP + 30})
        self.assertEqual(state["changed"], sorted(tracked)[:LIST_CAP])
        self.assertEqual(len(state["untracked"]), LIST_CAP)
        self.assertTrue(state["truncated"])

    def test_a_failed_read_is_a_reason_and_git_says_why_only_in_the_log(self):
        d = repo()
        with (d / ".git" / "config").open("a", encoding="utf-8") as handle:
            handle.write("[broken\n")
        lines = []
        self.assertEqual(read_git(str(d), log=lines.append), {"reason": "failed"})
        self.assertTrue(any("config" in line for line in lines), lines)
        self.assertEqual(read_git(str(d), git=[str(TEMP / "no-such-git")], log=lines.append), {"reason": "failed"})

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "mkfifo"), "no FIFO on this OS")
    def test_a_config_that_hangs_is_cut_at_the_deadline(self):
        d = repo()
        fifo = d.parent / f"{d.name}.fifo"
        os.mkfifo(fifo)
        git(d, "config", "include.path", str(fifo))  # reading it blocks until a writer comes
        start = time.monotonic()
        self.assertEqual(read_git(str(d), deadline=1.5, log=lambda line: None), {"reason": "timed-out"})
        self.assertLess(time.monotonic() - start, 1.5 + 2 * git_state.KILL_GRACE + 0.5)


class FakeGitTest(unittest.TestCase):
    """A fake git: the deadline and the version floor, on any OS."""

    def setUp(self):
        self.dir = folder()
        (self.dir / ".git").mkdir()
        self.fake = [sys.executable, str(self.dir.parent / f"{self.dir.name}-fake_git.py")]
        Path(self.fake[1]).write_text(
            "import os, sys, time\n"
            "time.sleep(float(os.environ.get('FAKE_SLEEP', '0')))\n"
            "if '--version' in sys.argv: print(os.environ.get('FAKE_VERSION', 'git version 2.50.0'))\n"
            "elif 'rev-parse' in sys.argv: print('sha1')\n",
            encoding="utf-8",
        )

    def test_one_deadline_bounds_the_whole_read(self):
        # Each command alone would end before the deadline; together they do not.
        env = {**os.environ, "FAKE_SLEEP": "0.6"}
        start = time.monotonic()
        state = read_git(str(self.dir), git=self.fake, env=env, deadline=1.0, log=lambda line: None)
        elapsed = time.monotonic() - start
        self.assertEqual(state, {"reason": "timed-out"})
        self.assertLess(elapsed, 1.0 + 2 * git_state.KILL_GRACE + 0.5)

    def test_git_older_than_the_floor(self):
        env = {**os.environ, "FAKE_VERSION": "git version 2.39.5 (Apple Git-154)"}
        self.assertEqual(read_git(str(self.dir), git=self.fake, env=env), {"reason": "git-too-old"})

    def test_a_program_that_is_not_git(self):
        env = {**os.environ, "FAKE_VERSION": "something else"}
        self.assertEqual(read_git(str(self.dir), git=self.fake, env=env, log=lambda line: None), {"reason": "failed"})


def _kill_quietly(pid: int) -> None:
    try:
        os.kill(pid, 9)
    except OSError:
        pass


class RunnerTest(unittest.TestCase):
    """The runner (the skill's RunnerTest, ported): the deadline holds whoever keeps Git's pipes open."""

    def setUp(self):
        self.dir = folder()
        (self.dir / ".git").mkdir()

    def read_with(self, script: str) -> dict:
        fake = self.dir.parent / f"{self.dir.name}-{os.urandom(4).hex()}.py"
        fake.write_text(script, encoding="utf-8")
        start = time.monotonic()
        state = read_git(str(self.dir), git=[sys.executable, str(fake)], deadline=1.0, log=lambda line: None)
        self.assertLess(time.monotonic() - start, 1.0 + 2 * git_state.KILL_GRACE + 0.5, "the read outlived its deadline")
        return state

    def alive_after(self, pidfile: Path) -> bool:
        """Whether the process whose pid is in `pidfile` still runs, a moment after the call (its new
        parent, init, reaps it once killed)."""
        pid = int(pidfile.read_text())
        self.addCleanup(_kill_quietly, pid)
        time.sleep(0.5)
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    @unittest.skipIf(os.name == "nt", "process groups are POSIX")
    def test_a_git_past_the_deadline_is_killed_with_its_group(self):
        pidfile = TEMP / f"slow-{os.urandom(4).hex()}.pid"
        state = self.read_with(  # the leader starts a child in its own group, then both sleep past the deadline
            "import os, subprocess, sys, time\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(8)'])\n"
            f"open({str(pidfile)!r}, 'w').write(str(child.pid))\n"
            "time.sleep(8)\n")
        self.assertEqual(state, {"reason": "timed-out"})
        self.assertFalse(self.alive_after(pidfile), "a process of the timed-out git's group still runs")

    @unittest.skipIf(not hasattr(os, "fork"), "no fork on this OS")
    def test_a_child_left_holding_the_pipe_is_killed_with_the_group(self):
        pidfile = TEMP / f"held-{os.urandom(4).hex()}.pid"
        state = self.read_with(  # the leader exits at once; its child, in the same group, keeps stdout open
            "import os, time\n"
            "if os.fork() == 0:\n"
            f"    open({str(pidfile)!r}, 'w').write(str(os.getpid()))\n"
            "    time.sleep(8)\n"
            "    os._exit(0)\n"
            "time.sleep(0.2)\n"
            "print('git version 2.50.0', flush=True)\n")
        self.assertEqual(state, {"reason": "timed-out"})
        self.assertFalse(self.alive_after(pidfile), "the child holding the pipe outlived the call")

    @unittest.skipIf(not hasattr(os, "fork"), "no fork on this OS")
    def test_a_grandchild_holding_the_pipe_does_not_hold_the_call(self):
        pidfile = TEMP / f"grandchild-{os.urandom(4).hex()}.pid"

        def reap():
            try:
                os.kill(int(pidfile.read_text()), 9)
            except (OSError, ValueError):
                pass

        self.addCleanup(reap)
        state = self.read_with(
            "import os, sys, time\n"
            "if os.fork() == 0:\n"
            "    os.setsid()\n"                         # its own session: no group kill reaches it
            f"    open({str(pidfile)!r}, 'w').write(str(os.getpid()))\n"
            "    time.sleep(8)\n"
            "    os._exit(0)\n"
            "print('git version 2.50.0', flush=True)\n")
        self.assertEqual(state, {"reason": "timed-out"})


class WhichGitTest(unittest.TestCase):
    def test_no_git_on_path(self):
        d = repo() if GIT else folder()
        (d / ".git").mkdir(exist_ok=True)
        empty = folder()
        self.assertEqual(read_git(str(d), env={"PATH": str(empty)}), {"reason": "git-not-found"})

    def test_only_absolute_entries_outside_the_folder(self):
        files = {"/work/P/bin/git", "/usr/local/bin/git", "rel/git"}
        exists = files.__contains__

        def real(path):
            return path

        env = {"PATH": "rel:/work/P/bin:/usr/local/bin"}
        self.assertEqual(find_git(env, ("/work/P",), "linux", exists, real), "/usr/local/bin/git")
        self.assertIsNone(find_git({"PATH": "rel:/work/P/bin"}, ("/work/P",), "linux", exists, real))
        # A link elsewhere whose real path lies in the folder is skipped too.
        self.assertIsNone(find_git({"PATH": "/usr/local/bin"}, ("/work/P",), "linux", exists, lambda p: "/work/P/bin/git"))

    @unittest.skipIf(os.name == "nt", "a planted git.exe is not made here")
    def test_a_git_inside_the_folder_is_never_run(self):
        d = folder()
        (d / ".git").mkdir()
        (d / "bin").mkdir()
        script, marker = planted("planted-git")
        shutil.copy(script, d / "bin" / "git")
        env = {**os.environ, "PATH": str(d / "bin")}
        # The control: without `outside`, the lookup takes the planted git.
        self.assertEqual(find_git(git_env(env)), str(d / "bin" / "git"))
        self.assertEqual(read_git(str(d), env=env), {"reason": "git-not-found"})
        self.assertFalse(marker.exists())

    def test_windows_takes_only_git_exe_or_com(self):
        exists = {r"C:\Git\cmd\git.cmd", r"C:\Git\bin\git.exe"}.__contains__
        env = {"Path": r'C:\Git\cmd;"C:\Git\bin"'}
        self.assertEqual(find_git(env, (), "win32", exists, lambda p: p), r"C:\Git\bin\git.exe")

    def test_the_macos_stub_is_not_git(self):
        exists = {"/usr/bin/git"}.__contains__
        calls = []

        def probe(command, timeout):
            calls.append(command)
            return None  # xcode-select -p without the Command Line Tools fails

        self.assertIsNone(find_git({"PATH": "/usr/bin"}, (), "darwin", exists, lambda p: p, probe))
        self.assertEqual(calls, [["/usr/bin/xcode-select", "-p"]])
        self.assertEqual(find_git({"PATH": "/usr/bin"}, (), "linux", exists, lambda p: p, probe), "/usr/bin/git")

    def test_the_shim_is_never_run_the_developer_folders_git_is(self):
        # On macOS the PATH entry /usr/bin/git is never the Git run; <xcode-select -p>/usr/bin/git is, as its
        # real path, and only as the rule says (the skill's test of the same name). Nothing here runs.
        exists = {"/usr/bin/git", "/opt/link/git", "/Dev/usr/bin/git", "/work/P/Dev/usr/bin/git",
                  "/work/W/Dev/usr/bin/git"}.__contains__
        links = {"/opt/link/git": "/usr/bin/git"}                   # a link elsewhere on PATH to the shim

        def real(path):
            return links.get(path, path) if path != "/Missing/usr/bin/git" else None

        def pick(answer, path="/usr/bin", outside=("/work/P", "/work/W")):
            return find_git({"PATH": path}, outside, "darwin", exists, real, lambda c, t: answer)

        self.assertEqual(pick("/Dev\n"), "/Dev/usr/bin/git")
        self.assertEqual(pick("/Dev/\n"), "/Dev/usr/bin/git")
        self.assertEqual(pick("/Dev\n", path="/opt/link"), "/Dev/usr/bin/git")
        refused = {
            "xcode-select failed": None,
            "an empty answer": "",
            "a relative path": "Dev\n",
            "two lines": "/Dev\n/Other\n",
            "a carriage return": "/Dev\r\n",
            "a folder with no Git": "/NoGit\n",
            "a Git that does not resolve": "/Missing\n",
            "a Git inside the turn's folder": "/work/P/Dev\n",
            "a Git inside the workspace": "/work/W/Dev\n",
            "the shim again": "/\n",
        }
        for name, answer in refused.items():
            with self.subTest(name):
                self.assertIsNone(pick(answer))
        links["/Dev/usr/bin/git"] = "/Dev/libexec/git-real"           # its real path is what runs
        exists_real = {"/usr/bin/git", "/Dev/libexec/git-real"}.__contains__
        self.assertEqual(find_git({"PATH": "/usr/bin"}, (), "darwin", exists_real, real, lambda c, t: "/Dev\n"),
                         "/Dev/libexec/git-real")

    def test_the_stub_probe_runs_with_gits_environment(self):
        seen = {}

        def record(command, **kwargs):
            seen.update(kwargs.get("env") or {"<inherited>": "1"})
            return subprocess.CompletedProcess(command, 0, stdout=b"/Dev\n")

        with mock.patch.dict(os.environ, {"DEVELOPER_DIR": "/elsewhere", "xcrun_db": "/elsewhere/db"}), \
                mock.patch.object(git_state.subprocess, "run", record):
            answer = git_state.xcode_select(["/usr/bin/xcode-select", "-p"], 1.0)
        self.assertEqual(answer, "/Dev\n")
        self.assertNotIn("<inherited>", seen)
        self.assertNotIn("DEVELOPER_DIR", seen)   # xcode-select -p would print it instead of the selected folder
        self.assertNotIn("xcrun_db", seen)

    def test_the_probe_is_bounded_by_the_deadline(self):
        # The xcode-select lookup is part of the read and counts against its deadline: read_git hands find_git
        # what is left of it, and find_git hands that to the probe. Both links, with nothing run.
        seen = []

        def record(command, **kwargs):
            seen.append(kwargs.get("timeout"))
            return subprocess.CompletedProcess(command, 0, stdout=b"/Dev\n")

        exists = {"/usr/bin/git", "/Dev/usr/bin/git"}.__contains__
        with mock.patch.object(git_state.subprocess, "run", record):
            self.assertEqual(find_git({"PATH": "/usr/bin"}, (), "darwin", exists, lambda p: p, timeout=0.75),
                             "/Dev/usr/bin/git")
        self.assertEqual(seen, [0.75])
        given = []
        d = folder()
        (d / ".git").mkdir()
        with mock.patch.object(git_state, "find_git", lambda *args, **kwargs: given.append(kwargs.get("timeout"))):
            self.assertEqual(read_git(str(d), deadline=1.0), {"reason": "git-not-found"})
        self.assertEqual(len(given), 1)
        self.assertTrue(given[0] is not None and 0 < given[0] <= 1.0, given)

    def test_variables_that_choose_the_program_are_dropped(self):
        env = git_env({"PATH": "/bin", "DEVELOPER_DIR": "/x", "SDKROOT": "/x", "TOOLCHAINS": "x",
                       "DYLD_INSERT_LIBRARIES": "/x.dylib", "DYLD_LIBRARY_PATH": "/x", "LD_PRELOAD": "/x.so",
                       "LD_LIBRARY_PATH": "/x", "LDFLAGS": "-L/x", "xcrun_db": "/x", "XCRUN_VERBOSE": "1",
                       "Xcrun_Nocache": "1", "XCRUNX": "kept: not the prefix xcrun_"})
        self.assertEqual(sorted(k for k in env if not k.startswith("GIT_")), ["LDFLAGS", "PATH", "XCRUNX"])

    def shim_and_developer_git(self) -> str:
        """The developer folder's Git that replaces the shim here, or a skip where there is none to test. Also
        the fail-safe of the test below: it reads with /usr/bin first on PATH only after this, in this process,
        shows the code under test will not pick the shim."""
        if sys.platform != "darwin" or not os.path.isfile(git_state.SHIM):
            self.skipTest("only macOS has the /usr/bin/git shim")
        chosen = find_git({"PATH": "/usr/bin:/bin"})
        if chosen is None:
            self.skipTest("no developer folder with a Git (the Command Line Tools stub)")
        self.assertNotEqual(os.path.realpath(chosen), git_state.SHIM, "the code under test picks the shim")
        return chosen

    def shim(self, xcrun_db: Path) -> subprocess.CompletedProcess:
        """The shim itself, for a control only, and only with xcrun_db naming a scratch file."""
        assert xcrun_db.parent.resolve().is_relative_to(TEMP), xcrun_db
        env = {"PATH": "/usr/bin:/bin", "HOME": str(HOME), "xcrun_db": str(xcrun_db)}
        return subprocess.run([git_state.SHIM, "--version"], env=env, capture_output=True, text=True, timeout=30)

    @needs_git
    def test_a_poisoned_xcrun_cache_does_not_choose_the_git(self):
        # The shim runs what its xcrun cache names, and a writer of the temporary folders can write the cache.
        # A scratch cache, built by running the shim once with xcrun_db naming it, has every git entry
        # rewritten to a marker script; the read runs with xcrun_db naming it and /usr/bin first on PATH.
        self.shim_and_developer_git()
        cache = TEMP / f"xcrun_db-{os.urandom(4).hex()}"
        script, marker = planted("poisoned-git")
        self.shim(cache)
        if not cache.exists():
            self.skipTest("the shim made no cache at xcrun_db")
        if not poison_xcrun_cache(cache, script):
            self.skipTest("the xcrun cache is not in the format this test rewrites")
        self.shim(cache)                                           # the control: the shim runs the planted script
        if not marker.exists():
            self.skipTest(f"the control did not run the program a poisoned xcrun cache names on {sys.platform}")
        marker.unlink()
        d = repo()
        (d / "a.txt").write_text("changed\n", encoding="utf-8")
        state = read_git(str(d), env={**os.environ, "PATH": "/usr/bin:/bin", "xcrun_db": str(cache)})
        self.assertFalse(marker.exists(), "the program the poisoned cache names ran as Git")
        self.assertEqual(state["head"], head(d))
        self.assertEqual(state["changed"], ["a.txt"])


@needs_git
class HostileTest(unittest.TestCase):
    def fired(self, marker: Path, what: str) -> None:
        """A control that cannot fire here shows nothing about the guard, so the test skips."""
        if not marker.exists():
            self.skipTest(f"the control did not {what} on {sys.platform} with Git {VERSION}")

    def assertNoMarker(self, marker: Path, state: dict, reason=None):
        self.assertFalse(marker.exists(), "the guarded read ran the planted program")
        if reason:
            self.assertEqual(state, {"reason": reason})
        else:
            self.assertIn("head", state)

    def test_hook(self):
        d = repo()
        script, marker = planted("hook")
        (d / ".git" / "hooks").mkdir()
        shutil.copy(script, d / ".git" / "hooks" / "post-index-change")  # runs when status writes the index
        stale(d / "a.txt")
        self.assertNoMarker(marker, read_git(str(d)))
        hooks = ("-c", f"core.hooksPath={git_state.DEV_NULL}")
        control(without(guarded(d), hooks), d)  # no index written: nothing to run the hook
        self.assertFalse(marker.exists())
        control(without(guarded(d), "--no-optional-locks"), d)  # the index is written; the hook is not found
        self.assertFalse(marker.exists())
        stale(d / "a.txt", 946684900)
        control(without(guarded(d), "--no-optional-locks", hooks), d)  # the control
        self.fired(marker, "run the hook")

    def test_fsmonitor(self):
        d = repo()
        script, marker = planted("fsmonitor")
        git(d, "config", "core.fsmonitor", str(script))
        control(without(guarded(d), ("-c", "core.fsmonitor=false")), d)
        self.fired(marker, "run the fsmonitor hook")
        marker.unlink()
        self.assertNoMarker(marker, read_git(str(d)))

    def test_gitattributes_filter_with_its_driver_in_git_config(self):
        for case in ("committed at the top", "uncommitted in a subfolder"):
            with self.subTest(case):
                d = repo({"a.txt": "a\n", "sub/b.txt": "b\n"})
                if case == "committed at the top":
                    (d / ".gitattributes").write_text("*.txt filter=evil\n", encoding="utf-8")
                    git(d, "add", ".gitattributes")
                    git(d, "commit", "-qm", "attributes")
                else:
                    (d / "sub" / ".gitattributes").write_text("*.txt filter=evil\n", encoding="utf-8")
                script, marker = planted("filter")
                git(d, "config", "filter.evil.clean", f'sh "{script.as_posix()}"')
                stale(d / "a.txt")
                stale(d / "sub" / "b.txt")
                self.assertNoMarker(marker, read_git(str(d)))
                control(without(guarded(d), f"--attr-source={git_state.EMPTY_TREE['sha1']}"), d)
                self.fired(marker, "run the filter")

    def test_info_attributes_filter_is_refused(self):
        d = repo()
        (d / ".git" / "info").mkdir()
        (d / ".git" / "info" / "attributes").write_text("*.txt filter=evil\n", encoding="utf-8")
        script, marker = planted("info-attributes")
        git(d, "config", "filter.evil.clean", f'sh "{script.as_posix()}"')
        stale(d / "a.txt")
        self.assertNoMarker(marker, read_git(str(d), log=lambda line: None), "refused")
        control(guarded(d), d)  # the control is the guarded status itself: --attr-source does not cover this file
        self.fired(marker, "run the filter")

    def test_include_if_config(self):
        d = repo()
        script, marker = planted("include")
        extra = d.parent / f"{d.name}-extra.gitconfig"
        extra.write_text(f'[core]\n\tfsmonitor = "{script.as_posix()}"\n', encoding="utf-8")
        git(d, "config", "includeIf.onbranch:main.path", str(extra))
        control(without(guarded(d), ("-c", "core.fsmonitor=false")), d)
        self.fired(marker, "read the included config")
        marker.unlink()
        self.assertNoMarker(marker, read_git(str(d)))

    def test_nested_repository_with_its_own_info_attributes(self):
        outer = repo()
        source = repo({"i.txt": "i\n"})
        git(outer, "clone", "-q", str(source), "inner")
        git(outer, "add", "inner")  # a gitlink
        git(outer, "commit", "-qm", "gitlink")
        inner = outer / "inner"
        (inner / ".git" / "info").mkdir(exist_ok=True)
        (inner / ".git" / "info" / "attributes").write_text("*.txt filter=evil\n", encoding="utf-8")
        script, marker = planted("nested")
        git(inner, "config", "filter.evil.clean", f'sh "{script.as_posix()}"')
        stale(inner / "i.txt")
        self.assertNoMarker(marker, read_git(str(outer)))
        control(without(guarded(outer), "--ignore-submodules=all"), outer)
        self.fired(marker, "start a git in the nested repository")

    def test_git_variables_are_dropped(self):
        d = repo()
        other = repo({"b.txt": "b\n"})
        index = str(other / ".git" / "index")  # --git-dir does not override GIT_INDEX_FILE
        out = subprocess.run(guarded(d), cwd=d, env={**git_env(), "GIT_INDEX_FILE": index}, capture_output=True).stdout
        if b"b.txt" not in out:
            self.skipTest(f"the control did not read another index on {sys.platform} with Git {VERSION}")
        state = read_git(str(d), env={**os.environ, "GIT_INDEX_FILE": index})
        self.assertEqual(state, clean_state(head=head(d), branch="main"))

    def test_global_config_is_not_read(self):
        home = folder()
        hide = home / "hide-txt"
        hide.write_text("*.txt\n", encoding="utf-8")
        (home / ".gitconfig").write_text(f'[core]\n\texcludesFile = "{hide.as_posix()}"\n', encoding="utf-8")
        d = repo()
        (d / "u.txt").write_text("u\n", encoding="utf-8")
        env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
        unguarded = git_env(env)
        del unguarded["GIT_CONFIG_GLOBAL"]
        out = subprocess.run(guarded(d), cwd=d, env=unguarded, capture_output=True).stdout
        if b"u.txt" in out:
            self.skipTest(f"the control did not read the global config on {sys.platform} with Git {VERSION}")
        self.assertEqual(read_git(str(d), env=env)["untracked"], ["u.txt"])

    def _elsewhere(self):
        """A repository elsewhere whose config runs a program, for .git files and links to point at."""
        target = repo()
        script, marker = planted("elsewhere")
        git(target, "config", "core.fsmonitor", str(script))
        return target, marker

    def test_git_file(self):
        target, marker = self._elsewhere()
        d = folder()
        (d / "a.txt").write_text("a\n", encoding="utf-8")
        (d / ".git").write_text(f"gitdir: {(target / '.git').as_posix()}\n", encoding="utf-8")
        control([FOUND, "status", "--porcelain=v2"], d)  # an unguarded read discovers through the file
        self.fired(marker, "follow the .git file")
        marker.unlink()
        self.assertNoMarker(marker, read_git(str(d)), "git-file-or-link")

    def test_git_link(self):
        target, marker = self._elsewhere()
        d = folder()
        try:
            os.symlink(target / ".git", d / ".git", target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"this OS or account cannot make a link: {exc}")
        control([FOUND, "status", "--porcelain=v2"], d)
        self.fired(marker, "follow the .git link")
        marker.unlink()
        self.assertNoMarker(marker, read_git(str(d)), "git-file-or-link")

    def test_commondir_is_refused(self):
        target, marker = self._elsewhere()
        git(target, "worktree", "add", "-q", str(target.parent / f"{target.name}-wt"))
        private = target / ".git" / "worktrees" / f"{target.name}-wt"
        d = folder()
        shutil.copytree(private, d / ".git")  # a plain folder whose commondir names another repository
        (d / ".git" / "commondir").write_text(str(target / ".git") + "\n", encoding="utf-8")
        (d / "a.txt").write_text("a\n", encoding="utf-8")
        control(without(guarded(d), ("-c", "core.fsmonitor=false")), d)
        self.fired(marker, "read the other repository's config")
        marker.unlink()
        self.assertNoMarker(marker, read_git(str(d), log=lambda line: None), "refused")


class _Writes:
    """An adapter whose agent writes a file, so the two records differ."""

    def run_turn(self, prompt, cwd, **options):
        Path(cwd, "made.txt").write_text("x", encoding="utf-8")
        yield event("text", text="wrote made.txt")
        yield event("done", ok=True, result="wrote")


class _Interrupted:
    def run_turn(self, prompt, cwd, **options):
        yield event("text", text="working")
        raise KeyboardInterrupt


class _Silent:
    def run_turn(self, prompt, cwd, **options):
        return iter(())


class TurnTest(unittest.TestCase):
    def setUp(self):
        self.store = SessionStore(folder())
        self.cwd = repo() if GIT else folder()

    def records(self, adapter, prompt="hi", agent="claude"):
        session = self.store.create(agent, str(self.cwd), "workspace", None)
        list(run_turn(session, adapter, prompt))
        return SessionStore(self.store.root).load(session.id).records

    def assertCarries(self, records):
        prompt = next(r for r in records if r["type"] == "prompt")
        done = records[-1]
        self.assertEqual(done["type"], "done")
        for record in (prompt, done):
            self.assertIn("git", record)
            if GIT_OK:
                self.assertEqual(record["git"]["head"], head(self.cwd))
        return prompt["git"], done["git"]

    def test_both_fake_adapters(self):
        for name, adapter in (("claude", ClaudeAdapter(FAKE_CLAUDE)), ("codex", CodexAdapter(FAKE_CODEX))):
            with self.subTest(name):
                records = self.records(adapter, agent=name)
                self.assertTrue(records[-1]["ok"], records[-1].get("error"))
                self.assertCarries(records)

    def test_a_failed_turn(self):
        records = self.records(ClaudeAdapter(FAKE_CLAUDE), "CRASH")
        self.assertFalse(records[-1]["ok"])
        self.assertCarries(records)

    @needs_git
    def test_done_is_read_after_the_agent(self):
        start, end = self.assertCarries(self.records(_Writes()))
        self.assertEqual(start["untracked"], [])
        self.assertEqual(end["untracked"], ["made.txt"])

    def test_an_interrupted_turn_and_one_without_a_result(self):
        session = self.store.create("claude", str(self.cwd), "workspace", None)
        with self.assertRaises(KeyboardInterrupt):
            list(run_turn(session, _Interrupted(), "hi"))
        records = SessionStore(self.store.root).load(session.id).records
        self.assertEqual(records[-1]["error"], "interrupted by the user")
        self.assertCarries(records)

        records = self.records(_Silent())
        self.assertEqual(records[-1]["error"], "the adapter ended without a result")
        self.assertCarries(records)

    @needs_git
    def test_a_failed_read_never_fails_the_turn(self):
        with (self.cwd / ".git" / "config").open("a", encoding="utf-8") as handle:
            handle.write("[broken\n")
        with mock.patch("git_state._log_stderr") as logged:
            records = self.records(ClaudeAdapter(FAKE_CLAUDE))
        self.assertTrue(records[-1]["ok"])
        self.assertEqual(records[-1]["git"], {"reason": "failed"})
        self.assertTrue(logged.called)

    def test_stop_records_the_state_when_the_worker_could_not(self):
        sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        threading.Thread(target=sleeper.wait, daemon=True).start()  # reaped as soon as it dies
        self.addCleanup(lambda: sleeper.poll() is None and sleeper.kill())
        session = self.store.create("claude", str(self.cwd), "workspace", None)
        session.append({"type": "prompt", "text": "x", "pid": sleeper.pid, "turn": 1})
        with mock.patch.dict(os.environ, {"OS_HARNESS_SESSIONS": str(self.store.root)}):
            with mock.patch("sys.stdout"):
                self.assertEqual(harness.main(["stop", session.id]), 0)
        done = SessionStore(self.store.root).load(session.id).last_done
        self.assertEqual(done["error"], "stopped by the user")
        self.assertIn("git", done)


if __name__ == "__main__":
    unittest.main()
