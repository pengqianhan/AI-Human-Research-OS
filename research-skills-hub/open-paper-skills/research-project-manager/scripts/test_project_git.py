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

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
import project_git  # noqa: E402
from project_git import find_git, git_env, init_command, init_project, locate, ls_files_command, tracked_count  # noqa: E402

TEMP = Path(tempfile.mkdtemp(prefix="rpm-git-")).resolve()  # every fixture lives here
HOME = TEMP / "home"
HOME.mkdir()
(HOME / "empty.gitconfig").write_text("", encoding="utf-8")
IDENTITY = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
FIXED = ["-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]


def tearDownModule():
    shutil.rmtree(TEMP, ignore_errors=True)


def fixture_env(**extra) -> dict:
    """For the Git that builds fixtures: no GIT_* variable, no user or system config, a throwaway HOME."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(HOME=str(HOME), USERPROFILE=str(HOME), XDG_CONFIG_HOME=str(HOME / ".config"))
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(HOME / "empty.gitconfig"))
    env.update(extra)
    return env


GIT = shutil.which("git")


def _version():
    if GIT is None:
        return None
    out = subprocess.run([GIT, "--version"], capture_output=True, text=True, env=fixture_env()).stdout
    match = project_git.VERSION.match(out)
    return (int(match.group(1)), int(match.group(2))) if match else None


VERSION = _version()
FOUND = find_git()  # the git the runner itself will run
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


FAKE_GIT = TEMP / "fake_git.py"
FAKE_GIT.write_text(
    "import os, sys, time\n"
    "time.sleep(float(os.environ.get('FAKE_SLEEP', '0')))\n"
    "args = sys.argv[1:]\n"
    "if '--version' in args:\n"
    "    print(os.environ.get('FAKE_VERSION', 'git version 2.50.0'))\n"
    "elif 'init' in args:\n"
    "    git_dir = next(a.split('=', 1)[1] for a in args if a.startswith('--git-dir='))\n"
    "    os.makedirs(os.path.join(git_dir, 'objects'), exist_ok=True)\n"
    "    open(os.path.join(git_dir, 'HEAD'), 'w').write('ref: refs/heads/main\\n')\n"
    "    open(os.path.join(git_dir, 'config'), 'w').write(os.environ.get('FAKE_CONFIG', '[core]\\n\\tbare = false\\n'))\n"
    "    sys.exit(int(os.environ.get('FAKE_EXIT', '0')))\n"
    "elif 'ls-files' in args:\n"
    "    sys.stdout.write(os.environ.get('FAKE_LS', 'a\\0b\\0'))\n",
    encoding="utf-8",
)
FAKE = [sys.executable, str(FAKE_GIT)]


def fake_env(**extra) -> dict:
    return {**os.environ, **extra}


class CommandTest(unittest.TestCase):
    """What every command carries, by construction."""

    def test_init_command(self):
        p = Path("/w/projects-folder/P")
        command = init_command(["git"], p)
        self.assertEqual(command[:3], ["git", f"--git-dir={p / '.git'}", f"--work-tree={p}"])
        self.assertEqual(command[-4:], ["init", "--quiet", "--template=", "--initial-branch=main"])
        for flag in ("--no-lazy-fetch", "--no-optional-locks", "core.fsmonitor=false",
                     f"core.hooksPath={project_git.DEV_NULL}", "protocol.allow=never"):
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
            return 2  # xcode-select -p without the Command Line Tools

        self.assertIsNone(find_git({"PATH": "/usr/bin"}, (), "darwin", exists, lambda p: p, probe))
        self.assertEqual(calls, [["/usr/bin/xcode-select", "-p"]])
        self.assertEqual(find_git({"PATH": "/usr/bin"}, (), "darwin", exists, lambda p: p, lambda c, t: 0), "/usr/bin/git")
        self.assertEqual(find_git({"PATH": "/usr/bin"}, (), "linux", exists, lambda p: p, probe), "/usr/bin/git")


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

    def test_an_init_that_writes_a_worktree_is_refused(self):
        ws = workspace()
        project = ws / "projects-folder" / "P"
        project.mkdir()
        env = fake_env(FAKE_CONFIG="[core]\n\tworktree = /elsewhere\n")
        self.assertEqual(init_project(FAKE, project, ws / "projects-folder", env=env), "failed")
        self.assertFalse(os.path.lexists(project / ".git"))

    def test_entry_cap(self):
        ws = workspace()
        (ws / ".git").mkdir()
        env = fake_env(FAKE_LS="x" * (project_git.TOKEN_CAP + 10))
        self.assertEqual(tracked_count(FAKE, ws, "projects-folder/P", env=env), (None, "failed"))
        self.assertEqual(tracked_count(FAKE, ws, "projects-folder/P", env=fake_env()), (2, ""))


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
            self.assertEqual(self.init(), "failed")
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


if __name__ == "__main__":
    unittest.main()
