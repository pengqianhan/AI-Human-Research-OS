"""The workspace is a Git repository with no commit, made by research-project-manager's rule
(scripts/project_git.py), used as it is: Git is found and held to its floor, and the empty repository is written by
project_git's make_empty_repository (no Git runs init). These tests pin every project_git name new_workspace.py
uses, that empty repository against a real guarded init (EmptyRepositoryTest, which CI also runs on the desktop
rows), and each failure. The failures use a fake Git placed first on PATH; the outcome and the
hostile-environment tests use the Git the rule finds, and skip, with the reason, where it finds none (except
EmptyRepositoryTest when EMPTY_REPOSITORY_NEEDS_GIT=1, as on CI's rows). No test writes a name or an email into
any config."""

from __future__ import annotations

import ast
import inspect
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import support as s

USED = {"find_git", "git_env", "guard_args", "locate", "make_empty_repository", "clean_init_problem_at", "_run", "_Small",
        "_Stop", "DEADLINE", "MIN_GIT"}  # and its reason strings, which GIT_REASONS maps (checked against REASONS below)


class ProjectGitNamesTest(unittest.TestCase):
    """Each name new_workspace.py takes from project_git.py, by name and call shape."""

    @classmethod
    def setUpClass(cls):
        cls.pg = s.project_git()

    def shape(self, name, *params):
        thing = getattr(self.pg, name, None)
        if thing is None:
            self.fail(f"project_git.{name} is gone; new_workspace.py calls it")
        got = list(inspect.signature(thing).parameters)
        if got[: len(params)] != list(params):
            self.fail(f"project_git.{name} changed its call shape: new_workspace.py passes {params}, it now takes {got}")

    def test_the_script_uses_exactly_the_names_pinned_here(self):
        text = (s.TEMPLATE / "new_workspace.py").read_text(encoding="utf-8")
        used = set(re.findall(r"\bpg\.([A-Za-z_]\w*)", text))
        self.assertEqual(used, USED, "new_workspace.py uses a project_git name this test does not pin, or no longer uses one")
        module = s.load_module(s.TEMPLATE / "new_workspace.py", "new_workspace_git_names")
        self.assertEqual(set(module.GIT_NAMES), USED, "new_workspace.GIT_NAMES, which it checks at load, differs from its use")

    def test_the_functions_keep_their_call_shapes(self):
        self.shape("find_git", "env")
        self.assertIn("timeout", inspect.signature(self.pg.find_git).parameters, "project_git.find_git lost its timeout")
        self.shape("git_env", "inherited")
        self.shape("guard_args", "git_dir", "work_tree")
        self.assertIn("--no-optional-locks", self.pg.guard_args(Path("g"), Path("w")), "project_git.guard_args changed")
        self.shape("locate", "workspace", "env", "git", "deadline", "log")
        self.shape("make_empty_repository", "where")
        self.shape("clean_init_problem_at", "git_dir")
        self.shape("_run", "command", "cwd", "env", "until", "sink", "step", "log")

    def test_the_runner_pieces_keep_their_behaviour(self):
        small = getattr(self.pg, "_Small", None)
        stop = getattr(self.pg, "_Stop", None)
        if small is None or stop is None:
            self.fail("project_git._Small or project_git._Stop is gone; new_workspace.py uses both")
        sink = small()
        self.assertTrue(sink(b"git version 2.99.0\n"), "project_git._Small no longer accepts a small answer")
        self.assertEqual(sink.text(), "git version 2.99.0", "project_git._Small.text() changed")
        self.assertTrue(issubclass(stop, Exception), "project_git._Stop is no longer an Exception")
        self.assertEqual(stop("failed").reason, "failed", "project_git._Stop no longer carries .reason")

    def test_the_constants_and_reasons_keep_their_meaning(self):
        self.assertIsInstance(self.pg.DEADLINE, (int, float), "project_git.DEADLINE changed type")
        self.assertGreater(self.pg.DEADLINE, 0)
        self.assertEqual(len(self.pg.MIN_GIT), 2, "project_git.MIN_GIT changed shape")
        module = s.load_module(s.TEMPLATE / "new_workspace.py", "new_workspace_reasons")
        self.assertEqual(sorted(set(module.GIT_REASONS) - set(self.pg.REASONS)), [],
                         "a project_git reason new_workspace.py maps is no longer one of project_git.REASONS")

    def test_the_runner_and_locate_answer_as_used(self):
        tmp = Path(tempfile.mkdtemp(prefix="template-pg-"))
        self.addCleanup(shutil.rmtree, tmp)
        git = [str(s.fake_git(tmp / "bin") / "git")]
        command, reason = self.pg.locate(tmp, git=git, deadline=self.pg.DEADLINE, log=lambda line: None)
        self.assertEqual((command, reason), (git, ""), "project_git.locate no longer answers (command, '')")
        (tmp / "w").mkdir()
        sink = self.pg._Small()
        result = self.pg._run([*git, "--version"], tmp / "w", self.pg.git_env(), time.monotonic() + self.pg.DEADLINE, sink,
                              "--version", lambda line: None)
        self.assertEqual((result.code, sink.text()), (0, "git version 2.99.0"), "project_git._run no longer answers so")
        self.assertEqual(self.pg.make_empty_repository(tmp / "w"), "", "project_git.make_empty_repository no longer answers ''")
        self.assertEqual(self.pg.make_empty_repository(tmp / "w"), ".git exists", "its answer for a .git in the way changed")
        self.assertEqual(self.pg.clean_init_problem_at(tmp / "w" / ".git"), "", "a clean .git no longer passes the check")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="template-git-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src = s.make_source(self.tmp)
        self.out = self.tmp / "out"
        self.out.mkdir()
        self.fake = s.fake_git(self.tmp / "fake-bin")

    def leftovers(self):
        return sorted(name for name in os.listdir(self.out) if name.startswith(".new-workspace-"))

    def run_fake(self, mode, *args):
        return s.run(self.src, str(self.out / "ws"), *args, env=s.env_with(self.fake, FAKE_GIT_MODE=mode))

    def steps(self, events):
        return [e["step"] for e in events if e["event"] == "step"]

    def in_process(self, module, target, env=None):
        buffer = io.StringIO()
        before = s.signal_state(module)
        with redirect_stdout(buffer), mock.patch.dict(os.environ, env or {}):
            code = module.main([str(target), "--json"], script=self.src / s.SCRIPT_REL)
        self.assertEqual(s.signal_state(module), before, "main left the signal mask or a stop handler changed")
        return code, [json.loads(line) for line in buffer.getvalue().splitlines()]

    def module(self):
        return s.load_module(self.src / s.SCRIPT_REL, f"new_workspace_git_{id(self)}")

    def real_git(self):
        command, reason = s.project_git().locate(self.tmp)
        if command is None:
            self.skipTest(f"no Git by project_git's rule ({reason})")
        return command


class FailureTest(Base):
    def test_no_git_writes_nothing(self):
        empty = self.tmp / "no-git-here"
        empty.mkdir()
        code, events, _ = s.run(self.src, str(self.out / "ws"), env=s.env_with(PATH=str(empty)))
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "no-git"}))
        self.assertEqual(self.steps(events)[-1], "find-git")
        self.assertEqual(os.listdir(self.out), [], "no-git made a folder")

    def test_an_old_git_is_refused_and_its_folder_removed(self):
        code, events, _ = self.run_fake("old")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-too-old", "floor": "2.45"}))
        self.assertEqual(self.steps(events)[-1], "git-init")
        self.assertEqual(os.listdir(self.out), [])

    def test_a_failing_version_check_is_refused_with_its_stderr_in_the_log(self):
        code, events, stderr = self.run_fake("fail")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-failed"}))
        self.assertEqual(self.steps(events)[-1], "git-init")
        self.assertIn("FAKE-GIT-FAILED", stderr)
        self.assertEqual(os.listdir(self.out), [])

    def test_a_version_check_past_the_deadline_is_stopped(self):
        module = self.module()
        real = module.load_git

        def short_deadline(plan):
            pg = real(plan)
            pg.DEADLINE = 1.0
            return pg

        started = time.monotonic()
        with mock.patch.object(module, "load_git", side_effect=short_deadline), mock.patch.object(sys, "stderr", io.StringIO()):
            code, events = self.in_process(module, self.out / "ws", {"PATH": f"{self.fake}{os.pathsep}{os.environ['PATH']}",
                                                                     "FAKE_GIT_MODE": "hang"})
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-timed-out"}))
        self.assertEqual(os.listdir(self.out), [])

    def with_writer(self, wrap):
        """The module, its project_git's make_empty_repository replaced by wrap(the real one)."""
        module = self.module()
        real = module.load_git

        def loaded(plan):
            pg = real(plan)
            pg.make_empty_repository = wrap(pg.make_empty_repository)
            return pg

        return module, mock.patch.object(module, "load_git", side_effect=loaded)

    def test_a_repository_holding_more_than_a_clean_init_is_refused(self):
        def wrap(write):
            def write_then_add(folder):
                problem = write(folder)
                (folder / ".git" / "hooks").mkdir()
                return problem
            return write_then_add

        module, patch = self.with_writer(wrap)
        err = io.StringIO()
        with patch, mock.patch.object(sys, "stderr", err):
            code, events = self.in_process(module, self.out / "ws", {"PATH": f"{self.fake}{os.pathsep}{os.environ['PATH']}"})
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-not-clean"}))
        self.assertEqual(self.steps(events)[-1], "git-init")
        self.assertIn("hooks", err.getvalue())
        self.assertEqual(os.listdir(self.out), [])

    def test_a_clean_git_already_in_the_build_folder_is_refused_not_reused(self):
        """A .git that would pass the clean-init check, put there before the write: the write's own refusal is what
        stops the build (git-not-clean); the check after it would take that .git."""
        module = self.module()
        real = module.git_init

        def plant_then_init(pg_, git_, folder):
            self.assertEqual(pg_.make_empty_repository(folder), "")   # a clean one, made before the build's own
            return real(pg_, git_, folder)

        err = io.StringIO()
        with mock.patch.object(module, "git_init", side_effect=plant_then_init), mock.patch.object(sys, "stderr", err):
            code, events = self.in_process(module, self.out / "ws", {"PATH": f"{self.fake}{os.pathsep}{os.environ['PATH']}"})
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-not-clean"}))
        self.assertIn("empty repository: .git exists", err.getvalue())
        self.assertEqual(os.listdir(self.out), [])

    def test_an_os_refusal_while_writing_the_repository_is_cannot_write(self):
        def wrap(write):
            def refused(folder):
                raise PermissionError(13, "Permission denied")
            return refused

        module, patch = self.with_writer(wrap)
        with patch, mock.patch.object(sys, "stderr", io.StringIO()):
            code, events = self.in_process(module, self.out / "ws", {"PATH": f"{self.fake}{os.pathsep}{os.environ['PATH']}"})
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "cannot-write", "os_reason": "Permission denied",
                                                   "errno": "EACCES"}))
        self.assertEqual(self.steps(events)[-1], "git-init")
        self.assertEqual(os.listdir(self.out), [])

    def test_a_git_changed_during_the_build_is_refused_before_the_rename(self):
        module = self.module()
        real = module.render

        def render_then_change(plan, viz, folder):
            real(plan, viz, folder)
            with open(folder / ".git" / "config", "a") as handle:
                handle.write("[alias]\n\tx = !true\n")

        with mock.patch.object(module, "render", side_effect=render_then_change), mock.patch.object(sys, "stderr", io.StringIO()):
            code, events = self.in_process(module, self.out / "ws", {"PATH": f"{self.fake}{os.pathsep}{os.environ['PATH']}"})
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-not-clean"}))
        self.assertEqual(self.steps(events)[-1], "move-into-place")
        self.assertFalse(os.path.lexists(self.out / "ws"))
        self.assertEqual(self.leftovers(), [])

    def test_a_manifest_without_the_git_module_is_refused(self):
        s.edit_manifest(self.src, lambda data: data["copies"]["files"].remove(
            "research-skills-hub/open-paper-skills/research-project-manager/scripts/project_git.py"))
        code, events, _ = self.run_fake("clean")
        self.assertEqual((code, events[-1]["reason"], events[-1]["rule"]), (1, "bad-manifest", "git-module-not-copied"))
        self.assertEqual(os.listdir(self.out), [])

    def test_a_git_module_that_does_not_load_is_refused(self):
        (self.src / s.PROJECT_GIT.relative_to(s.ROOT)).write_text("raise RuntimeError('planted')\n")
        code, events, _ = self.run_fake("clean")
        self.assertEqual((code, events[-1]["reason"], events[-1]["rule"]), (1, "bad-source", "git-module"))
        self.assertEqual(os.listdir(self.out), [])


class WhereGitRunsTest(Base):
    def test_git_runs_once_in_the_build_folder_and_never_init(self):
        """Where Git runs is what the fake Git itself sees (os.getcwd() inside it), not the argument passed."""
        module = self.module()
        real = module.load_git
        calls = []

        def recording(plan):
            pg = real(plan)
            run = pg._run

            def record(command, cwd, *args, **kwargs):
                calls.append(list(command))
                return run(command, cwd, *args, **kwargs)

            pg._run = record
            return pg

        log = self.tmp / "fake-git.log"
        with mock.patch.object(module, "load_git", side_effect=recording):
            code, events = self.in_process(module, self.out / "ws", {"PATH": f"{self.fake}{os.pathsep}{os.environ['PATH']}",
                                                                     "FAKE_GIT_LOG": str(log)})
        self.assertEqual(code, 0, events)
        seen = s.fake_log(log)
        self.assertEqual(len(seen), 1, seen)                # --version only: the repository is Python's
        record = seen[0]
        self.assertEqual(record["mask"], [], record)        # Git inherits no blocked signal and no handler
        self.assertEqual(record["dispositions"], {"SIGINT": "default_int_handler", "SIGTERM": "SIG_DFL",
                                                  "SIGHUP": "SIG_DFL", "SIGQUIT": "SIG_DFL"}, record)
        self.assertEqual(record["last"], "--version")
        build = Path(record["cwd"])
        self.assertTrue(build.name.startswith(".new-workspace-") and build.parent == self.out, build)
        git = str(self.fake / "git")
        self.assertEqual(calls, [[git, "--version"]])
        self.assertEqual(s.project_git().clean_init_problem_at(self.out / "ws" / ".git"), "")

    def test_the_script_turns_bytecode_off_before_anything_else(self):
        """Every start here carries -I -B; the script's own first statement keeps a start without them from
        writing bytecode too (the Python itself, before that statement, is out of its reach)."""
        tree = ast.parse((s.TEMPLATE / "new_workspace.py").read_text(encoding="utf-8"))
        body = [node for node in tree.body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))]
        self.assertIsInstance(body[0], ast.ImportFrom)  # from __future__ import annotations
        self.assertEqual(ast.unparse(body[1]), "import sys")
        self.assertEqual(ast.unparse(body[2]), "sys.dont_write_bytecode = True")

    def test_loading_the_git_module_writes_no_bytecode_into_the_source(self):
        self.assertEqual(self.run_fake("clean")[0], 0)
        self.assertEqual(sorted(str(p) for p in self.src.rglob("__pycache__")), [])

    def test_the_git_found_on_macos_is_never_the_shim(self):
        """Stated, not fixed: on Linux (CI) this compares with None and cannot fail."""
        module = self.module()
        pg = module.load_git(module.read_plan(self.src / s.SCRIPT_REL))
        found = module.find_git(pg)[0]
        self.assertNotEqual(os.path.realpath(found), "/usr/bin/git" if sys.platform == "darwin" else None)


class OutcomeTest(Base):
    """A build by the Git the rule finds, under a hostile HOME and environment (only `--version` meets them now)."""

    def test_the_workspace_is_a_clean_repository_with_no_commit(self):
        self.real_git()
        module = self.module()
        name = ".new-workspace-feedfacecafe0003"
        target = self.out / "ws"
        with mock.patch.object(module, "build_name", return_value=name):
            code, events = self.in_process(module, target)
        self.assertEqual(code, 0, events)
        git_dir = target / ".git"
        self.assertEqual(s.project_git().clean_init_problem_at(git_dir), "")
        self.assertEqual((git_dir / "HEAD").read_bytes(), b"ref: refs/heads/main\n")
        self.assertFalse(os.path.lexists(git_dir / "index"), "an index: something was added")
        self.assertEqual([p for p in (git_dir / "objects").rglob("*") if p.is_file()], [], "an object: something was stored")
        self.assertEqual(list((git_dir / "refs" / "heads").iterdir()), [], "a branch ref: a commit was made")
        config = (git_dir / "config").read_text()
        self.assertNotRegex(config, r"(?i)\[user\]|name\s*=|email\s*=")
        checked = 0
        for path in target.rglob("*"):
            if path.is_file() and not path.is_symlink():
                data = path.read_bytes()
                checked += 1
                with self.subTest(path=str(path.relative_to(target))):
                    self.assertNotIn(name.encode(), data)
                    self.assertNotIn(str(self.out / name).encode(), data)
        self.assertGreater(checked, 80)

    def test_a_hostile_home_and_environment_change_nothing(self):
        self.real_git()
        home = self.tmp / "home"
        template = self.tmp / "template"
        (template / "hooks").mkdir(parents=True)
        (template / "hooks" / "post-commit").write_text("#!/bin/sh\ntouch PLANTED\n")
        (template / "description").write_text("planted\n")
        marker = self.tmp / "fsmonitor-ran"
        monitor = self.tmp / "monitor.sh"
        monitor.write_text(f"#!/bin/sh\ntouch {marker}\n")
        os.chmod(monitor, 0o755)
        trace2 = self.tmp / "trace2-event"  # --version writes it when a global config names it: GIT_CONFIG_GLOBAL=/dev/null
        hostile = (f"[init]\n\ttemplateDir = {template}\n\tdefaultBranch = master\n"
                   f"[core]\n\thooksPath = {template / 'hooks'}\n\tfsmonitor = {monitor}\n"
                   f"[trace2]\n\teventTarget = {trace2}\n")
        (home / ".config" / "git").mkdir(parents=True)
        (home / ".gitconfig").write_text(hostile)
        (home / ".config" / "git" / "config").write_text(hostile)
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        trace = self.tmp / "git-trace.txt"
        env = s.env_with(HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home / ".config"), GIT_TRACE=str(trace),
                         GIT_DIR=str(elsewhere / ".git"), GIT_WORK_TREE=str(elsewhere), GIT_TEMPLATE_DIR=str(template),
                         GIT_CONFIG_GLOBAL=str(home / ".gitconfig"), GIT_CONFIG_PARAMETERS="'init.defaultbranch'='master'",
                         GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="init.templateDir", GIT_CONFIG_VALUE_0=str(template))
        code, events, stderr = s.run(self.src, str(self.out / "ws"), env=env)
        self.assertEqual(code, 0, stderr)
        git_dir = self.out / "ws" / ".git"
        self.assertEqual(s.project_git().clean_init_problem_at(git_dir), "")
        self.assertEqual((git_dir / "HEAD").read_bytes(), b"ref: refs/heads/main\n")
        self.assertFalse((git_dir / "hooks").exists())
        self.assertFalse((git_dir / "description").exists())
        self.assertEqual(os.listdir(elsewhere), [])
        self.assertFalse(marker.exists())
        self.assertFalse(trace.exists(), "a GIT_* variable reached Git")
        self.assertFalse(trace2.exists(), "Git read the global config (trace2.eventTarget)")


def git_tree(git_dir: Path) -> dict:
    """Every entry of a .git by relative path: its kind, its permission bits (not on Windows), and a file's bytes."""
    found = {".": (None, stat.S_IMODE(os.lstat(git_dir).st_mode) if os.name != "nt" else None, None)}
    for dirpath, dirnames, filenames in os.walk(git_dir):
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            info = os.lstat(path)
            kind = "link" if stat.S_ISLNK(info.st_mode) else "dir" if stat.S_ISDIR(info.st_mode) else "file"
            found[path.relative_to(git_dir).as_posix()] = (
                kind, stat.S_IMODE(info.st_mode) if os.name != "nt" else None,
                path.read_bytes() if kind == "file" else None)
    return found


HIDDEN = 0x2  # FILE_ATTRIBUTE_HIDDEN


def windows_attributes(git_dir: Path) -> dict:
    """Windows: each entry's file attributes, the .git folder's own at "."."""
    found = {".": os.lstat(git_dir).st_file_attributes}
    for dirpath, dirnames, filenames in os.walk(git_dir):
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            found[path.relative_to(git_dir).as_posix()] = os.lstat(path).st_file_attributes
    return found


class EmptyRepositoryTest(unittest.TestCase):
    """project_git's make_empty_repository against a real guarded init (init_command, run by the Git the rule finds)
    in a scratch folder: entry for entry and byte for byte, the permission bits too where they exist; then a real Git
    working in it. CI runs this class on every desktop row (Linux, macOS, Windows), where EMPTY_REPOSITORY_NEEDS_GIT=1
    makes a missing Git a failure, not a skip. Each run prints Git's version and both configs' bytes for the log. On
    Windows it also compares the hidden attribute of the two .git folders (Git for Windows hides its .git, and so does
    the writer there) and prints every entry's attributes on both sides, so a row shows any other difference. That
    part runs on Windows only (no row here can run it); elsewhere it is not reached."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="template-empty-repository-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pg = s.project_git()
        command, reason = self.pg.locate(self.tmp)
        if command is None:
            if os.environ.get("EMPTY_REPOSITORY_NEEDS_GIT") == "1":
                self.fail(f"no Git by project_git's rule ({reason}), and this run needs one")
            self.skipTest(f"no Git by project_git's rule ({reason})")
        self.git = command

    def version(self) -> str:
        sink = self.pg._Small()
        self.pg._run([*self.git, "--version"], self.tmp, self.pg.git_env(), time.monotonic() + self.pg.DEADLINE, sink,
                     "--version", lambda line: None)
        return sink.text()

    def test_it_is_what_a_real_guarded_init_writes(self):
        real = self.tmp / "real"
        real.mkdir()
        log = []
        self.pg._run(self.pg.init_command(self.git, real), real, self.pg.git_env(), time.monotonic() + self.pg.DEADLINE,
                     self.pg._Small(), "init", log.append)
        want = git_tree(real / ".git")
        sys.stderr.write(f"\n[{self.version()} on {sys.platform}: Git's guarded init wrote {sorted(want)}; config "
                         f"{want['config'][2]!r}]\n")
        forms = {"by path": self.tmp / "ours"}
        if self.pg.FD_SAFE:
            forms["through a descriptor"] = self.tmp / "ours-fd"
        for form, ours in forms.items():
            with self.subTest(form):
                ours.mkdir()
                if form == "by path":
                    problem = self.pg.make_empty_repository(ours)
                else:
                    fd = os.open(ours, self.pg.O_DIR)
                    try:
                        problem = self.pg.make_empty_repository(fd)
                    finally:
                        os.close(fd)
                self.assertEqual(problem, "")
                got = git_tree(ours / ".git")
                if got != want:
                    sys.stderr.write(f"\n[Python wrote {sorted(got)}; config {got.get('config', (None, None, None))[2]!r}]\n")
                self.assertEqual(sorted(got), sorted(want), "the entries differ")
                for rel in sorted(want):
                    self.assertEqual(got[rel], want[rel], rel)
                self.assertEqual(os.listdir(ours), [".git"])
                self.assertEqual(self.pg.clean_init_problem_at(ours / ".git"), "")
                if os.name == "nt":
                    theirs, mine = windows_attributes(real / ".git"), windows_attributes(ours / ".git")
                    sys.stderr.write(f"\n[{form}: Windows attributes, Git's {theirs}; Python's {mine}]\n")
                    self.assertEqual(mine["."] & HIDDEN, theirs["."] & HIDDEN, ".git's hidden attribute differs")
        self.assertEqual(self.pg.clean_init_problem_at(real / ".git"), "")

    def test_a_real_git_works_in_it(self):
        work = self.tmp / "work"
        work.mkdir()
        self.assertEqual(self.pg.make_empty_repository(work), "")
        (work / "a.txt").write_bytes(b"a\n")

        def run(*args: str) -> str:
            done = subprocess.run([*self.git, "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],
                                  cwd=work, env=self.pg.git_env(), capture_output=True, timeout=60)
            self.assertEqual(done.returncode, 0, f"git {args}: {done.stderr.decode(errors='replace')[:400]}")
            return done.stdout.decode()

        self.assertEqual(run("status", "--porcelain", "--branch", "--untracked-files=all"), "## No commits yet on main\n?? a.txt\n")
        run("add", "a.txt")
        run("commit", "-q", "-m", "first")
        self.assertEqual(run("log", "--format=%s %an <%ae>"), "first test <test@example.invalid>\n")
        self.assertEqual(run("status", "--porcelain", "--branch"), "## main\n")


if __name__ == "__main__":
    unittest.main()
