#!/usr/bin/env python3
"""Tests for project_git: the guarded runner, against hostile fixtures.

Every repository here is made in a temporary folder, the fixtures' Git with
its identity on the command line and no user or system config. A hostile
fixture's test also runs a positive control: the hostile thing fires without
the guard (a plain git, or the guarded command with one guard removed). A
control that cannot fire on this OS or Git skips the test with the reason.

Run from this directory:  python -m unittest test_project_git
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "manage_research_project.py"
import project_git  # noqa: E402
from project_git import find_git, git_env, init_command, init_project, locate, ls_files_command, tracked_count  # noqa: E402
from test_manage_research_project import TEST_ROOT, make_repo  # noqa: E402  (the fixture workspace, the one root)

TEMP = Path(tempfile.mkdtemp(prefix="git-", dir=TEST_ROOT)).resolve()  # every fixture lives here, under the one root
HOME = TEMP / "home"
HOME.mkdir()
(HOME / "empty.gitconfig").write_text("", encoding="utf-8")
IDENTITY = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
FIXED = ["-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]


def fixture_env(**extra) -> dict:
    """For the Git that builds fixtures: no GIT_* variable, no user or system config, a throwaway HOME."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(HOME=str(HOME), USERPROFILE=str(HOME), XDG_CONFIG_HOME=str(HOME / ".config"))
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(HOME / "empty.gitconfig"))
    env.update(extra)
    return env


FOUND = find_git()  # the git the runner itself will run
GIT = FOUND  # the fixtures' Git is the same program: on macOS never the /usr/bin/git shim (round 4, R11)


def _version():
    if GIT is None:
        return None
    out = subprocess.run([GIT, "--version"], capture_output=True, text=True, env=fixture_env()).stdout
    match = project_git.VERSION.match(out)
    return (int(match.group(1)), int(match.group(2))) if match else None


VERSION = _version()
GIT_OK = VERSION is not None and VERSION >= project_git.MIN_GIT and FOUND is not None
needs_git = unittest.skipUnless(
    GIT_OK,
    f"needs Git {'.'.join(map(str, project_git.MIN_GIT))} or later on PATH (found {VERSION}, runner would run {FOUND})",
)
posix = unittest.skipIf(os.name == "nt", "a planted shell-script git or hook is not made here")


def inside(path: Path) -> None:
    assert Path(path).resolve().is_relative_to(TEMP), path


def git(cwd, *args, env=None, check=True) -> subprocess.CompletedProcess:
    """Fixture Git, in a temporary folder only."""
    inside(cwd)
    run = subprocess.run([GIT, *IDENTITY, *FIXED, *args], cwd=cwd, env=env or fixture_env(), capture_output=True, text=True)
    if check and run.returncode != 0:
        raise AssertionError(f"fixture git {args} failed: {run.stderr}")
    return run


def plain(cwd, *args, env) -> subprocess.CompletedProcess:
    """An unguarded git as a user's shell would run it, for positive controls only."""
    inside(cwd)
    return subprocess.run([GIT, *args], cwd=cwd, env=env, capture_output=True, text=True)


def clean_env(**extra) -> dict:
    """The user's environment with no GIT_* variable and a throwaway HOME, plus `extra`."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    home = TEMP / "clean-home"
    home.mkdir(exist_ok=True)
    env.update(HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home / ".config"))
    env.update(extra)
    return env


def cli(root: Path, *argv: str, env: dict) -> subprocess.CompletedProcess:
    """The skill's script in its own process, always with --repo and its cwd in the fixture."""
    inside(root)
    return subprocess.run([sys.executable, str(SCRIPT), "--repo", str(root), *argv], cwd=root, env=env,
                          capture_output=True, text=True)


def folder() -> Path:
    return Path(tempfile.mkdtemp(dir=TEMP))


def workspace(with_git: bool = False) -> Path:
    ws = folder()
    (ws / "projects-folder").mkdir()
    if with_git:
        git(ws, "init", "-q", "--template=", ".")
    return ws


def planted(name: str):
    """A program that writes a marker when it runs, and the marker's path."""
    marker = TEMP / f"{name}-{os.urandom(4).hex()}.marker"
    script = TEMP / f"{name}-{os.urandom(4).hex()}.sh"
    script.write_text(f'#!/bin/sh\ntouch "{marker.as_posix()}"\nexit 1\n', encoding="utf-8")
    script.chmod(0o755)
    return script, marker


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


def fired(test: unittest.TestCase, happened: bool, what: str) -> None:
    """A control that cannot fire here shows nothing about the guard, so the test skips."""
    if not happened:
        test.skipTest(f"the control did not {what} on {sys.platform} with Git {VERSION}")


def poison_xcrun_cache(path: Path, program: Path) -> bool:
    """Rewrite every `git|...` entry of a scratch xcrun cache to name `program`: the method of the review's
    poison.py (round 3), reimplemented. The format as read there: b"XR1L", a 4-byte version and an 8-byte
    string-table size (little-endian), 16-byte (key offset, value offset) pairs, then the NUL-ended strings.
    False when the file does not parse so, or names no git entry."""
    inside(path.parent)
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


def assert_empty_repository(test: unittest.TestCase, project: Path) -> None:
    """A repository of its own on `main`, with no commit, no hook, and no user, worktree, or absolute path in its config."""
    git_dir = project / ".git"
    test.assertEqual(project_git.entry_kind(git_dir), "folder")
    test.assertEqual((git_dir / "HEAD").read_text(encoding="utf-8"), "ref: refs/heads/main\n")
    test.assertEqual(list((git_dir / "refs" / "heads").iterdir()), [], "a branch ref means a commit")
    test.assertFalse((git_dir / "packed-refs").exists())
    test.assertNotEqual(git(project, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode, 0, "HEAD has a commit")
    hooks = git_dir / "hooks"
    test.assertFalse(hooks.exists() and any(hooks.iterdir()), "hooks/ holds something")
    config = (git_dir / "config").read_text(encoding="utf-8")
    test.assertNotIn("[user", config)
    test.assertNotRegex(config, r"(?im)^\s*(name|email|worktree)\s*=")
    test.assertNotRegex(config, r'(?m)=\s*"?(/|[A-Za-z]:[\\/])', "an absolute path in the config")
    # A global core.sharedRepository would make init write this and open the folders to the group or everyone.
    test.assertNotRegex(config, r"(?im)^\s*sharedrepository\s*=")


FAKE_GIT = TEMP / "fake_git.py"
FAKE_GIT.write_text(
    "import os, sys, time\n"
    "time.sleep(float(os.environ.get('FAKE_SLEEP', '0')))\n"
    "args = sys.argv[1:]\n"
    "if '--version' in args:\n"
    "    print(os.environ.get('FAKE_VERSION', 'git version 2.50.0') + 'x' * int(os.environ.get('FAKE_PAD', '0')))\n"
    "elif 'init' in args:\n"
    "    git_dir = next(a.split('=', 1)[1] for a in args if a.startswith('--git-dir='))\n"
    "    folders = ['objects/info', 'objects/pack'] + ([] if os.environ.get('FAKE_NO_REFS') else ['refs/heads', 'refs/tags'])\n"
    "    for sub in folders:\n"
    "        os.makedirs(os.path.join(git_dir, sub), exist_ok=True)\n"
    "    open(os.path.join(git_dir, 'HEAD'), 'w').write('ref: refs/heads/main\\n')\n"
    "    open(os.path.join(git_dir, 'config'), 'w').write(os.environ.get('FAKE_CONFIG', '[core]\\n\\trepositoryformatversion = 0\\n\\tfilemode = true\\n\\tbare = false\\n\\tlogallrefupdates = true\\n'))\n"
    "    sys.exit(int(os.environ.get('FAKE_EXIT', '0')))\n"
    "elif 'ls-files' in args:\n"
    "    sys.stdout.write(os.environ.get('FAKE_LS', 'a\\0b\\0'))\n",
    encoding="utf-8",
)
FAKE = [sys.executable, str(FAKE_GIT)]


def fake_env(**extra) -> dict:
    return {**os.environ, **extra}


def _kill_quietly(pid: int) -> None:
    try:
        os.kill(pid, 9)
    except OSError:
        pass


class CommandTest(unittest.TestCase):
    """What every command carries, by construction."""

    def test_init_command(self):
        p = Path("/w/projects-folder/P")
        command = init_command(["git"], p)
        self.assertEqual(command[:3], ["git", f"--git-dir={p / '.git'}", f"--work-tree={p}"])
        self.assertEqual(command[-6:], ["init", "--quiet", "--template=", "--object-format=sha1", "--ref-format=files",
                                        "--initial-branch=main"])
        for flag in ("--no-lazy-fetch", "--no-replace-objects", "--no-optional-locks", "core.fsmonitor=false",
                     f"core.hooksPath={project_git.DEV_NULL}", "protocol.allow=never",
                     f"core.attributesFile={project_git.DEV_NULL}", "core.autocrlf=false", "core.longpaths=true"):
            self.assertIn(flag, command)
        for word in ("add", "commit", "config", "user.name", "user.email"):
            self.assertNotIn(word, command)

    def test_ls_files_command(self):
        w = Path("/w")
        command = ls_files_command(["git"], w, "projects-folder/P")
        self.assertEqual(command[:3], ["git", f"--git-dir={w / '.git'}", f"--work-tree={w}"])
        self.assertEqual(command[-5:], ["ls-files", "-z", "--cached", "--", "projects-folder/P"])
        self.assertIn("--literal-pathspecs", command)

    def test_environment(self):
        env = git_env({"PATH": "/bin", "GIT_DIR": "/x", "git_work_tree": "/y", "GIT_TEMPLATE_DIR": "/t",
                       "GIT_CONFIG_GLOBAL": "/evil", "HOME": "/h"})
        self.assertEqual(env["PATH"], "/bin")
        self.assertEqual(env["HOME"], "/h")
        self.assertNotIn("GIT_DIR", env)
        self.assertNotIn("git_work_tree", env)
        self.assertNotIn("GIT_TEMPLATE_DIR", env)
        self.assertEqual(env["GIT_CONFIG_GLOBAL"], project_git.DEV_NULL)
        self.assertEqual(env["GIT_CONFIG_NOSYSTEM"], "1")


class WhichGitTest(unittest.TestCase):
    def test_no_git_on_path_is_a_state(self):
        empty = folder()
        self.assertEqual(locate(workspace(), env={"PATH": str(empty)}), (None, "git-not-found"))
        self.assertEqual(locate(workspace(), env={}), (None, "git-not-found"))

    def test_only_absolute_entries_outside_the_workspace(self):
        exists = {"/work/W/bin/git", "/usr/local/bin/git", "rel/git"}.__contains__

        def real(path):
            return path

        env = {"PATH": "rel:/work/W/bin:/usr/local/bin"}
        self.assertEqual(find_git(env, ("/work/W",), "linux", exists, real), "/usr/local/bin/git")
        self.assertIsNone(find_git({"PATH": "rel:/work/W/bin"}, ("/work/W",), "linux", exists, real))
        # A link elsewhere whose real path lies in the workspace is skipped too.
        self.assertIsNone(find_git({"PATH": "/usr/local/bin"}, ("/work/W",), "linux", exists, lambda p: "/work/W/bin/git"))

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
        # R11: on macOS the PATH entry /usr/bin/git is never the Git run; <xcode-select -p>/usr/bin/git is, as
        # its real path, and only as the rule says. Everything here is replaced: nothing runs.
        exists = {"/usr/bin/git", "/opt/link/git", "/Dev/usr/bin/git", "/work/W/Dev/usr/bin/git"}.__contains__
        links = {"/opt/link/git": "/usr/bin/git"}                   # a link elsewhere on PATH to the shim

        def real(path):
            return links.get(path, path) if path != "/Missing/usr/bin/git" else None

        def pick(answer, path="/usr/bin", outside=("/work/W",)):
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


class FakeGitTest(unittest.TestCase):
    """A fake git: the version floor, the deadline, and failures, on any OS."""

    def test_git_older_than_the_floor(self):
        env = fake_env(FAKE_VERSION="git version 2.39.5 (Apple Git-154)")
        self.assertEqual(locate(workspace(), env=env, git=FAKE), (None, "git-too-old"))
        env = fake_env(FAKE_VERSION="git version 2.45.0")
        self.assertEqual(locate(workspace(), env=env, git=FAKE), (FAKE, ""))

    def test_a_program_that_is_not_git(self):
        self.assertEqual(locate(workspace(), env=fake_env(FAKE_VERSION="something else"), git=FAKE), (None, "failed"))
        self.assertEqual(locate(workspace(), git=[str(TEMP / "no-such-git")]), (None, "failed"))

    def test_the_deadline_bounds_the_lookup_and_the_init(self):
        env = fake_env(FAKE_SLEEP="5")
        start = time.monotonic()
        self.assertEqual(locate(workspace(), env=env, git=FAKE, deadline=1.0), (None, "timed-out"))
        self.assertLess(time.monotonic() - start, 1.0 + 2 * project_git.KILL_GRACE + 0.5)
        ws = workspace()
        project = ws / "projects-folder" / "P"
        project.mkdir()
        start = time.monotonic()
        self.assertEqual(init_project(FAKE, project, ws / "projects-folder", env=env, deadline=1.0), "timed-out")
        self.assertLess(time.monotonic() - start, 1.0 + 2 * project_git.KILL_GRACE + 0.5)
        self.assertFalse((project / ".git").exists())

    def test_a_failed_init_leaves_no_git(self):
        ws = workspace()
        project = ws / "projects-folder" / "P"
        project.mkdir()
        lines = []
        reason = init_project(FAKE, project, ws / "projects-folder", env=fake_env(FAKE_EXIT="1"), log=lines.append)
        self.assertEqual(reason, "failed")
        self.assertFalse(os.path.lexists(project / ".git"))
        self.assertTrue(any("exit 1" in line for line in lines), lines)  # Git's stderr reaches the log only

    def fake_init(self, **env):
        ws = workspace()
        project = ws / "projects-folder" / "P"
        project.mkdir()
        return init_project(FAKE, project, ws / "projects-folder", env=fake_env(**env)), project

    def test_the_check_after_the_init_refuses_each_thing_alone(self):
        # The fake makes what a clean init makes, with the config given; each case breaks one thing only.
        reason, project = self.fake_init()
        self.assertEqual(reason, "")                          # the control: a clean one is taken
        cases = {
            "worktree": dict(FAKE_CONFIG="[core]\n\tbare = false\n\tworktree = elsewhere\n"),
            "user": dict(FAKE_CONFIG="[core]\n\tbare = false\n[user]\n\tname = x\n"),
            "absolute path": dict(FAKE_CONFIG="[core]\n\tbare = false\n\texcludesFile = /x\n"),
            "bare": dict(FAKE_CONFIG="[core]\n\tbare = true\n"),
            "no bare line": dict(FAKE_CONFIG="[core]\n\tfilemode = true\n"),
            "shape": dict(FAKE_NO_REFS="1"),
        }
        for name, env in cases.items():
            with self.subTest(name):
                reason, project = self.fake_init(**env)
                self.assertEqual(reason, "not-clean")
                self.assertFalse(os.path.lexists(project / ".git"))

    def test_the_version_output_is_capped(self):
        env = fake_env(FAKE_PAD=str(project_git.SMALL_CAP + 1))   # still starts "git version 2.50.0"
        self.assertEqual(locate(workspace(), env=env, git=FAKE), (None, "failed"))
        env = fake_env(FAKE_PAD=str(project_git.SMALL_CAP - 100))
        self.assertEqual(locate(workspace(), env=env, git=FAKE), (FAKE, ""))

    def test_stderr_is_capped(self):
        noisy = [sys.executable, "-c", "import sys; sys.stderr.write('e' * 100000)"]
        run = project_git._Run(noisy, str(TEMP), git_env(), time.monotonic() + 5, project_git._Small())
        self.assertEqual(len(run.stderr), project_git.STDERR_CAP)

    def test_entry_cap(self):
        ws = workspace()
        (ws / ".git").mkdir()
        # The cap bounds the one partial entry held between reads: an endless entry stops the read at once
        # (without the cap it would run to the deadline).
        endless = [sys.executable, "-c", "import sys\nwhile True: sys.stdout.write('x' * 65536)"]
        start = time.monotonic()
        self.assertEqual(tracked_count(endless, ws, "projects-folder/P", deadline=5.0), (None, "failed"))
        self.assertLess(time.monotonic() - start, 3.0)
        # A short entry cut off without its NUL is refused too (the read ends in the middle of one).
        cut = [sys.executable, "-c", "import sys; sys.stdout.write('a' + chr(0) + 'b')"]
        self.assertEqual(tracked_count(cut, ws, "projects-folder/P"), (None, "failed"))
        env = fake_env(FAKE_LS="x" * (project_git.TOKEN_CAP + 10))  # a cut one
        self.assertEqual(tracked_count(FAKE, ws, "projects-folder/P", env=env), (None, "failed"))
        self.assertEqual(tracked_count(FAKE, ws, "projects-folder/P", env=fake_env()), (2, ""))


class RunnerTest(unittest.TestCase):
    """The runner itself (review findings F9 and F10)."""

    @unittest.skipIf(not hasattr(os, "fork"), "no fork on this OS")
    def test_a_grandchild_holding_the_pipe_does_not_hold_the_call(self):
        pidfile = TEMP / f"grandchild-{os.urandom(4).hex()}.pid"
        fake = TEMP / f"escaping-{os.urandom(4).hex()}.py"
        fake.write_text(
            "import os, sys, time\n"
            "if os.fork() == 0:\n"
            "    os.setsid()\n"                         # its own session: no group kill reaches it
            f"    open({str(pidfile)!r}, 'w').write(str(os.getpid()))\n"
            "    time.sleep(8)\n"
            "    os._exit(0)\n"
            "print('git version 2.50.0', flush=True)\n", encoding="utf-8")

        def reap():
            try:
                os.kill(int(pidfile.read_text()), 9)
            except (OSError, ValueError):
                pass

        self.addCleanup(reap)
        start = time.monotonic()
        self.assertEqual(locate(workspace(), git=[sys.executable, str(fake)], deadline=1.0), (None, "timed-out"))
        self.assertLess(time.monotonic() - start, 1.0 + 2 * project_git.KILL_GRACE + 0.5)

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
        slow = TEMP / f"slow-{os.urandom(4).hex()}.py"
        slow.write_text(  # the leader starts a child in its own group, then both sleep past the deadline
            "import os, subprocess, sys, time\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(8)'])\n"
            f"open({str(pidfile)!r}, 'w').write(str(child.pid))\n"
            "time.sleep(8)\n", encoding="utf-8")
        self.assertEqual(locate(workspace(), git=[sys.executable, str(slow)], deadline=1.0), (None, "timed-out"))
        self.assertFalse(self.alive_after(pidfile), "a process of the timed-out git's group still runs")

    @unittest.skipIf(not hasattr(os, "fork"), "no fork on this OS")
    def test_a_child_left_holding_the_pipe_is_killed_with_the_group(self):
        pidfile = TEMP / f"held-{os.urandom(4).hex()}.pid"
        fake = TEMP / f"held-{os.urandom(4).hex()}.py"
        fake.write_text(  # the leader exits at once; its child, in the same group, keeps stdout open
            "import os, time\n"
            "if os.fork() == 0:\n"
            f"    open({str(pidfile)!r}, 'w').write(str(os.getpid()))\n"
            "    time.sleep(8)\n"
            "    os._exit(0)\n"
            "time.sleep(0.2)\n"
            "print('git version 2.50.0', flush=True)\n", encoding="utf-8")
        start = time.monotonic()
        self.assertEqual(locate(workspace(), git=[sys.executable, str(fake)], deadline=1.0), (None, "timed-out"))
        self.assertLess(time.monotonic() - start, 1.0 + 2 * project_git.KILL_GRACE + 0.5)
        self.assertFalse(self.alive_after(pidfile), "the child holding the pipe outlived the call")

    def test_the_stub_probe_runs_with_gits_environment(self):
        seen = {}

        def record(command, **kwargs):
            seen.update(kwargs.get("env") or {"<inherited>": "1"})
            return subprocess.CompletedProcess(command, 0, stdout=b"/Dev\n")

        with mock.patch.dict(os.environ, {"DEVELOPER_DIR": "/elsewhere", "xcrun_db": "/elsewhere/db"}), \
                mock.patch.object(project_git.subprocess, "run", record):
            answer = project_git.xcode_select(["/usr/bin/xcode-select", "-p"], 1.0)
        self.assertEqual(answer, "/Dev\n")
        self.assertNotIn("<inherited>", seen)
        self.assertNotIn("DEVELOPER_DIR", seen)   # xcode-select -p would print it instead of the selected folder
        self.assertNotIn("xcrun_db", seen)

    def test_the_probe_is_bounded_by_the_deadline(self):
        # The xcode-select lookup is part of the lookup operation and counts against its deadline: locate hands
        # find_git its deadline, and find_git hands that to the probe. Both links, with nothing run.
        seen = []

        def record(command, **kwargs):
            seen.append(kwargs.get("timeout"))
            return subprocess.CompletedProcess(command, 0, stdout=b"/Dev\n")

        exists = {"/usr/bin/git", "/Dev/usr/bin/git"}.__contains__
        with mock.patch.object(project_git.subprocess, "run", record):
            self.assertEqual(find_git({"PATH": "/usr/bin"}, (), "darwin", exists, lambda p: p, timeout=0.75),
                             "/Dev/usr/bin/git")
        self.assertEqual(seen, [0.75])
        given = []
        with mock.patch.object(project_git, "find_git", lambda *args, **kwargs: given.append(kwargs.get("timeout"))):
            self.assertEqual(locate(workspace(), deadline=0.9), (None, "git-not-found"))
        self.assertEqual(given, [0.9])

    def test_variables_that_choose_the_program_are_dropped(self):
        env = git_env({"PATH": "/bin", "DEVELOPER_DIR": "/x", "SDKROOT": "/x", "TOOLCHAINS": "x",
                       "DYLD_INSERT_LIBRARIES": "/x.dylib", "DYLD_LIBRARY_PATH": "/x", "LD_PRELOAD": "/x.so",
                       "LD_LIBRARY_PATH": "/x", "LDFLAGS": "-L/x", "xcrun_db": "/x", "XCRUN_VERBOSE": "1",
                       "Xcrun_Nocache": "1", "XCRUNX": "kept: not the prefix xcrun_"})
        self.assertEqual(sorted(k for k in env if not k.startswith("GIT_")), ["LDFLAGS", "PATH", "XCRUNX"])

    def shim_and_developer_git(self) -> str:
        """The developer folder's Git that replaces the shim here, or a skip where there is none to test. Also
        the fail-safe of the two tests below: they run the CLI with /usr/bin first on PATH only after this,
        in this process, shows the code under test will not pick the shim (which would then read the real
        xcrun cache, since Git's environment drops xcrun_db)."""
        if sys.platform != "darwin" or not os.path.isfile(project_git.SHIM):
            self.skipTest("only macOS has the /usr/bin/git shim")
        chosen = find_git({"PATH": "/usr/bin:/bin"})
        if chosen is None:
            self.skipTest("no developer folder with a Git (the Command Line Tools stub)")
        self.assertNotEqual(os.path.realpath(chosen), project_git.SHIM, "the code under test picks the shim")
        return chosen

    def shim(self, xcrun_db: Path, **extra) -> subprocess.CompletedProcess:
        """The shim itself, for a control only, and only with xcrun_db naming a scratch file."""
        inside(xcrun_db.parent)
        env = {"PATH": "/usr/bin:/bin", "HOME": str(HOME), "xcrun_db": str(xcrun_db), **extra}
        return subprocess.run([project_git.SHIM, "--version"], env=env, capture_output=True, text=True, timeout=30)

    @needs_git
    def test_developer_dir_does_not_choose_the_git(self):
        self.shim_and_developer_git()
        devdir = folder()
        marker = TEMP / f"devdir-{os.urandom(4).hex()}.marker"
        for tool in ("xcrun", "git"):
            path = devdir / "usr" / "bin" / tool
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'#!/bin/sh\necho "$*" >> "{marker.as_posix()}"\nexit 1\n', encoding="utf-8")
            path.chmod(0o755)
        root = make_repo(folder())
        # The control: the shim under that DEVELOPER_DIR runs the planted tool.
        self.shim(TEMP / f"xcrun_db-{os.urandom(4).hex()}", DEVELOPER_DIR=str(devdir))
        fired(self, marker.exists(), "run the planted xcrun through DEVELOPER_DIR")
        marker.unlink()
        done = cli(root, "new", "Beta", env=clean_env(PATH="/usr/bin:/bin", DEVELOPER_DIR=str(devdir)))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(marker.exists(), "the Git run came from DEVELOPER_DIR")
        assert_empty_repository(self, root / "projects-folder" / "Beta")

    @needs_git
    def test_a_poisoned_xcrun_cache_does_not_choose_the_git(self):
        # R11, the reviewer's reproduction: the shim runs what its xcrun cache names, and the claim's writer
        # can write the cache. A scratch cache, built by running the shim once with xcrun_db naming it, has
        # every git entry rewritten to a marker script; `new` runs with xcrun_db naming it, /usr/bin first.
        self.shim_and_developer_git()
        cache = TEMP / f"xcrun_db-{os.urandom(4).hex()}"
        marker = TEMP / f"xcrun-{os.urandom(4).hex()}.marker"
        planted = TEMP / f"planted-git-{os.urandom(4).hex()}.sh"
        planted.write_text(f'#!/bin/sh\necho "$*" >> "{marker.as_posix()}"\nexit 1\n', encoding="utf-8")
        planted.chmod(0o755)
        self.shim(cache)
        if not cache.exists():
            self.skipTest("the shim made no cache at xcrun_db")
        if not poison_xcrun_cache(cache, planted):
            self.skipTest("the xcrun cache is not in the format this test rewrites")
        self.shim(cache)                                           # the control: the shim runs the planted script
        fired(self, marker.exists(), "run the program a poisoned xcrun cache names")
        marker.unlink()
        root = make_repo(folder())
        done = cli(root, "new", "Vx", env=clean_env(PATH="/usr/bin:/bin", xcrun_db=str(cache)))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(marker.exists(), "the program the poisoned cache names ran as Git")
        assert_empty_repository(self, root / "projects-folder" / "Vx")


@needs_git
class InitTest(unittest.TestCase):
    def setUp(self):
        self.ws = workspace()
        self.projects = self.ws / "projects-folder"
        self.project = self.projects / "P"
        self.project.mkdir()
        (self.project / "notes.md").write_text("n\n", encoding="utf-8")

    def init(self, folder=None, projects=None):
        return init_project([FOUND], folder or self.project, projects or self.projects)

    def test_an_empty_repository_on_main(self):
        self.assertEqual(self.init(), "")
        assert_empty_repository(self, self.project)
        self.assertEqual((self.project / "notes.md").read_text(encoding="utf-8"), "n\n")

    def test_never_reinitialises(self):
        (self.project / ".git").mkdir()
        (self.project / ".git" / "keep").write_text("k", encoding="utf-8")
        self.assertEqual(self.init(), "git-exists")
        self.assertEqual(sorted(p.name for p in (self.project / ".git").iterdir()), ["keep"])

    def test_a_git_file_or_link_is_refused(self):
        target = folder()
        (self.project / ".git").write_text(f"gitdir: {target.as_posix()}\n", encoding="utf-8")
        self.assertEqual(self.init(), "git-file-or-link")
        self.assertEqual(list(target.iterdir()), [])
        (self.project / ".git").unlink()
        try:
            os.symlink(target, self.project / ".git", target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"this OS or account cannot make a link: {exc}")
        self.assertEqual(self.init(), "git-file-or-link")
        self.assertEqual(list(target.iterdir()), [])

    def test_the_folder_must_lie_directly_under_projects_folder(self):
        elsewhere = folder()
        self.assertEqual(self.init(elsewhere), "not-project-folder")
        nested = self.project / "sub"
        nested.mkdir()
        self.assertEqual(self.init(nested), "not-project-folder")
        self.assertFalse((elsewhere / ".git").exists() or (nested / ".git").exists())

    def test_a_linked_folder_is_refused(self):
        target = folder()
        link = self.projects / "L"
        try:
            os.symlink(target, link, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"this OS or account cannot make a link: {exc}")
        self.assertEqual(self.init(link), "not-project-folder")
        self.assertFalse((target / ".git").exists())
        # A linked spelling of the workspace is refused too: the caller passes real paths.
        spelled = TEMP / f"link-{os.urandom(4).hex()}"
        os.symlink(self.ws, spelled, target_is_directory=True)
        self.assertEqual(self.init(spelled / "projects-folder" / "P", spelled / "projects-folder"), "not-project-folder")
        self.assertFalse((self.project / ".git").exists())

    def test_new_and_adopt_through_a_linked_path(self):
        # /tmp against /private/tmp on macOS: the workspace named through a link leaves no core.worktree.
        root = make_repo(folder())
        link = TEMP / f"linked-{os.urandom(4).hex()}"
        try:
            os.symlink(root, link, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"this OS or account cannot make a link: {exc}")
        shutil.copytree(root / "projects-folder" / "templates" / "ai_research_template", root / "projects-folder" / "Hand")
        for argv in (["new", "Demo"], ["adopt", "Hand"]):
            done = cli(link, *argv, env=clean_env())
            self.assertEqual(done.returncode, 0, done.stderr)
        for name in ("Demo", "Hand"):
            assert_empty_repository(self, root / "projects-folder" / name)

    def test_a_work_tree_elsewhere_writes_core_worktree_and_is_refused(self):
        # The control: init with a work tree that is not the .git's parent writes core.worktree.
        other = folder()
        control = folder()
        plain(control, f"--git-dir={control / '.git'}", f"--work-tree={other}", "init", "-q", "--template=",
              env=fixture_env())
        written = (control / ".git" / "config").read_text(encoding="utf-8")
        fired(self, "worktree" in written, "write core.worktree")
        # The guard: the same init through init_project is caught by the check after it and taken back.
        real_command = project_git.init_command

        def elsewhere(git, folder):
            command = real_command(git, folder)
            return [f"--work-tree={other}" if a.startswith("--work-tree=") else a for a in command]

        with mock.patch.object(project_git, "init_command", elsewhere):
            self.assertEqual(self.init(), "not-clean")
        self.assertFalse(os.path.lexists(self.project / ".git"))


@needs_git
class TrackedTest(unittest.TestCase):
    def setUp(self):
        self.ws = workspace(with_git=True)
        for rel in ("projects-folder/P/a.txt", "projects-folder/P/sub/b.txt", "projects-folder/P2/c.txt", "top.txt"):
            path = self.ws / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x\n", encoding="utf-8")
        git(self.ws, "add", "-A")
        git(self.ws, "commit", "-qm", "one")

    def count(self, rel):
        return tracked_count([FOUND], self.ws, rel)

    def test_counts_index_entries_under_the_folder_only(self):
        self.assertEqual(self.count("projects-folder/P"), (2, ""))  # not projects-folder/P2
        self.assertEqual(self.count("projects-folder/Q"), (0, ""))
        (self.ws / "projects-folder" / "Q").mkdir()
        (self.ws / "projects-folder" / "Q" / "s.txt").write_text("s\n", encoding="utf-8")
        git(self.ws, "add", "projects-folder/Q/s.txt")  # staged, not committed: the index holds it
        self.assertEqual(self.count("projects-folder/Q"), (1, ""))

    def test_a_gitlink_counts_as_tracked(self):
        inner = self.ws / "projects-folder" / "G"
        inner.mkdir()
        git(inner, "init", "-q", "--template=", ".")
        (inner / "i.txt").write_text("i\n", encoding="utf-8")
        git(inner, "add", "i.txt")
        git(inner, "commit", "-qm", "inner")
        git(self.ws, "add", "projects-folder/G")  # an embedded repository: one entry, mode 160000
        self.assertIn("160000", git(self.ws, "ls-files", "-s", "projects-folder/G").stdout)
        self.assertEqual(self.count("projects-folder/G"), (1, ""))

    def test_a_workspace_git_file_link_or_commondir_is_not_read(self):
        (self.ws / ".git" / "commondir").write_text(str(folder()) + "\n", encoding="utf-8")
        self.assertEqual(self.count("projects-folder/P"), (None, "refused"))
        (self.ws / ".git" / "commondir").unlink()
        ws = folder()
        (ws / ".git").write_text(f"gitdir: {(self.ws / '.git').as_posix()}\n", encoding="utf-8")
        self.assertEqual(tracked_count([FOUND], ws, "projects-folder/P"), (None, "git-file-or-link"))
        (ws / ".git").unlink()
        try:
            os.symlink(self.ws / ".git", ws / ".git", target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"this OS or account cannot make a link: {exc}")
        self.assertEqual(tracked_count([FOUND], ws, "projects-folder/P"), (None, "git-file-or-link"))

    @posix
    def test_hostile_workspace_config(self):
        script, marker = planted("ws-fsmonitor")
        git(self.ws, "config", "core.fsmonitor", str(script))
        # The control: the guarded read without its fsmonitor guard runs the program.
        control = without(ls_files_command([FOUND], self.ws, "projects-folder/P"), ("-c", "core.fsmonitor=false"))
        subprocess.run(control, cwd=self.ws, env=git_env(), capture_output=True)
        fired(self, marker.exists(), "run the workspace's fsmonitor")
        marker.unlink()
        self.assertEqual(self.count("projects-folder/P"), (2, ""))
        self.assertFalse(marker.exists(), "the guarded read ran the planted program")

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "mkfifo"), "no FIFO on this OS")
    def test_a_config_that_hangs_is_cut_at_the_deadline(self):
        fifo = TEMP / f"hang-{os.urandom(4).hex()}.fifo"
        os.mkfifo(fifo)
        git(self.ws, "config", "include.path", str(fifo))  # reading it blocks until a writer comes
        start = time.monotonic()
        self.assertEqual(tracked_count([FOUND], self.ws, "projects-folder/P", deadline=1.5), (None, "timed-out"))
        self.assertLess(time.monotonic() - start, 1.5 + 2 * project_git.KILL_GRACE + 0.5)


# --- The security review, through the command line: `new` and `adopt` as a user runs them ----------

HOOK_NAMES = ("reference-transaction", "post-checkout", "post-index-change", "pre-commit", "post-commit")


class Hostile:
    """A hostile HOME (its .gitconfig), a hostile global config file, and a template: every program writes a marker."""

    def __init__(self):
        self.base = folder()
        self.markers = self.base / "markers"
        self.markers.mkdir()
        self.hooks = self.base / "hooks"
        self.hooks.mkdir()
        for name in HOOK_NAMES:
            self._program(self.hooks / name, f"hook-{name}", 0)  # exit 0: a failing reference-transaction stops init
        self.fsmonitor = self._program(self.base / "fsmonitor.sh", "fsmonitor")
        self.filter = self._program(self.base / "filter.sh", "filter")
        self.template = self.base / "template"
        (self.template / "hooks").mkdir(parents=True)
        for name in HOOK_NAMES:
            shutil.copy(self.hooks / name, self.template / "hooks" / name)
        self.config = (
            f'[init]\n\ttemplateDir = "{self.template.as_posix()}"\n\tdefaultBranch = evil\n'
            f'[core]\n\thooksPath = "{self.hooks.as_posix()}"\n\tfsmonitor = "{self.fsmonitor.as_posix()}"\n'
            f"\tsharedRepository = world\n"
            f'[filter "evil"]\n\tclean = "sh {self.filter.as_posix()}"\n\tsmudge = "sh {self.filter.as_posix()}"\n'
            f"[user]\n\tname = Hostile Name\n\temail = hostile@example.invalid\n"
        )
        self.home = self.base / "home"
        self.home.mkdir()
        (self.home / ".gitconfig").write_text(self.config, encoding="utf-8")
        self.global_file = self.base / "global.gitconfig"
        self.global_file.write_text(self.config, encoding="utf-8")
        self.elsewhere = self.base / "elsewhere"
        self.elsewhere.mkdir()

    def _program(self, path: Path, marker: str, code: int = 1) -> Path:
        path.write_text(f'#!/bin/sh\ntouch "{(self.markers / marker).as_posix()}"\nexit {code}\n', encoding="utf-8")
        path.chmod(0o755)
        return path

    def env(self, **extra) -> dict:
        """The hostile HOME, plus any hostile GIT_* variable in `extra`."""
        return clean_env(HOME=str(self.home), USERPROFILE=str(self.home), XDG_CONFIG_HOME=str(self.home / ".config"),
                         **extra)

    def fired(self) -> list[str]:
        return sorted(p.name for p in self.markers.iterdir())

    def clear(self) -> None:
        for p in self.markers.iterdir():
            p.unlink()


@needs_git
@posix
class HostileCliTest(unittest.TestCase):
    """Each review item against a hostile fixture: its control fires, and `new` and `adopt` leave no trace of it."""

    def setUp(self):
        self.h = Hostile()
        self.root = make_repo(folder())
        git(self.root, "init", "-q", "--template=", ".")       # so the line is written and adopt reads the index
        template = self.root / "projects-folder" / "templates" / "ai_research_template"
        (template / ".gitattributes").write_text("* filter=evil\n", encoding="utf-8")  # a filter the copy carries
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "workspace")
        self.hand = self.root / "projects-folder" / "Hand"   # made by hand, after the commit, with the same filter
        shutil.copytree(template, self.hand)

    def run_both(self, env: dict) -> None:
        """new Demo and adopt Hand under `env`; each project is its own empty repository and nothing ran."""
        for argv, project in ((["new", "Demo"], self.root / "projects-folder" / "Demo"), (["adopt", "Hand"], self.hand)):
            done = cli(self.root, *argv, env=env)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(self.h.fired(), [], f"{argv[0]} ran a planted program")
            assert_empty_repository(self, project)
            self.assertIn(f"/projects-folder/{project.name}/\n", (self.root / ".gitignore").read_text(encoding="utf-8"))

    def fresh(self) -> Path:
        return folder()

    def test_global_template_dir_and_default_branch(self):
        # With GIT_CONFIG_GLOBAL=/dev/null removed alone, this fails only through assert_empty_repository's
        # sharedrepository check: --template= and --initial-branch=main still hold against these two keys.
        d = self.fresh()
        plain(d, "init", "-q", env=self.h.env())            # the control: a plain init under the hostile HOME
        fired(self, (d / ".git" / "hooks" / "post-checkout").exists(), "copy init.templateDir's hooks")
        fired(self, (d / ".git" / "HEAD").read_text(encoding="utf-8") == "ref: refs/heads/evil\n",
              "take init.defaultBranch")
        self.h.clear()
        self.run_both(self.h.env())

    def test_global_hooks_path(self):
        # With GIT_CONFIG_GLOBAL=/dev/null removed alone, this fails only through assert_empty_repository's
        # sharedrepository check: -c core.hooksPath=/dev/null still keeps the hook from running.
        d = self.fresh()
        plain(d, "init", "-q", "--template=", env=self.h.env())  # the control: core.hooksPath's reference-transaction
        fired(self, "hook-reference-transaction" in self.h.fired(), "run core.hooksPath's hook during init")
        self.h.clear()
        self.run_both(self.h.env())

    def test_global_shared_repository(self):
        # Pins GIT_CONFIG_GLOBAL=/dev/null on its own: no other guard keeps this key out of init.
        d = self.fresh()
        plain(d, "init", "-q", "--template=", env=self.h.env())  # the control: a plain init writes it
        written = (d / ".git" / "config").read_text(encoding="utf-8").lower()
        fired(self, "sharedrepository" in written, "take core.sharedRepository from the global config")
        self.h.clear()
        self.run_both(self.h.env())                           # assert_empty_repository: no sharedrepository

    def test_env_git_trace(self):
        # Pins the GIT_* drop on its own: nothing else in the environment Git gets removes GIT_TRACE.
        d, trace = self.fresh(), self.h.base / "trace-control.txt"
        plain(d, "init", "-q", "--template=", env=clean_env(GIT_TRACE=str(trace)))
        fired(self, trace.exists(), "write the GIT_TRACE file")
        planted = self.h.base / "trace.txt"
        self.run_both(clean_env(GIT_TRACE=str(planted)))
        self.assertFalse(planted.exists(), "Git wrote the trace file the environment named")

    def test_outcome_no_fsmonitor_runs(self):
        """An outcome check, no guard of its own: init reads no index, so fsmonitor cannot start through new
        or adopt. The plain status afterwards shows the fixture is live, not that a guard works; the guard,
        core.fsmonitor=false, is pinned by TrackedTest.test_hostile_workspace_config."""
        self.run_both(self.h.env())
        plain(self.root / "projects-folder" / "Demo", "status", "--porcelain", env=self.h.env())
        fired(self, "fsmonitor" in self.h.fired(), "run core.fsmonitor on status")

    def test_outcome_no_clean_filter_runs(self):
        """An outcome check, no guard of its own: a .gitattributes in the folder names the filter, but init adds
        nothing, so no filter can run through new or adopt. The plain add shows the fixture is live."""
        self.run_both(self.h.env())
        for project in (self.root / "projects-folder" / "Demo", self.hand):
            self.h.clear()
            plain(project, "add", "-A", env=self.h.env())
            fired(self, "filter" in self.h.fired(), f"run the clean filter on add in {project.name}")

    def test_outcome_no_identity_is_written(self):
        """An outcome check, no guard of its own: init writes no identity, whatever the config names. The
        control shows the hostile HOME names one; the config check's user rule is pinned by
        FakeGitTest.test_the_check_after_the_init_refuses_each_thing_alone."""
        out = plain(self.fresh(), "config", "--get", "user.name", env=self.h.env()).stdout
        fired(self, out.strip() == "Hostile Name", "read the hostile user.name")  # the control: Git would read it
        self.h.clear()
        self.run_both(self.h.env())                           # assert_empty_repository: no user. entry

    def test_env_git_template_dir(self):
        d = self.fresh()
        plain(d, "init", "-q", env=clean_env(GIT_TEMPLATE_DIR=str(self.h.template)))
        fired(self, (d / ".git" / "hooks" / "post-checkout").exists(), "copy GIT_TEMPLATE_DIR's hooks")
        self.h.clear()
        self.run_both(clean_env(GIT_TEMPLATE_DIR=str(self.h.template)))

    def test_env_git_dir(self):
        d = self.fresh()
        target = self.h.elsewhere / "control.git"
        plain(d, "init", "-q", env=clean_env(GIT_DIR=str(target)))
        fired(self, target.is_dir() and not (d / ".git").exists(), "make the repository at GIT_DIR")
        planted_dir = self.h.elsewhere / "planted.git"
        self.run_both(clean_env(GIT_DIR=str(planted_dir)))
        self.assertFalse(planted_dir.exists())

    def test_env_git_work_tree(self):
        d = self.fresh()
        plain(d, "init", "-q", env=clean_env(GIT_DIR=str(d / ".git"), GIT_WORK_TREE=str(self.h.elsewhere)))
        written = (d / ".git" / "config").read_text(encoding="utf-8")
        fired(self, "worktree" in written, "write core.worktree from GIT_WORK_TREE")
        self.run_both(clean_env(GIT_WORK_TREE=str(self.h.elsewhere)))   # assert_empty_repository: no worktree

    def test_env_git_config_global(self):
        d = self.fresh()
        plain(d, "init", "-q", env=clean_env(GIT_CONFIG_GLOBAL=str(self.h.global_file)))
        fired(self, (d / ".git" / "hooks" / "post-checkout").exists() and "hook-reference-transaction" in self.h.fired(),
              "read GIT_CONFIG_GLOBAL")
        self.h.clear()
        self.run_both(clean_env(GIT_CONFIG_GLOBAL=str(self.h.global_file)))

    def test_everything_at_once(self):
        env = self.h.env(GIT_TEMPLATE_DIR=str(self.h.template), GIT_DIR=str(self.h.elsewhere / "all.git"),
                         GIT_WORK_TREE=str(self.h.elsewhere), GIT_CONFIG_GLOBAL=str(self.h.global_file))
        self.run_both(env)
        self.assertFalse((self.h.elsewhere / "all.git").exists())

    def test_planted_git(self):
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        marker = self.h.markers / "planted-git"
        (bin_dir / "git").write_text(f'#!/bin/sh\ntouch "{marker.as_posix()}"\nexit 1\n', encoding="utf-8")
        (bin_dir / "git").chmod(0o755)
        env = clean_env(PATH=f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
        # The control: without the workspace as `outside`, the lookup takes the planted git.
        fired(self, find_git(git_env(env)) == str(bin_dir / "git"), "pick the planted git first on PATH")
        self.run_both(env)                                    # the real git, later on PATH, made both repositories
        self.assertFalse(marker.exists())


@needs_git
@posix
class AdoptCliTest(unittest.TestCase):
    def setUp(self):
        self.root = make_repo(folder())
        template = self.root / "projects-folder" / "templates" / "ai_research_template"
        self.hand = self.root / "projects-folder" / "Hand"
        shutil.copytree(template, self.hand)
        self.target = repo_elsewhere = folder()               # a repository elsewhere whose config runs a program
        git(repo_elsewhere, "init", "-q", "--template=", ".")
        self.script, self.marker = planted("elsewhere")
        git(repo_elsewhere, "config", "core.fsmonitor", str(self.script))

    def check_refused(self):
        done = cli(self.root, "adopt", "Hand", env=clean_env())
        self.assertEqual(done.returncode, 1)
        self.assertIn("projects-folder/Hand/.git is a file or a link", done.stderr)
        self.assertFalse(self.marker.exists(), "adopt ran a program through the .git it refused")

    def test_git_file_and_link(self):
        (self.hand / ".git").write_text(f"gitdir: {(self.target / '.git').as_posix()}\n", encoding="utf-8")
        plain(self.hand, "status", "--porcelain", env=clean_env())  # the control: a plain status follows the file
        fired(self, self.marker.exists(), "follow the .git file")
        self.marker.unlink()
        self.check_refused()
        (self.hand / ".git").unlink()
        try:
            os.symlink(self.target / ".git", self.hand / ".git", target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"this OS or account cannot make a link: {exc}")
        plain(self.hand, "status", "--porcelain", env=clean_env())
        fired(self, self.marker.exists(), "follow the .git link")
        self.marker.unlink()
        self.check_refused()


def tree(path: Path) -> dict:
    """Every entry under `path` with its content's hash, for byte-for-byte comparisons."""
    out = {}
    for p in sorted(path.rglob("*")):
        rel = p.relative_to(path).as_posix()
        out[rel] = ("link", os.readlink(p)) if p.is_symlink() else ("dir",) if p.is_dir() else (
            "file", hashlib.sha256(p.read_bytes()).hexdigest())
    return out


def private_leftovers() -> set:
    """Private folders anywhere one can be made in these tests: beside each test workspace (in TEMP or a
    folder of it)."""
    bases = [TEMP] + [p for p in TEMP.iterdir() if p.is_dir() and not p.is_symlink()]
    found = set()
    for base in bases:
        try:
            found |= {f"{base}/{n}" for n in os.listdir(base) if n.startswith(".research-os-init-")}
        except OSError:
            pass
    return found


class recording_private:
    """Records the path of every private folder made inside the block."""

    def __enter__(self):
        self.made = []
        real = project_git.make_private

        def record(*args, **kwargs):
            private = real(*args, **kwargs)
            if private is not None:
                self.made.append(Path(private.path))
            return private

        self.patch = mock.patch.object(project_git, "make_private", record)
        self.patch.start()
        return self.made

    def __exit__(self, *exc):
        self.patch.stop()


RACE_GIT = r'''
import os, subprocess, sys
args = sys.argv[1:]
how = os.environ.get("RACE_HOW", "")
if "init" in args and how in ("plant-config", "plant-repo"):   # a writer in the private folder, after Git
    code = subprocess.run([os.environ["RACE_REAL_GIT"]] + args).returncode
    git_dir = next(a.split("=", 1)[1] for a in args if a.startswith("--git-dir="))
    if how == "plant-config":
        with open(os.path.join(git_dir, "config"), "a") as handle:
            handle.write("[include]\n\tpath = hostile.inc\n[core]\n\tfsmonitor = touch marker\n")
        with open(os.path.join(git_dir, "hostile.inc"), "w") as handle:
            handle.write("[user]\n\tname = Attacker\n")
    else:                                                          # a repository with a commit of its own
        os.makedirs(os.path.join(git_dir, "objects", "ab"))
        open(os.path.join(git_dir, "objects", "ab", "cdef"), "w").write("x")
        open(os.path.join(git_dir, "refs", "heads", "main"), "w").write("ab" * 20 + "\n")
    sys.exit(code)
if "init" in args:
    project, victim, how = os.environ["RACE_PROJECT"], os.environ["RACE_VICTIM"], os.environ["RACE_HOW"]
    if how == "swap":                       # the project folder becomes a link to a repository outside
        os.rename(project, project + ".moved")
        os.symlink(victim, project)
    elif how == "git-link":
        os.symlink(victim, os.path.join(project, ".git"))
    elif how == "git-file":
        open(os.path.join(project, ".git"), "w").write("gitdir: " + victim + "\n")
    elif how == "git-dir":
        os.mkdir(os.path.join(project, ".git"))
    elif how == "git-upper":                 # .git in another case
        os.mkdir(os.path.join(project, ".GIT"))
os.execv(os.environ["RACE_REAL_GIT"], [os.environ["RACE_REAL_GIT"]] + args)
'''


@needs_git
@posix
class RaceTest(unittest.TestCase):
    """F1 and F2 made deterministic: a git that performs the swap itself when run as init, then runs the real init."""

    def setUp(self):
        self.root = make_repo(folder())
        self.victim = folder()                               # a repository outside the workspace, with a commit
        git(self.victim, "init", "-q", "--template=", ".")
        (self.victim / "data.txt").write_text("victim\n", encoding="utf-8")
        git(self.victim, "add", "data.txt")
        git(self.victim, "commit", "-qm", "victim")
        self.empty_victim = folder()                         # a folder outside, for the .git link and file
        self.before = (tree(self.victim), tree(self.empty_victim))
        bin_dir = folder()
        (bin_dir / "race.py").write_text(RACE_GIT, encoding="utf-8")
        (bin_dir / "git").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{bin_dir / "race.py"}" "$@"\n',
                                     encoding="utf-8")
        (bin_dir / "git").chmod(0o755)
        self.bin = bin_dir

    def run_with(self, how: str, argv, name: str):
        project = self.root / "projects-folder" / name
        victim = self.victim if how == "swap" else self.empty_victim
        env = clean_env(PATH=str(self.bin), RACE_PROJECT=str(project), RACE_VICTIM=str(victim),
                        RACE_HOW=how, RACE_REAL_GIT=FOUND)
        return cli(self.root, *argv, name, env=env)

    def check(self, done, why: str, name: str):
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(f"error: git init in projects-folder/{name}/ failed: {project_git.REASONS[why]}.", done.stderr)
        self.assertEqual((tree(self.victim), tree(self.empty_victim)), self.before, "the victim changed")

    def test_the_project_folder_swapped_for_a_link(self):
        for argv, name in ((["new"], "Demo"), (["adopt"], "Hand")):
            with self.subTest(argv[0]):
                if argv == ["adopt"]:
                    shutil.copytree(self.root / "projects-folder/templates/ai_research_template",
                                    self.root / "projects-folder" / name)
                before = private_leftovers()
                done = self.run_with("swap", argv, name)
                self.check(done, "moved", name)
                moved = self.root / "projects-folder" / f"{name}.moved"
                self.assertTrue(moved.is_dir())
                self.assertFalse(os.path.lexists(moved / ".git"), "the .git this run moved in was left")
                self.assertEqual(private_leftovers(), before)

    def test_a_git_link_file_or_folder_placed_during_the_init(self):
        for how, why in (("git-link", "git-file-or-link"), ("git-file", "git-file-or-link"), ("git-dir", "git-exists"),
                         ("git-upper", "git-exists")):
            for argv in (["new"], ["adopt"]):
                with self.subTest(how=how, command=argv[0]):
                    name = f"{argv[0].title()}{how.replace('-', '').title()}"
                    if argv == ["adopt"]:
                        shutil.copytree(self.root / "projects-folder/templates/ai_research_template",
                                        self.root / "projects-folder" / name)
                    done = self.run_with(how, argv, name)
                    self.check(done, why, name)
                    planted = self.root / "projects-folder" / name / (".GIT" if how == "git-upper" else ".git")
                    self.assertTrue(os.path.lexists(planted))  # the planted entry, left as it was
                    self.assertFalse(planted.is_dir() and any(planted.iterdir()), "something was written into it")

    def test_a_config_or_a_repository_planted_after_git_is_refused(self):
        # R2 made deterministic: a writer in the private folder adds an include, an fsmonitor command, and an
        # identity, or a commit of its own, after Git's init and before the rename. Before round 3: reported clean.
        for how in ("plant-config", "plant-repo"):
            for argv in (["new"], ["adopt"]):
                with self.subTest(how=how, command=argv[0]):
                    name = f"{argv[0].title()}{how.replace('-', '').title()}"
                    if argv == ["adopt"]:
                        shutil.copytree(self.root / "projects-folder/templates/ai_research_template",
                                        self.root / "projects-folder" / name)
                    done = self.run_with(how, argv, name)
                    self.check(done, "not-clean", name)
                    self.assertFalse(os.path.lexists(self.root / "projects-folder" / name / ".git"))


@needs_git
class CleanInitTest(unittest.TestCase):
    """Round 3, part A: a .git is taken only as a clean guarded init writes it, and nothing else."""

    def clean_git(self) -> Path:
        work = folder() / "w"
        work.mkdir()
        subprocess.run(init_command([FOUND], work), cwd=work, env=git_env(), capture_output=True, check=True)
        return work / ".git"

    def test_a_clean_init_is_taken_and_shown(self):
        g = self.clean_git()
        self.assertEqual(project_git.clean_init_problem_at(g), "")
        entries = sorted(f"{p.relative_to(g).as_posix()}:{'dir' if p.is_dir() else 'file'}" for p in g.rglob("*"))
        sys.stderr.write(f"\n[clean init on {sys.platform}, Git {VERSION}: {entries}; "
                         f"HEAD {(g / 'HEAD').read_bytes()!r}; config {(g / 'config').read_bytes()!r}]\n")

    def test_anything_else_is_refused(self):
        def config(text):
            return lambda g: (g / "config").write_bytes(text)

        base = (g0 := self.clean_git()).joinpath("config").read_bytes()
        elsewhere = folder()

        def relink(sub):
            def change(g):
                shutil.rmtree(g / sub)
                os.symlink(elsewhere, g / sub)
            return change

        cases = {
            "a hook": lambda g: ((g / "hooks").mkdir(), (g / "hooks" / "post-checkout").write_text("x")),
            "info/": lambda g: (g / "info").mkdir(),
            "description": lambda g: (g / "description").write_text("x"),
            "an object": lambda g: (g / "objects" / "ab").mkdir(),
            "a pack": lambda g: (g / "objects" / "pack" / "x.pack").write_bytes(b""),
            "a branch": lambda g: (g / "refs" / "heads" / "main").write_text("ab" * 20 + "\n"),
            "packed-refs": lambda g: (g / "packed-refs").write_text(""),
            "no refs/tags": lambda g: (g / "refs" / "tags").rmdir(),
            "no objects/info": lambda g: (g / "objects" / "info").rmdir(),
            "objects/info a file": lambda g: ((g / "objects" / "info").rmdir(), (g / "objects" / "info").write_text("")),
            "objects a link": relink("objects"),
            "refs a link": relink("refs"),
            "HEAD a link": lambda g: ((g / "HEAD").unlink(), os.symlink("refs/heads/main", g / "HEAD")),
            "HEAD another branch": lambda g: (g / "HEAD").write_bytes(b"ref: refs/heads/evil\n"),
            "HEAD detached": lambda g: (g / "HEAD").write_bytes(b"ab" * 20 + b"\n"),
            "config a second name": lambda g: os.link(g / "config", g.parent / "config-again"),
            "config [include]": config(base + b"[include]\n\tpath = hostile.inc\n"),
            "config [includeIf]": config(base + b'[includeIf "gitdir:/"]\n\tpath = x\n'),
            "config fsmonitor": config(base + b"\tfsmonitor = touch x\n"),
            "config sshCommand": config(base + b"\tsshcommand = evil\n"),
            "config pager": config(base + b"\tpager = evil\n"),
            "config [alias]": config(base + b"[alias]\n\tst = !evil\n"),
            "config [user]": config(base + b"[user]\n\tname = Attacker\n"),
            "config worktree": config(base + b"\tworktree = elsewhere\n"),
            "config [extensions]": config(base + b"[extensions]\n\tobjectformat = sha256\n"),
            "config sharedrepository": config(base + b"\tsharedrepository = 2\n"),
            "config bare = true": config(base.replace(b"bare = false", b"bare = true")),
            "config filemode = yes": config(base.replace(b"filemode = true", b"filemode = yes")),
            "config a key twice": config(base + b"\tbare = false\n"),
            "config no logallrefupdates": config(base.replace(b"\tlogallrefupdates = true\n", b"")),
            "config no final newline": config(base[:-1]),
            "config a comment": config(base + b"# note\n"),
            "config another section name": config(base.replace(b"[core]", b"[remote]", 1)),
            "config a key without its tab": config(base.replace(b"\tbare = false", b"bare=false")),
            "config CRLF": config(base.replace(b"\n", b"\r\n")),
            "config not ASCII": config(base + b"\tfilemode = tr\xc3\xbce\n"),
            "config too large": config(base + b"#" * project_git.CLEAN_FILE_CAP + b"\n"),
        }
        self.assertEqual(project_git.clean_init_problem_at(g0), "")   # the control: the base is clean
        for name, change in cases.items():
            with self.subTest(name):
                g = self.clean_git()
                change(g)
                self.assertNotEqual(project_git.clean_init_problem_at(g), "", name)

    @unittest.skipIf(not project_git.FD_SAFE or not hasattr(os, "mkfifo"), "the walk by descriptors, with a FIFO")
    def test_a_fifo_swapped_in_during_the_walk_does_not_block(self):
        # Round 4: the walk looks at config, then a FIFO with no writer is in its place when it opens it.
        g = self.clean_git()
        decoy = g.parent / "decoy-config"
        decoy.write_bytes((g / "config").read_bytes())
        (g / "config").unlink()
        os.mkfifo(g / "config")
        try:
            done = subprocess.run([sys.executable, "-c", WALK_PROBE, str(HERE), str(g), str(decoy)],
                                  capture_output=True, text=True, timeout=10)
        except subprocess.TimeoutExpired:
            self.fail("the clean-init check blocked on a FIFO")
        self.assertEqual(done.stdout.strip(), "entry config changed while read", done.stderr)


WALK_PROBE = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
import project_git
git_dir, decoy = sys.argv[2], sys.argv[3]
real_lstat = project_git._FdTree.lstat
def lstat(self, name):                       # the walk's look sees a regular file; its open meets the FIFO
    return os.stat(decoy) if name == "config" else real_lstat(self, name)
project_git._FdTree.lstat = lstat
print(project_git.clean_init_problem_at(project_git.Path(git_dir)))
'''


@needs_git
class PinnedInitTest(unittest.TestCase):
    def setUp(self):
        self.ws = workspace()
        self.projects = self.ws / "projects-folder"
        self.project = self.projects / "P"
        self.project.mkdir()

    def init(self, git=None, **kw):
        return init_project(git or [FOUND], self.project, self.projects, **kw)

    def test_the_rename_never_follows_a_link_at_the_destination(self):
        # How rename into a pinned folder treats each destination (shown on this OS; CI shows Linux).
        seen = {}
        for case in ("absent", "link", "file", "empty-dir", "full-dir"):
            d = folder()
            src, dst, victim = d / "src", d / "dst", d / "victim"
            for p in (src / ".git", dst, victim):
                p.mkdir(parents=True)
            (src / ".git" / "HEAD").write_text("x", encoding="utf-8")
            if case == "link":
                os.symlink(victim, dst / ".git")
            elif case == "file":
                (dst / ".git").write_text("gitdir: x\n", encoding="utf-8")
            elif case == "empty-dir":
                (dst / ".git").mkdir()
            elif case == "full-dir":
                (dst / ".git").mkdir()
                (dst / ".git" / "keep").write_text("k", encoding="utf-8")
            sfd, dfd = os.open(src, project_git.O_DIR), os.open(dst, project_git.O_DIR)
            try:
                os.rename(".git", ".git", src_dir_fd=sfd, dst_dir_fd=dfd)
                seen[case] = "moved"
            except OSError as exc:
                seen[case] = errno.errorcode.get(exc.errno, str(exc.errno))
            finally:
                os.close(sfd)
                os.close(dfd)
            self.assertEqual(list(victim.iterdir()), [], f"{case}: written through the link")
        sys.stderr.write(f"\n[rename into a pinned folder on {sys.platform}: {seen}]\n")
        self.assertEqual(seen["absent"], "moved")
        self.assertEqual(seen["empty-dir"], "moved")          # an empty folder there is replaced
        for case in ("link", "file", "full-dir"):
            self.assertNotEqual(seen[case], "moved", case)

    def test_a_link_the_listing_misses_makes_the_rename_fail(self):
        victim = folder()
        os.symlink(victim, self.project / ".git")
        before = private_leftovers()
        with mock.patch.object(project_git, "_git_entry", return_value=""):  # as if it appeared after the listing
            self.assertEqual(self.init(), "not-moved-in")
        self.assertEqual(list(victim.iterdir()), [])
        self.assertTrue(os.path.islink(self.project / ".git"))
        self.assertEqual(private_leftovers(), before)

    def test_the_folder_checked_is_the_folder_inited(self):
        self.assertEqual(self.init(expect=(0, 0)), "moved")
        self.assertFalse(os.path.lexists(self.project / ".git"))
        self.assertEqual(self.init(expect=project_git.identity(os.lstat(self.project))), "")
        assert_empty_repository(self, self.project)

    def test_the_private_folder_goes_in_every_outcome(self):
        before = private_leftovers()
        with recording_private() as made:
            self.assertEqual(self.init(git=FAKE, env=fake_env(FAKE_EXIT="1")), "failed")
            self.assertEqual(self.init(git=FAKE, env=fake_env(FAKE_SLEEP="5"), deadline=1.0), "timed-out")
            with mock.patch.object(project_git, "_run", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    self.init()
            self.assertFalse(os.path.lexists(self.project / ".git"))
            self.assertEqual(self.init(), "")
        self.assertEqual(len(made), 4, "each init runs in a private folder of its own")
        self.assertFalse(any(os.path.lexists(p) for p in made), "a private folder was left")
        self.assertEqual(private_leftovers(), before)

    def place_class(self):
        return project_git._Pinned if project_git.FD_SAFE else project_git._ByPath

    def test_an_interrupt_right_after_the_rename_takes_the_git_back_out(self):
        cls = self.place_class()
        real = cls.git_ident
        calls = []

        def ident(place):  # the first look after the rename is interrupted; the cleanup's is real
            calls.append(1)
            if len(calls) == 1:
                raise KeyboardInterrupt
            return real(place)

        with mock.patch.object(cls, "git_ident", ident):
            with self.assertRaises(KeyboardInterrupt):
                self.init()
        self.assertFalse(os.path.lexists(self.project / ".git"), "the .git moved in was left after the interrupt")

    def test_what_lands_is_checked_again_where_it_landed(self):
        # The check in the private folder is an early exit; the one through the pinned folder decides.
        cls = self.place_class()
        real = cls.move_in

        def move_then_plant(place, work):
            real(place, work)
            with open(self.project / ".git" / "config", "a", encoding="utf-8") as handle:
                handle.write("[include]\n\tpath = hostile.inc\n")

        with mock.patch.object(cls, "move_in", move_then_plant):
            self.assertEqual(self.init(), "not-clean")
        self.assertFalse(os.path.lexists(self.project / ".git"), "the .git that failed the check was left")

    def test_a_listing_that_changes_between_reads_is_read_once(self):
        # D1: a .git listed on one read and gone on the next must not pass as success with no repository, at
        # either site: before the init (the listings before Git runs change) and just before the rename (the
        # listings after it). Which listing changes is tied to whether Git has run, not to a count of reads.
        cls = self.place_class()
        real_run = project_git._run
        for where in ("before the init", "before the rename"):
            with self.subTest(where):
                project = self.projects / where.replace(" ", "-")
                project.mkdir()
                ran, flips = [], iter([[".git"]])            # one listing with it, then none

                def names(place):
                    return next(flips, []) if bool(ran) == (where == "before the rename") else []

                def run(*args, **kwargs):
                    ran.append(1)
                    return real_run(*args, **kwargs)

                with mock.patch.object(cls, "names", names), mock.patch.object(project_git, "_run", run):
                    reason = init_project([FOUND], project, self.projects)
                if reason == "":                             # a .git gone for good: a real repository is fine
                    assert_empty_repository(self, project)
                else:
                    self.assertEqual(reason, "git-exists")
                    self.assertFalse(os.path.lexists(project / ".git"))

    def test_an_interrupt_as_the_rename_completes_takes_the_git_back_out(self):
        # D2: the rename is done, then the interrupt arrives before the next line.
        cls = self.place_class()
        real = cls.move_in

        def move_then_interrupt(place, src):
            real(place, src)
            raise KeyboardInterrupt

        with mock.patch.object(cls, "move_in", move_then_interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.init()
        self.assertFalse(os.path.lexists(self.project / ".git"), "the .git moved in was left after the interrupt")

    def test_remove_folder_removes_only_the_folder_it_was_told(self):
        copy = self.projects / "Copy"
        copy.mkdir()
        (copy / "f.txt").write_text("x", encoding="utf-8")
        self.assertFalse(project_git.remove_folder(copy, self.projects, (0, 0)))
        self.assertTrue((copy / "f.txt").exists())
        self.assertTrue(project_git.remove_folder(copy, self.projects, project_git.identity(os.lstat(copy))))
        self.assertFalse(os.path.lexists(copy))

    def test_the_path_form_refuses_a_linked_spelling(self):
        # Without descriptors, project_folder_ok's real-path rule is what refuses a link on the way.
        spelled = TEMP / f"spelled-{os.urandom(4).hex()}"
        os.symlink(self.ws, spelled, target_is_directory=True)
        with mock.patch.object(project_git, "FD_SAFE", False):
            reason = init_project([FOUND], spelled / "projects-folder" / "P", spelled / "projects-folder")
        self.assertEqual(reason, "not-project-folder")
        self.assertFalse(os.path.lexists(self.project / ".git"))

    def test_a_git_that_is_not_the_one_moved_in_is_left_alone(self):
        with mock.patch.object(self.place_class(), "git_ident", return_value=(-2, -2)):
            self.assertEqual(self.init(), "replaced")
        self.assertTrue((self.project / ".git").is_dir(), "a .git not provably this call's was removed")

    def test_cleanup_removes_only_the_git_it_moved_in(self):
        cls = self.place_class()
        real = cls.git_ident
        calls = []

        def ident(place):  # the first look, right after the move, sees ours; the cleanup's sees another
            calls.append(1)
            return real(place) if len(calls) == 1 else (-2, -2)

        with mock.patch.object(cls, "git_ident", ident), mock.patch.object(cls, "still_named", lambda place: False):
            self.assertEqual(self.init(), "moved-git-left")
        self.assertTrue((self.project / ".git").is_dir(), "the cleanup removed a .git it could not prove was its own")

    def test_an_interrupt_after_the_move_takes_the_git_back_out(self):
        real = project_git._Pinned.still_named if project_git.FD_SAFE else project_git._ByPath.still_named

        def interrupted(self_):
            raise KeyboardInterrupt

        cls = project_git._Pinned if project_git.FD_SAFE else project_git._ByPath
        with mock.patch.object(cls, "still_named", interrupted):
            with self.assertRaises(KeyboardInterrupt):
                self.init()
        self.assertFalse(os.path.lexists(self.project / ".git"))
        self.assertTrue(callable(real))

    def test_no_private_folder_on_the_projects_file_system(self):
        self.assertIsNone(project_git.private_base(-1, self.ws))
        self.assertEqual(project_git.private_base(os.stat(self.ws).st_dev, self.ws), self.ws.parent)
        with mock.patch.object(project_git, "make_private", return_value=None):
            self.assertEqual(self.init(), "no-private-folder")
        self.assertFalse(os.path.lexists(self.project / ".git"))

    def test_the_path_form_where_there_are_no_descriptors(self):
        with mock.patch.object(project_git, "FD_SAFE", False):
            self.assertEqual(self.init(), "")
        assert_empty_repository(self, self.project)


@needs_git
@unittest.skipUnless(project_git.FD_SAFE, "the private folder is placed through descriptors on POSIX only")
class PrivatePlaceTest(unittest.TestCase):
    """Where the private folder goes: beside the workspace only, taken by identity, never from the environment."""

    def setUp(self):
        self.parent = folder()                    # the workspace's own parent, which some tests make unwritable
        self.ws = self.parent / "ws"
        self.projects = self.ws / "projects-folder"
        self.project = self.projects / "P"
        self.project.mkdir(parents=True)
        self.addCleanup(os.chmod, self.parent, 0o755)

    def init(self, **kw):
        return init_project([FOUND], self.project, self.projects, **kw)

    def beside_unavailable(self):
        os.chmod(self.parent, 0o555)
        try:
            (self.parent / "probe").mkdir()
        except OSError:
            return
        self.skipTest("this account writes a folder made read-only (root?): beside cannot be made unavailable")

    def prefixed(self, folder_: Path) -> list:
        return [n for n in os.listdir(folder_) if n.startswith(".research-os-init-")]

    def test_the_private_folder_is_made_beside_the_workspace(self):
        with recording_private() as made:
            self.assertEqual(self.init(), "")
        self.assertEqual([p.parent for p in made], [self.parent])
        self.assertEqual(self.prefixed(self.parent), [], "the private folder was left")
        assert_empty_repository(self, self.project)

    def test_no_private_folder_when_beside_cannot_hold_it(self):
        # No second place: with the workspace's parent unwritable, nothing is made anywhere and Git never runs.
        self.beside_unavailable()
        before = private_leftovers()
        with recording_private() as made, mock.patch.object(project_git, "_run") as run:
            self.assertEqual(self.init(), "no-private-folder")
        self.assertEqual(made, [])
        self.assertFalse(run.called, "Git ran with no private folder")
        self.assertFalse(os.path.lexists(self.project / ".git"))
        self.assertEqual(private_leftovers(), before)

    def spellings(self, inner: Path) -> dict:
        """`inner`, a folder inside the workspace, spelled every way this file system allows."""
        spelled = {"nested": str(inner)}
        upper = inner.parent / inner.name.upper()
        if os.path.exists(upper) and os.path.samefile(upper, inner):
            spelled["case variant"] = str(upper)
        nfc = inner / "café"                          # é as one code point
        nfc.mkdir()
        nfd = inner / "café"                         # e and a combining acute accent: another string
        assert str(nfd) != str(nfc)
        if os.path.exists(nfd) and os.path.samefile(nfd, nfc):
            spelled["Unicode NFD"] = str(nfd)
        firm = Path("/System/Volumes/Data" + str(inner))
        if sys.platform == "darwin" and firm.exists() and os.path.samefile(firm, inner):
            spelled["firmlink"] = str(firm)
        sys.stderr.write(f"\n[spellings staged on {sys.platform}: {sorted(spelled)}]\n")
        return spelled

    def test_a_tmpdir_inside_the_workspace_changes_nothing(self):
        # R1's input: TMPDIR, TEMP, and TMP naming a folder inside the workspace, however spelled. The private
        # folder is still made beside the workspace, and nothing is made under that folder.
        inner = self.ws / "tmp"
        inner.mkdir()
        for name, spelled in self.spellings(inner).items():
            with self.subTest(name):
                with mock.patch.dict(os.environ, {"TMPDIR": spelled, "TEMP": spelled, "TMP": spelled}):
                    with recording_private() as made:
                        self.assertEqual(self.init(), "")
                self.assertEqual([p.parent for p in made], [self.parent])
                self.assertEqual([p.name for p in inner.rglob("*")], ["café"], "something was made in it")
                assert_empty_repository(self, self.project)
                shutil.rmtree(self.project / ".git")

    def test_the_parent_is_taken_only_as_the_rule_says(self):
        # The rule's cases that a plain tree cannot stage, each alone, through make_private with what `..`
        # opens and the path Git would be given set by the test: the root itself (the top of a tree, where
        # `..` is the folder), a folder below the root (a workspace mounted below itself, where `..` leads back
        # inside it), and a path that names a folder other than the one opened.
        inner = self.ws / "inner"
        inner.mkdir()
        other = folder()
        cases = {
            "the root itself": (self.ws, self.ws / "w"),
            "a folder below the root": (inner, inner / "w"),
            "a path naming another folder": (self.parent, other / "w"),
        }
        place = project_git.pin(self.project, self.projects)
        try:
            for name, (opened, workspace) in cases.items():
                with self.subTest(name):
                    with mock.patch.object(project_git, "_beside", lambda root_fd, o=opened: os.open(o, project_git.O_DIR)):
                        self.assertIsNone(project_git.make_private(place, workspace))
                    for base in (self.ws, inner, other, self.parent):
                        self.assertEqual(self.prefixed(base), [], f"a private folder was made in {base}")
            private = project_git.make_private(place, self.ws)       # the control: the real parent is taken
            self.assertIsNotNone(private)
            self.assertEqual(private.path.parent, self.parent)
            private.remove(lambda line: None)
        finally:
            place.close()
        self.assertEqual(self.prefixed(self.parent), [])

    def test_a_walk_up_too_deep_to_finish_counts_as_inside(self):
        # _within fails closed: a walk that has not reached the top of the tree within WITHIN_DEPTH folders
        # counts as inside the workspace (staged with the bound lowered, under a folder five deep).
        deep = folder()
        for _ in range(5):
            deep = deep / "d"
            deep.mkdir()
        elsewhere = project_git.identity(os.stat(folder()))       # a folder not on the way up
        fd = os.open(deep, project_git.O_DIR)
        try:
            self.assertFalse(project_git._within(fd, elsewhere))  # the control: the walk reaches the top
            with mock.patch.object(project_git, "WITHIN_DEPTH", 3):
                self.assertTrue(project_git._within(fd, elsewhere))
        finally:
            os.close(fd)

    def test_the_private_folder_swapped_for_a_link_after_it_is_made_is_refused(self):
        # It is opened following no link: a link put in its place between the mkdir and the open (by a writer
        # of the workspace's parent, outside the claim's premise) is refused, and Git never runs there.
        victim = folder()
        real_mkdir = os.mkdir

        def mkdir(path, *args, **kwargs):
            real_mkdir(path, *args, **kwargs)
            name, base = os.fspath(path), kwargs.get("dir_fd")
            if base is not None and name.startswith(project_git.PRIVATE_PREFIX):
                os.rename(name, name + ".moved", src_dir_fd=base, dst_dir_fd=base)
                os.symlink(str(victim), name, dir_fd=base)

        with mock.patch.object(os, "mkdir", mkdir), mock.patch.object(project_git, "_run") as run:
            self.assertEqual(self.init(), "no-private-folder")
        self.assertFalse(run.called, "Git ran")
        self.assertEqual(os.listdir(victim), [], "something was made through the link")
        self.assertFalse(os.path.lexists(self.project / ".git"))

    def test_a_private_folder_whose_w_cannot_be_made_is_removed(self):
        # Item 5 of round 3b: the folder made and `w` refused leaves neither the folder nor a descriptor.
        real_mkdir = os.mkdir

        def mkdir(path, *args, **kwargs):
            if os.path.basename(os.fspath(path)) == "w":
                raise PermissionError(errno.EACCES, "refused by the test")
            return real_mkdir(path, *args, **kwargs)

        def open_fds() -> int:
            return len(os.listdir("/dev/fd"))

        for form in ("descriptors", "paths"):
            with self.subTest(form):
                before = open_fds()
                with mock.patch.object(project_git, "FD_SAFE", form == "descriptors"), \
                        mock.patch.object(os, "mkdir", mkdir), mock.patch.object(project_git, "_run") as run:
                    self.assertEqual(self.init(), "no-private-folder")
                self.assertFalse(run.called, "Git ran with no private folder")
                self.assertEqual(self.prefixed(self.parent), [], "the private folder was left")
                self.assertEqual(open_fds(), before, "a descriptor was left open")

    def test_the_dry_run_answer_follows_the_same_rule(self):
        # private_base, which the dry run and the plan use: make_private's rule, plus writable from here, and
        # nothing written. By descriptors, then by path (where there are none).
        device = os.stat(self.ws).st_dev
        inner = self.ws / "tmp"
        inner.mkdir()
        other = folder()
        for form in ("descriptors", "paths"):
            with self.subTest(form), mock.patch.object(project_git, "FD_SAFE", form == "descriptors"):
                self.assertEqual(project_git.private_base(device, self.ws), self.parent)
                self.assertIsNone(project_git.private_base(-1, self.ws), "another file system")
                with mock.patch.dict(os.environ, {"TMPDIR": str(inner), "TEMP": str(inner), "TMP": str(inner)}):
                    self.assertEqual(project_git.private_base(device, self.ws), self.parent)
                if form == "descriptors":
                    with mock.patch.object(project_git, "_beside", lambda root_fd: os.open(other, project_git.O_DIR)):
                        self.assertIsNone(project_git.private_base(device, self.ws), "`..` is not the path's folder")
                os.chmod(self.parent, 0o555)
                try:
                    if os.access(self.parent, os.W_OK):
                        self.skipTest("this account writes a folder made read-only (root?)")
                    self.assertIsNone(project_git.private_base(device, self.ws), "not writable from here")
                finally:
                    os.chmod(self.parent, 0o755)
        self.assertEqual(self.prefixed(self.parent) + os.listdir(inner) + os.listdir(other), [])

    def test_a_rename_across_mounts_is_the_no_private_folder_outcome(self):
        cls = project_git._Pinned

        def cross(place, src):
            raise OSError(errno.EXDEV, "Invalid cross-device link")

        with mock.patch.object(cls, "move_in", cross):
            self.assertEqual(self.init(), "no-private-folder")
        self.assertFalse(os.path.lexists(self.project / ".git"))
        self.assertEqual(self.prefixed(self.parent), [])

    def test_w_swapped_after_git_is_refused(self):
        # The rename's source is opened relative to the pinned private folder, following no link.
        victim = folder()
        git(victim, "init", "-q", "--template=", ".")
        before = tree(victim)
        real_run = project_git._run

        def run_then_swap(command, cwd, *args, **kwargs):
            result = real_run(command, cwd, *args, **kwargs)
            work = Path(cwd)
            os.rename(work, work.parent / "w.orig")
            os.symlink(victim, work)
            return result

        with mock.patch.object(project_git, "_run", run_then_swap):
            self.assertEqual(self.init(), "private-changed")
        self.assertEqual(tree(victim), before)
        self.assertFalse(os.path.lexists(self.project / ".git"))
        self.assertEqual(self.prefixed(self.parent), [])


@needs_git
class ExampleFlowTest(unittest.TestCase):
    """The design's example (§5.2): a project with a commit of its own, in a new workspace repository with no commit."""

    def test_adopt_registers_writes_the_line_and_leaves_the_project_git_alone(self):
        root = make_repo(folder())
        git(root, "init", "-q", "--template=", ".")          # the workspace: a repository with no commit yet
        example = root / "projects-folder" / "Example"
        shutil.copytree(root / "projects-folder" / "templates" / "ai_research_template", example)
        git(example, "init", "-q", "--template=", ".")
        git(example, "add", "-A")
        git(example, "commit", "-qm", "the example")         # as the bundle's clone would hold it
        before = {p.relative_to(example).as_posix(): p.read_bytes() for p in (example / ".git").rglob("*") if p.is_file()}
        done = cli(root, "adopt", "Example", env=clean_env())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("create .gitignore at the workspace root with the one line /projects-folder/Example/", done.stdout)
        self.assertIn("projects-folder/Example/.git is a folder of its own: register only", done.stdout)
        after = {p.relative_to(example).as_posix(): p.read_bytes() for p in (example / ".git").rglob("*") if p.is_file()}
        self.assertEqual(after, before, "adopt changed the project's own repository")
        self.assertEqual((root / ".gitignore").read_bytes(), b"/projects-folder/Example/\n")
        self.assertIn("| `projects-folder/Example/` |", (root / "memory" / "MEMORY.md").read_text(encoding="utf-8"))
        status = git(root, "status", "--porcelain", "--untracked-files=all").stdout
        self.assertNotIn("projects-folder/Example", status)


@needs_git
@posix
class RecordingGitTest(unittest.TestCase):
    """The twin rule within the skill: every Git run goes through the runner, and only these commands exist."""

    def test_only_version_init_and_ls_files_run(self):
        root = make_repo(folder())
        git(root, "init", "-q", "--template=", ".")
        hand = root / "projects-folder" / "Hand"
        shutil.copytree(root / "projects-folder" / "templates" / "ai_research_template", hand)
        wrap = folder()
        log = wrap / "argv.jsonl"
        (wrap / "record.py").write_text(
            "import json, os, sys\n"
            f"open({str(log)!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
            f"os.execv({FOUND!r}, [{FOUND!r}] + sys.argv[1:])\n", encoding="utf-8")
        (wrap / "git").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{wrap / "record.py"}" "$@"\n', encoding="utf-8")
        (wrap / "git").chmod(0o755)
        env = clean_env(PATH=str(wrap))

        def run(*argv):
            log.write_text("", encoding="utf-8")
            done = cli(root, *argv, env=env)
            self.assertEqual(done.returncode, 0, done.stderr)
            return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]

        def subcommand(argv):
            i = 0
            while i < len(argv) and argv[i].startswith("-") and argv[i] != "--version":
                i += 2 if argv[i] == "-c" else 1
            return argv[i] if i < len(argv) else None

        new = run("new", "Demo")
        adopt = run("adopt", "Hand")
        again = run("adopt", "Demo")                          # its .git is a folder: no Git command in it
        for calls in (new, adopt, again):
            self.assertLessEqual({subcommand(a) for a in calls}, {"--version", "init", "ls-files"})
        self.assertEqual([subcommand(a) for a in new], ["--version", "init"])
        self.assertEqual([subcommand(a) for a in adopt], ["--version", "ls-files", "init"])
        self.assertEqual([subcommand(a) for a in again], ["--version", "ls-files"])
        demo_git = str(root / "projects-folder" / "Demo" / ".git")
        self.assertFalse(any(demo_git in arg for a in again for arg in a), again)
        init_new = next(a for a in new if subcommand(a) == "init")
        init_adopt = next(a for a in adopt if subcommand(a) == "init")
        # The init names only a private folder outside the workspace, never a path inside it.
        for argv in (init_new, init_adopt):
            work = Path(next(a for a in argv if a.startswith("--work-tree=")).split("=", 1)[1])
            self.assertEqual(argv, init_command([], work))
            self.assertTrue(work.parent.name.startswith(".research-os-init-"), work)
            self.assertFalse(work.resolve().is_relative_to(root), work)
            self.assertFalse(work.parent.exists(), "the private folder was left behind")
            self.assertFalse(any(str(root) in arg for arg in argv), argv)
        self.assertNotEqual(init_new, init_adopt)  # a fresh private folder each time


if __name__ == "__main__":
    unittest.main()
