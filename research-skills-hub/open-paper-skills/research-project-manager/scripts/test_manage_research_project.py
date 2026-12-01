#!/usr/bin/env python3
"""Tests for manage_research_project on a throwaway repository fixture.

Run from this directory:  python -m unittest test_manage_research_project
"""

from __future__ import annotations

import atexit
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import manage_research_project as mrp
import project_git

TEMPLATE_MEMORY = """# Project Memory

> Project-local memory.

## Snapshot

- Project name:
- Started: YYYY-MM-DD — from idea: link the source OKF idea concept under [Ideas](../../ideas/)
- Goal (one sentence):
- Owner: human-led | agent-led | mixed
- Origin:
- Stage: scout | probe | develop | writing | paused | complete | archived
- Priority:
- Status:
- Evaluator status:
- Current question:
- Next action:

## Key Decisions

| Date | Decision | Why | Where reflected |
|---|---|---|---|

## Progress Log

-
"""

MEMORY = """# Research Memory (Global)

## Research Policy

| Policy | Value |
|---|---|
| `agent_led_research` | `off` |

## Active Projects

| Project | Path | Owner | Stage | Priority | Status | Evaluator | Next action |
|---|---|---|---|---|---|---|---|

## Key Decisions (cross-project)

| Date | Decision | Why |
|---|---|---|
"""

PROJECTS_INDEX = """# Projects

Active research projects and reusable project templates.

# Templates

* [AI Research Template](templates/index.md) - Reusable project templates.
"""

IDEA = """---
type: Idea
title: "Demo idea"
description: "An idea used by the tests."
status: draft
created: 2026-09-23
---

# One-liner

Demo.
"""

TEMPLATE_INDEX = """# AI Research Project Template

Template summary
wrapped over two lines.

## Start here

* [AGENTS.md](AGENTS.md) - Rules.
"""

TEMPLATE_AGENTS = """# Project Instructions

Based on the `ai_research_template` project template, last synced YYYY-MM-DD.
"""

REQUIRED = ["index.md", "AGENTS.md", "paper_skeleton.md", "log.md", "paper/main.tex",
            "paper/references.bib", "Code/README.md"]


def make_repo(base: Path) -> Path:
    root = base / "repo"
    template = root / "projects-folder" / "templates" / "ai_research_template"
    for rel in REQUIRED:
        target = template / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"# {rel}\n", encoding="utf-8")
    (template / "PROJECT_MEMORY.md").write_text(TEMPLATE_MEMORY, encoding="utf-8")
    (template / "index.md").write_text(TEMPLATE_INDEX, encoding="utf-8")
    (template / "AGENTS.md").write_text(TEMPLATE_AGENTS, encoding="utf-8")
    (root / "projects-folder" / "index.md").write_text(PROJECTS_INDEX, encoding="utf-8")
    (root / "memory").mkdir()
    (root / "memory" / "MEMORY.md").write_text(MEMORY, encoding="utf-8")
    (root / "ideas").mkdir()
    (root / "ideas" / "index.md").write_text("# Ideas\n", encoding="utf-8")
    (root / "ideas" / "demo.md").write_text(IDEA, encoding="utf-8")
    return root


def run(root: Path, *argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            args = mrp.build_parser().parse_args(["--repo", str(root), *argv])
            args.func(args)
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


USABLE_GIT, GIT_WHY = project_git.locate(Path(tempfile.gettempdir()).resolve())
needs_git = unittest.skipUnless(
    USABLE_GIT, f"needs a usable Git on PATH ({project_git.REASONS.get(GIT_WHY, GIT_WHY)})")
posix = unittest.skipIf(os.name == "nt", "a planted shell-script git is not made here")


# Every fixture of both test files lives under this one folder, removed when the process ends
# (at exit, so it goes whichever file runs, alone or with the other).
TEST_ROOT = Path(tempfile.mkdtemp(prefix="rpm-tests-")).resolve()
atexit.register(shutil.rmtree, TEST_ROOT, True)
FIXTURE_HOME = TEST_ROOT / "fixture-home"
FIXTURE_HOME.mkdir()
(FIXTURE_HOME / "empty.gitconfig").write_text("", encoding="utf-8")


def fixture_git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    """Git for building a fixture: identity on the command line, a throwaway HOME, no user or system config."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(HOME=str(FIXTURE_HOME), USERPROFILE=str(FIXTURE_HOME), XDG_CONFIG_HOME=str(FIXTURE_HOME / ".config"))
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(FIXTURE_HOME / "empty.gitconfig"))
    command = [USABLE_GIT[0], "-c", "user.name=test", "-c", "user.email=test@example.invalid",
               "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false", *args]
    done = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True)
    if done.returncode != 0:
        raise AssertionError(f"fixture git {args} failed: {done.stderr}")
    return done


def snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and not p.is_symlink() and ".git" not in p.relative_to(root).parts}


def fake_git(base: Path) -> list[str]:
    """A git that reports 2.50 and answers anything else with nothing; on any OS. The init runs no Git
    (project_git's make_empty_repository), so a failed init is staged by refusing that write (write_refused)."""
    script = base / "fake_git.py"
    script.write_text(
        "import sys\n"
        "if '--version' in sys.argv: print('git version 2.50.0')\n", encoding="utf-8")
    return [sys.executable, str(script)]


def write_refused():
    """The empty repository's write refused by the OS, which init_project answers with "failed"."""
    return mock.patch.object(project_git, "make_empty_repository", side_effect=PermissionError("refused by the test"))


def codes(root: Path, *argv: str) -> set[str]:
    contract = mrp.load_contract()
    return {f.code for f in mrp.validate_repo(root, contract)}


def errors(root: Path) -> set[str]:
    contract = mrp.load_contract()
    return {f.code for f in mrp.validate_repo(root, contract) if f.level == "error"}


class FixtureCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="rpm-test-", dir=TEST_ROOT))
        self.root = make_repo(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def new_demo(self) -> None:
        code, out, err = run(self.root, "new", "Demo", "--from-idea", "ideas/demo.md",
                             "--goal", "Test the manager.", "--stage", "probe", "--priority", "P1")
        self.assertEqual(code, 0, err)

    def memory(self) -> str:
        return (self.root / "memory" / "MEMORY.md").read_text(encoding="utf-8")

    def project_memory(self) -> Path:
        return self.root / "projects-folder" / "Demo" / "PROJECT_MEMORY.md"

    def hand_made(self, name: str = "Hand") -> Path:
        """A project folder made by hand from the template, with valid Snapshot values."""
        template = self.root / "projects-folder" / "templates" / "ai_research_template"
        folder = self.root / "projects-folder" / name
        shutil.copytree(template, folder)
        memory = folder / "PROJECT_MEMORY.md"
        text = memory.read_text(encoding="utf-8").replace("- Project name:", f"- Project name: {name}")
        text = text.replace("- Owner: human-led | agent-led | mixed", "- Owner: human-led")
        text = text.replace("- Stage: scout | probe | develop | writing | paused | complete | archived", "- Stage: probe")
        memory.write_text(text, encoding="utf-8")
        return folder


class NewTests(FixtureCase):
    def test_new_creates_fills_registers_and_promotes(self) -> None:
        self.new_demo()
        project_dir = self.root / "projects-folder" / "Demo"
        for rel in REQUIRED + ["PROJECT_MEMORY.md"]:
            self.assertTrue((project_dir / rel).is_file(), rel)
        text = self.project_memory().read_text(encoding="utf-8")
        self.assertIn("- Project name: Demo", text)
        self.assertIn("from idea: [Demo idea](../../ideas/demo.md)", text)
        self.assertIn("- Owner: human-led", text)
        self.assertIn("- Stage: probe", text)
        self.assertIn("- Priority: P1", text)
        self.assertIn("- Goal (one sentence): Test the manager.", text)
        self.assertIn("- Origin: promoted from idea Demo idea", text)
        self.assertIn("- Status:\n", text)               # left for the agent
        self.assertIn("| Demo | `projects-folder/Demo/` | human-led | probe | P1 |  |  |  |", self.memory())
        index = (self.root / "projects-folder" / "index.md").read_text(encoding="utf-8")
        self.assertIn("* [Demo](Demo/index.md) - Test the manager.", index)
        self.assertLess(index.index("* [Demo]"), index.index("# Templates"))
        idea = (self.root / "ideas" / "demo.md").read_text(encoding="utf-8")
        self.assertIn("status: promoted", idea)
        self.assertIn("project: ../projects-folder/Demo/", idea)
        self.assertEqual(errors(self.root), set())
        self.assertIn("snapshot_empty", codes(self.root))     # warnings only

    def test_new_sets_index_title_and_stamps_template_line(self) -> None:
        self.new_demo()
        project_dir = self.root / "projects-folder" / "Demo"
        index = (project_dir / "index.md").read_text(encoding="utf-8")
        self.assertTrue(index.startswith("# Demo\n\nTest the manager.\n\n## Start here\n"), index)
        agents = (project_dir / "AGENTS.md").read_text(encoding="utf-8")
        today = mrp.dt.date.today().isoformat()
        self.assertIn(f"Based on the `ai_research_template` project template, last synced {today}.", agents)
        self.assertNotIn("index_title_is_template", codes(self.root))
        self.assertNotIn("template_sync_missing", codes(self.root))
        code, _, err = run(self.root, "new", "Plain")      # no --goal: the summary stays
        self.assertEqual(code, 0, err)
        plain = (self.root / "projects-folder" / "Plain" / "index.md").read_text(encoding="utf-8")
        self.assertTrue(plain.startswith("# Plain\n\nTemplate summary\nwrapped over two lines.\n"), plain)

    def test_new_copies_the_template_gitignore(self) -> None:
        # A project that becomes its own repository keeps the template's ignore rules.
        template = self.root / "projects-folder" / "templates" / "ai_research_template"
        (template / ".gitignore").write_text("*.log\n.env\n.venv/\n__pycache__/\n.DS_Store\n", encoding="utf-8")
        self.new_demo()
        copied = self.root / "projects-folder" / "Demo" / ".gitignore"
        self.assertTrue(copied.is_file())
        self.assertEqual(copied.read_bytes(), (template / ".gitignore").read_bytes())
        self.assertEqual(errors(self.root), set())

    def test_new_dry_run_writes_nothing(self) -> None:
        before = {p: p.read_text(encoding="utf-8") for p in self.root.rglob("*.md")}
        code, out, _ = run(self.root, "new", "Demo", "--from-idea", "ideas/demo.md", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("dry run", out)
        self.assertFalse((self.root / "projects-folder" / "Demo").exists())
        after = {p: p.read_text(encoding="utf-8") for p in self.root.rglob("*.md")}
        self.assertEqual(before, after)

    def test_new_rejects_bad_inputs(self) -> None:
        self.new_demo()
        cases = [
            (["new", "Demo"], "already exists"),
            (["new", "bad name"], "must match"),
            (["new", "templates"], "must match"),
            (["new", "Other", "--template", "nope"], "unknown template"),
            (["new", "Other", "--stage", "flying"], "--stage must be one of"),
            (["new", "Other", "--owner", "robot"], "--owner must be one of"),
            (["new", "Other", "--from-idea", "ideas/index.md"], "not an idea concept"),
            (["new", "Other", "--from-idea", "ideas/demo.md"], "already promoted"),
        ]
        for argv, expected in cases:
            code, _, err = run(self.root, *argv)
            self.assertEqual(code, 1, argv)
            self.assertIn(expected, err, argv)
            self.assertFalse((self.root / "projects-folder" / "Other").exists(), argv)


class NewGitTests(FixtureCase):
    """`new` makes the project its own repository and writes its ignore line first."""

    LINE = b"/projects-folder/Demo/\n"

    def gitignore(self) -> Path:
        return self.root / ".gitignore"

    def project(self) -> Path:
        return self.root / "projects-folder" / "Demo"

    def assert_own_repository(self) -> None:
        git_dir = self.project() / ".git"
        self.assertEqual(project_git.entry_kind(git_dir), "folder")
        self.assertEqual((git_dir / "HEAD").read_text(encoding="utf-8"), "ref: refs/heads/main\n")
        self.assertEqual(list((git_dir / "refs" / "heads").iterdir()), [], "no commit")

    def without_git(self):
        empty = self.tmp / "empty-path"
        empty.mkdir(exist_ok=True)
        return mock.patch.dict(os.environ, {"PATH": str(empty)})

    @needs_git
    def test_new_gives_the_project_a_repository_and_the_workspace_its_line(self) -> None:
        fixture_git(self.root, "init", "-q", "--template=", ".")
        self.gitignore().write_bytes(b"*.log\n")
        fixture_git(self.root, "add", "-A")
        fixture_git(self.root, "commit", "-qm", "workspace")
        code, out, err = run(self.root, "new", "Demo", "--from-idea", "ideas/demo.md")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.gitignore().read_bytes(), b"*.log\n" + self.LINE)
        self.assert_own_repository()
        self.assertIn("  - add the line /projects-folder/Demo/ to .gitignore", out)
        self.assertIn("  - git init projects-folder/Demo/ (branch main, no commit)", out)
        # The workspace sees only the files `new` edits, never the project's, and `git add -A` succeeds.
        status = fixture_git(self.root, "status", "--porcelain", "--untracked-files=all").stdout
        self.assertNotIn("projects-folder/Demo", status)
        self.assertEqual(sorted(line[3:] for line in status.splitlines()),
                         [".gitignore", "ideas/demo.md", "memory/MEMORY.md", "projects-folder/index.md"])
        fixture_git(self.root, "add", "-A")
        self.assertEqual(errors(self.root), set())

    @needs_git
    def test_a_workspace_without_git_gets_no_line(self) -> None:
        self.new_demo()
        self.assertFalse(self.gitignore().exists())
        self.assert_own_repository()

    @needs_git
    def test_a_workspace_git_file_still_gets_the_line(self) -> None:
        # A linked worktree's .git is a file; writing the line needs no Git.
        (self.root / ".git").write_text("gitdir: /nonexistent/worktrees/x\n", encoding="utf-8")
        self.new_demo()
        self.assertEqual(self.gitignore().read_bytes(), self.LINE)
        self.assert_own_repository()

    @needs_git
    def test_a_missing_gitignore_is_created_with_the_one_line(self) -> None:
        (self.root / ".git").mkdir()
        code, out, err = run(self.root, "new", "Demo")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.gitignore().read_bytes(), self.LINE)
        self.assertIn("create .gitignore at the workspace root with the one line /projects-folder/Demo/", out)

    def test_the_line_is_added_once_and_every_other_byte_stays(self) -> None:
        line = "/projects-folder/Demo/"
        cases = [
            (b"", b"/projects-folder/Demo/\n"),
            (b"*.log", b"*.log\n/projects-folder/Demo/\n"),                          # no final newline
            (b"*.log\n\n# end\n", b"*.log\n\n# end\n/projects-folder/Demo/\n"),
            (b"a\r\nb\r\n", b"a\r\nb\r\n/projects-folder/Demo/\r\n"),                 # CRLF kept
            (b"a\n/projects-folder/Demo/\nb", b"a\n/projects-folder/Demo/\nb"),       # identical line left
            (b"a\r\n/projects-folder/Demo/\r\n", b"a\r\n/projects-folder/Demo/\r\n"),
            (b"/projects-folder/Demo", b"/projects-folder/Demo\n/projects-folder/Demo/\n"),  # not identical
        ]
        for before, after in cases:
            with self.subTest(before=before):
                self.gitignore().write_bytes(before)
                edit = mrp.add_ignore_line(self.root, line)
                self.assertEqual(self.gitignore().read_bytes(), after)
                self.assertEqual(edit is None, before == after)
                self.assertIsNone(mrp.add_ignore_line(self.root, line))       # once
                self.assertEqual(self.gitignore().read_bytes(), after)
                if edit is not None:
                    mrp.take_back_ignore_line(self.root, edit)
                    self.assertEqual(self.gitignore().read_bytes(), before)  # the exact bytes from before
        self.gitignore().unlink()
        edit = mrp.add_ignore_line(self.root, line)
        self.assertTrue(edit.created)
        mrp.take_back_ignore_line(self.root, edit)
        self.assertFalse(self.gitignore().exists())

    @needs_git
    def test_a_linked_gitignore_is_refused_before_anything_is_written(self) -> None:
        (self.root / ".git").mkdir()
        target = self.tmp / "elsewhere.gitignore"
        target.write_bytes(b"*.log\n")
        try:
            os.symlink(target, self.gitignore())
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"this OS or account cannot make a link: {exc}")
        before = snapshot(self.root)
        code, _, err = run(self.root, "new", "Demo")
        self.assertEqual(code, 1)
        self.assertIn(mrp.GITIGNORE_REFUSED, err)
        self.assertEqual(target.read_bytes(), b"*.log\n")
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(self.project().exists())
        with self.assertRaises(SystemExit):        # nor through the helper
            with contextlib.redirect_stderr(io.StringIO()):
                mrp.add_ignore_line(self.root, "/projects-folder/Demo/")
        self.assertEqual(target.read_bytes(), b"*.log\n")

    def test_a_template_git_folder_or_file_is_never_copied(self) -> None:
        template = self.root / "projects-folder" / "templates" / "ai_research_template"
        for kind in ("folder", "file"):
            with self.subTest(kind):
                name = f"From{kind.title()}"
                if kind == "folder":
                    (template / ".git").mkdir()
                    (template / ".git" / "template-marker").write_text("x", encoding="utf-8")
                else:
                    shutil.rmtree(template / ".git")
                    (template / ".git").write_text("gitdir: /nonexistent\n", encoding="utf-8")
                code, _, err = run(self.root, "new", name)
                self.assertEqual(code, 0, err)
                copied = self.root / "projects-folder" / name / ".git"
                self.assertNotEqual(project_git.entry_kind(copied), "other", "the template's .git file was copied")
                self.assertFalse((copied / "template-marker").exists(), "the template's .git folder was copied")

    def test_without_git_new_creates_and_registers_and_says_so(self) -> None:
        (self.root / ".git").mkdir()
        with self.without_git():
            code, out, err = run(self.root, "new", "Demo", "--from-idea", "ideas/demo.md")
        self.assertEqual(code, 0, err)
        self.assertTrue((self.project() / "PROJECT_MEMORY.md").is_file())
        self.assertIn("| Demo | `projects-folder/Demo/` |", self.memory())
        self.assertFalse(self.gitignore().exists())
        self.assertFalse(os.path.lexists(self.project() / ".git"))
        note = mrp.NO_REPOSITORY.format(rel="projects-folder/Demo/", name="Demo",
                                        why=project_git.REASONS["git-not-found"])
        self.assertEqual([line for line in out.splitlines() if line.startswith("note:")], [note])
        self.assertEqual(errors(self.root), set())

    @posix
    def test_a_git_older_than_the_floor_is_no_git(self) -> None:
        bin_dir = self.tmp / "old-git"
        bin_dir.mkdir()
        (bin_dir / "git").write_text("#!/bin/sh\necho 'git version 2.39.5'\n", encoding="utf-8")
        (bin_dir / "git").chmod(0o755)
        with mock.patch.dict(os.environ, {"PATH": str(bin_dir)}):
            code, out, err = run(self.root, "new", "Demo")
        self.assertEqual(code, 0, err)
        self.assertIn(project_git.REASONS["git-too-old"], out)
        self.assertFalse(os.path.lexists(self.project() / ".git"))

    def test_dry_run_prints_the_two_steps_and_writes_nothing(self) -> None:
        (self.root / ".git").mkdir()
        self.gitignore().write_bytes(b"*.log\n")
        before = snapshot(self.root)
        code, out, err = run(self.root, "new", "Demo", "--dry-run")
        self.assertEqual(code, 0, err)
        if USABLE_GIT:
            self.assertIn("  - add the line /projects-folder/Demo/ to .gitignore", out)
            self.assertIn("  - git init projects-folder/Demo/ (branch main, no commit)", out)
        with self.without_git():
            code, out, err = run(self.root, "new", "Demo", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("  - no .gitignore line: the project gets no repository of its own", out)
        self.assertIn(f"  - no git init: {project_git.REASONS['git-not-found']}", out)
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(self.project().exists())
        self.assertEqual(sorted(p.name for p in (self.root / ".git").iterdir()), [])

    def test_a_failed_init_takes_the_line_back(self) -> None:
        (self.root / ".git").mkdir()
        for before in (b"*.log\n", None):
            with self.subTest(gitignore=before):
                if before is None:
                    self.gitignore().unlink()
                else:
                    self.gitignore().write_bytes(before)
                name = "Kept" if before else "Created"
                with mock.patch.object(project_git, "locate", return_value=(fake_git(self.tmp), "")), write_refused():
                    code, out, err = run(self.root, "new", name)
                self.assertEqual(code, 1)
                self.assertIn(f"error: git init in projects-folder/{name}/ failed: Git failed. "
                              f"The .gitignore line was taken back. The project has no Git repository of its own; "
                              f'run "adopt {name}" to try again.', err)
                self.assertEqual(self.gitignore().read_bytes() if before else self.gitignore().exists(),
                                 before if before else False)
                self.assertFalse(os.path.lexists(self.root / "projects-folder" / name / ".git"))
                self.assertIn(f"created projects-folder/{name}/", out)   # the project stays, registered


class AdoptTests(FixtureCase):
    """`adopt <Name>`: an existing project folder gets its row, bullet, line, and repository."""

    def gitignore(self) -> Path:
        return self.root / ".gitignore"

    def without_git(self):
        empty = self.tmp / "empty-path"
        empty.mkdir(exist_ok=True)
        return mock.patch.dict(os.environ, {"PATH": str(empty)})

    def assert_registered(self, name: str = "Hand") -> None:
        self.assertIn(f"| {name} | `projects-folder/{name}/` |", self.memory())
        index = (self.root / "projects-folder" / "index.md").read_text(encoding="utf-8")
        self.assertEqual(index.count(f"]({name}/index.md)"), 1)
        self.assertEqual(errors(self.root), set())

    def assert_own_repository(self, folder: Path) -> None:
        self.assertEqual(project_git.entry_kind(folder / ".git"), "folder")
        self.assertEqual((folder / ".git" / "HEAD").read_text(encoding="utf-8"), "ref: refs/heads/main\n")
        self.assertEqual(list((folder / ".git" / "refs" / "heads").iterdir()), [], "no commit")

    @needs_git
    def test_a_workspace_without_git_needs_no_read(self) -> None:
        folder = self.hand_made()
        code, out, err = run(self.root, "adopt", "Hand")
        self.assertEqual(code, 0, err)
        self.assert_own_repository(folder)
        self.assert_registered()
        self.assertFalse(self.gitignore().exists())
        self.assertIn("  - no .gitignore line: the workspace root has no .git", out)

    @needs_git
    def test_a_workspace_repository_that_tracks_nothing_there(self) -> None:
        fixture_git(self.root, "init", "-q", "--template=", ".")
        fixture_git(self.root, "add", "-A")
        fixture_git(self.root, "commit", "-qm", "workspace")
        folder = self.hand_made()                     # made after the commit: untracked
        code, out, err = run(self.root, "adopt", "Hand")
        self.assertEqual(code, 0, err)
        self.assert_own_repository(folder)
        self.assert_registered()
        self.assertEqual(self.gitignore().read_bytes(), b"/projects-folder/Hand/\n")
        self.assertIn("create .gitignore at the workspace root with the one line /projects-folder/Hand/", out)
        status = fixture_git(self.root, "status", "--porcelain", "--untracked-files=all").stdout
        self.assertNotIn("projects-folder/Hand", status)
        fixture_git(self.root, "add", "-A")

    @needs_git
    def test_files_the_workspace_tracks_there_refuse_adopt(self) -> None:
        fixture_git(self.root, "init", "-q", "--template=", ".")
        folder = self.hand_made()
        fixture_git(self.root, "add", "-A")
        fixture_git(self.root, "commit", "-qm", "workspace")    # the folder is tracked: 15 files or so
        count = len(fixture_git(self.root, "ls-files", "projects-folder/Hand").stdout.splitlines())
        before = snapshot(self.root)
        code, _, err = run(self.root, "adopt", "Hand")
        self.assertEqual(code, 1)
        text = mrp.WORKSPACE_TRACKS.format(count=count, rel="projects-folder/Hand/", path="projects-folder/Hand")
        self.assertIn(f"error: {text}", err)
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(os.path.lexists(folder / ".git"))

    def test_a_workspace_git_that_cannot_be_read_refuses_adopt(self) -> None:
        folder = self.hand_made()
        (self.root / ".git").write_text("gitdir: /nonexistent/worktrees/x\n", encoding="utf-8")
        before = snapshot(self.root)
        code, _, err = run(self.root, "adopt", "Hand")
        self.assertEqual(code, 1)
        self.assertIn(mrp.WORKSPACE_GIT_FILE_OR_LINK.format(rel="projects-folder/Hand/"), err)
        (self.root / ".git").unlink()
        (self.root / ".git").mkdir()
        with self.without_git():
            code, _, err = run(self.root, "adopt", "Hand")
        self.assertEqual(code, 1)
        self.assertIn(mrp.WORKSPACE_NO_GIT.format(why=project_git.REASONS["git-not-found"], rel="projects-folder/Hand/"), err)
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(os.path.lexists(folder / ".git"))

    def test_a_project_with_its_own_git_folder_is_only_registered(self) -> None:
        # Round 2 (F5): a .git counts only with Git's shape, so this one now also has objects/ and refs/.
        folder = self.hand_made()
        for sub in ("objects", "refs"):
            (folder / ".git" / sub).mkdir(parents=True)
        (folder / ".git" / "HEAD").write_text("ref: refs/heads/trunk\n", encoding="utf-8")
        inside = sorted(p.as_posix() for p in (folder / ".git").rglob("*"))
        for with_git in (False, True):
            if with_git and not USABLE_GIT:
                continue
            with self.subTest(with_git=with_git):
                patch = contextlib.nullcontext() if with_git else self.without_git()
                with patch:
                    code, out, err = run(self.root, "adopt", "Hand")
                self.assertEqual(code, 0, err)
                self.assertIn("  - projects-folder/Hand/.git is a folder of its own: register only, "
                              "no Git command runs in it", out)
                self.assertNotIn("note:", out)
                self.assertEqual(sorted(p.as_posix() for p in (folder / ".git").rglob("*")), inside)
                self.assertEqual((folder / ".git" / "HEAD").read_text(encoding="utf-8"), "ref: refs/heads/trunk\n")
                self.assert_registered()

    def test_no_git_and_no_git_folder_registers_and_says_so(self) -> None:
        # The choice for the case the brief left open: as `new` without Git.
        folder = self.hand_made()
        with self.without_git():
            code, out, err = run(self.root, "adopt", "Hand")
        self.assertEqual(code, 0, err)
        self.assert_registered()
        self.assertFalse(os.path.lexists(folder / ".git"))
        note = mrp.NO_REPOSITORY.format(rel="projects-folder/Hand/", name="Hand", why=project_git.REASONS["git-not-found"])
        self.assertIn(note, out.splitlines())
        if USABLE_GIT:                               # a later run with Git converges
            code, out, err = run(self.root, "adopt", "Hand")
            self.assertEqual(code, 0, err)
            self.assert_own_repository(folder)
            self.assertIn("  - portfolio row: unchanged", out)
            self.assertIn("  - index bullet: present in projects-folder/index.md", out)
            self.assert_registered()

    def test_what_adopt_refuses(self) -> None:
        cases = [("Missing", "projects-folder/Missing/ is not an entry of projects-folder/ as the file system lists it")]
        (self.root / "projects-folder" / "Bare").mkdir()
        cases.append(("Bare", "projects-folder/Bare/ is not a project (no PROJECT_MEMORY.md)"))
        self.hand_made("WithFile")
        (self.root / "projects-folder" / "WithFile" / ".git").write_text("gitdir: /nonexistent\n", encoding="utf-8")
        cases.append(("WithFile", mrp.ADOPT_GIT_FILE_OR_LINK.format(rel="projects-folder/WithFile/")))
        cases.append(("templates", "must match"))
        try:
            target = self.tmp / "outside"
            shutil.copytree(self.root / "projects-folder" / "templates" / "ai_research_template", target)
            os.symlink(target, self.root / "projects-folder" / "Linked", target_is_directory=True)
            self.hand_made("WithLink")
            os.symlink(self.tmp, self.root / "projects-folder" / "WithLink" / ".git", target_is_directory=True)
            cases.append(("Linked", mrp.ADOPT_NOT_FOLDER.format(rel="projects-folder/Linked/", projects="projects-folder")))
            cases.append(("WithLink", mrp.ADOPT_GIT_FILE_OR_LINK.format(rel="projects-folder/WithLink/")))
        except (OSError, NotImplementedError):
            pass                                     # no links on this OS or account
        before = snapshot(self.root)
        for name, expected in cases:
            with self.subTest(name):
                code, _, err = run(self.root, "adopt", name)
                self.assertEqual(code, 1)
                self.assertIn(expected, err)
        self.assertEqual(snapshot(self.root), before)

    @needs_git
    def test_a_folder_replaced_after_adopts_checks_is_not_inited(self) -> None:
        # adopt passes the identity it checked: another folder under the name by the time of the init is refused.
        folder = self.hand_made()
        real_plan = mrp.plan_repository

        def plan_then_replace(*args, **kwargs):
            plan = real_plan(*args, **kwargs)
            os.rename(folder, folder.with_name("Hand.checked"))
            shutil.copytree(folder.with_name("Hand.checked"), folder)   # the same files, another folder
            return plan

        with mock.patch.object(mrp, "plan_repository", plan_then_replace):
            code, _, err = run(self.root, "adopt", "Hand")
        self.assertEqual(code, 1)
        self.assertIn(project_git.REASONS["moved"], err)
        self.assertFalse(os.path.lexists(folder / ".git"))

    @needs_git
    def test_a_second_run_changes_nothing(self) -> None:
        fixture_git(self.root, "init", "-q", "--template=", ".")
        self.hand_made()
        code, _, err = run(self.root, "adopt", "Hand")
        self.assertEqual(code, 0, err)
        before = snapshot(self.root)
        code, out, err = run(self.root, "adopt", "Hand")
        self.assertEqual(code, 0, err)
        self.assertEqual(snapshot(self.root), before)
        for step in ("leave .gitignore: it already has the line /projects-folder/Hand/",
                     "projects-folder/Hand/.git is a folder of its own: register only, no Git command runs in it",
                     "portfolio row: unchanged", "index bullet: present in projects-folder/index.md"):
            self.assertIn(f"  - {step}", out)

    def test_a_memory_file_gone_between_check_and_read_is_a_fixed_text(self) -> None:
        # Found by the reviewer's swap race through the CLI: a traceback, not a refusal.
        self.hand_made()
        real = mrp.read_lines

        def vanishing(path):
            if path.name == "PROJECT_MEMORY.md" and path.parent.name == "Hand":
                raise FileNotFoundError(path)
            return real(path)

        with mock.patch.object(mrp, "read_lines", vanishing):
            code, _, err = run(self.root, "adopt", "Hand")
        self.assertEqual(code, 1)
        self.assertIn("error: projects-folder/Hand/ is not a project (no PROJECT_MEMORY.md)", err)

    def test_dry_run_writes_nothing(self) -> None:
        folder = self.hand_made()
        before = snapshot(self.root)
        code, out, err = run(self.root, "adopt", "Hand", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("dry run; would:", out)
        self.assertIn("  - portfolio row: added", out)
        self.assertIn("  - index bullet: added in projects-folder/index.md", out)
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(os.path.lexists(folder / ".git"))

    def test_a_failed_init_leaves_nothing_behind(self) -> None:
        folder = self.hand_made()
        (self.root / ".git").mkdir()
        before = snapshot(self.root)
        with mock.patch.object(project_git, "locate", return_value=(fake_git(self.tmp), "")), \
                mock.patch.object(project_git, "tracked_count", return_value=(0, "")), write_refused():
            code, _, err = run(self.root, "adopt", "Hand")
        self.assertEqual(code, 1)
        self.assertIn("git init in projects-folder/Hand/ failed: Git failed. The .gitignore line was taken back.", err)
        self.assertEqual(snapshot(self.root), before)  # no line, no row, no bullet
        self.assertFalse(self.gitignore().exists())
        self.assertFalse(os.path.lexists(folder / ".git"))


class InitOutcomeTests(FixtureCase):
    """What `new` and `adopt` do with each outcome of the init (review part A, the manager's side)."""

    def setUp(self) -> None:
        super().setUp()
        (self.root / ".git").mkdir()
        self.gitignore = self.root / ".gitignore"
        self.gitignore.write_bytes(b"*.log\n")

    def git_found(self):
        return mock.patch.object(project_git, "locate", return_value=(fake_git(self.tmp), ""))

    def test_an_interrupt_during_the_init_takes_the_line_back_and_propagates(self) -> None:
        for argv in (["new", "Demo"], ["adopt", "Hand"]):
            with self.subTest(argv[0]):
                if argv[0] == "adopt":
                    self.hand_made()
                with self.git_found(), mock.patch.object(project_git, "init_project", side_effect=KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        run(self.root, *argv)
                self.assertEqual(self.gitignore.read_bytes(), b"*.log\n")

    def test_a_git_left_in_the_folder_is_said_and_not_denied(self) -> None:
        with self.git_found(), mock.patch.object(project_git, "init_project", return_value="replaced"):
            code, _, err = run(self.root, "new", "Demo")
        self.assertEqual(code, 1)
        self.assertIn("A .git is still in the project folder, or where it was moved to: check it by hand", err)
        self.assertNotIn("has no Git repository of its own", err)
        self.assertEqual(self.gitignore.read_bytes(), b"*.log\n")

    def test_no_private_folder_is_the_no_repository_note(self) -> None:
        note = mrp.NO_REPOSITORY_HERE.format(rel="projects-folder/Demo/", name="Demo",
                                             why=project_git.REASONS["no-private-folder"], undo="")
        with self.git_found(), mock.patch.object(project_git, "private_base", return_value=None):
            code, out, err = run(self.root, "new", "Demo", "--dry-run")
            self.assertEqual(code, 0, err)
            self.assertIn(f"  - no git init: {project_git.REASONS['no-private-folder']}", out)
            self.assertIn("  - no .gitignore line: the project gets no repository of its own", out)
            code, out, err = run(self.root, "new", "Demo")
        self.assertEqual(code, 0, err)
        self.assertEqual([line for line in out.splitlines() if line.startswith("note:")], [note])
        self.assertEqual(self.gitignore.read_bytes(), b"*.log\n")
        # Decided at run time instead (the folder could not be made after the plan): the line is taken back,
        # and the note says so (D3).
        with self.git_found(), mock.patch.object(project_git, "init_project", return_value="no-private-folder"):
            code, out, err = run(self.root, "new", "Other")
        self.assertEqual(code, 0, err)
        self.assertIn(mrp.NO_REPOSITORY_HERE.format(rel="projects-folder/Other/", name="Other",
                                                    why=project_git.REASONS["no-private-folder"],
                                                    undo=mrp.LINE_TAKEN_BACK), out)
        self.assertEqual(self.gitignore.read_bytes(), b"*.log\n")

        def edited_then_none(*args, **kwargs):   # the line stays when .gitignore changed after it
            with self.gitignore.open("ab") as handle:
                handle.write(b"x\n")
            return "no-private-folder"

        with self.git_found(), mock.patch.object(project_git, "init_project", edited_then_none):
            code, out, err = run(self.root, "new", "Third")
        self.assertEqual(code, 0, err)
        self.assertIn(f"{project_git.REASONS['no-private-folder']}. {mrp.LINE_STAYS}Run", out)

    @unittest.skipIf(os.name == "nt", "the folder is made unwritable with POSIX modes")
    def test_the_note_says_what_the_user_can_fix(self) -> None:
        # The workspace's parent made read-only, as a sandboxed root agent sees it: the plan and the note say
        # that folder is the cause and where to run adopt from, as fixed texts with no path in them.
        git_found = self.git_found()                    # its fake is written before the folder is made read-only
        os.chmod(self.tmp, 0o555)
        self.addCleanup(os.chmod, self.tmp, 0o755)
        if os.access(self.tmp, os.W_OK):
            self.skipTest("this account writes a folder made read-only (root?)")
        why = "the folder that holds the workspace is not writable from here, or is on another file system"
        with git_found:
            code, out, err = run(self.root, "new", "Demo", "--dry-run")
            self.assertEqual(code, 0, err)
            self.assertIn(f"  - no git init: {why}\n", out)
            code, out, err = run(self.root, "new", "Demo")
        self.assertEqual(code, 0, err)
        self.assertEqual([line for line in out.splitlines() if line.startswith("note:")],
                         [f"note: projects-folder/Demo/ has no Git repository of its own: {why}. "
                          'Run "adopt Demo" from a shell that can write that folder.'])
        self.assertNotIn(str(self.tmp), out + err)
        self.assertEqual(self.gitignore.read_bytes(), b"*.log\n")
        self.assertFalse(os.path.lexists(self.root / "projects-folder" / "Demo" / ".git"))


class ValidateTests(FixtureCase):
    def setUp(self) -> None:
        super().setUp()
        self.new_demo()

    def test_unregistered_project_is_an_error_and_sync_repairs_it(self) -> None:
        memory = self.memory().replace(
            "| Demo | `projects-folder/Demo/` | human-led | probe | P1 |  |  |  |\n", "")
        (self.root / "memory" / "MEMORY.md").write_text(memory, encoding="utf-8")
        self.assertIn("unregistered", errors(self.root))
        code, out, _ = run(self.root, "sync")
        self.assertEqual(code, 0)
        self.assertIn("Demo: added", out)
        self.assertNotIn("unregistered", errors(self.root))

    def test_phantom_row_is_an_error_and_sync_keeps_it(self) -> None:
        memory = self.memory().replace(
            "|---|---|---|---|---|---|---|---|\n",
            "|---|---|---|---|---|---|---|---|\n| Ghost | `projects-folder/Ghost/` | mixed | probe | P2 | x | y | z |\n")
        (self.root / "memory" / "MEMORY.md").write_text(memory, encoding="utf-8")
        self.assertIn("phantom_row", errors(self.root))
        run(self.root, "sync")
        self.assertIn("| Ghost |", self.memory())
        self.assertIn("phantom_row", errors(self.root))

    def test_stage_outside_vocabulary_is_an_error(self) -> None:
        path = self.project_memory()
        path.write_text(path.read_text(encoding="utf-8").replace("- Stage: probe", "- Stage: smoke-test"), encoding="utf-8")
        run(self.root, "sync")
        self.assertIn("stage_vocabulary", errors(self.root))

    def test_missing_label_is_an_error(self) -> None:
        path = self.project_memory()
        path.write_text(path.read_text(encoding="utf-8").replace("- Evaluator status:\n", ""), encoding="utf-8")
        run(self.root, "sync")
        self.assertIn("snapshot_missing_label", errors(self.root))

    def test_row_drift_is_an_error_and_sync_repairs_it(self) -> None:
        memory = self.memory().replace("| human-led | probe | P1 |", "| human-led | develop | P1 |")
        (self.root / "memory" / "MEMORY.md").write_text(memory, encoding="utf-8")
        self.assertIn("row_drift", errors(self.root))
        code, out, _ = run(self.root, "sync")
        self.assertEqual(code, 0)
        self.assertIn("Demo: updated: Stage", out)
        self.assertNotIn("row_drift", errors(self.root))

    def test_hand_edited_snapshot_is_projected_by_sync(self) -> None:
        path = self.project_memory()
        path.write_text(path.read_text(encoding="utf-8").replace(
            "- Next action:", "- Next action: run the first\n  baseline round"), encoding="utf-8")
        self.assertIn("row_drift", errors(self.root))
        run(self.root, "sync")
        self.assertIn("| run the first baseline round |", self.memory())
        self.assertNotIn("row_drift", errors(self.root))

    def test_broken_idea_backlink_is_an_error(self) -> None:
        idea = self.root / "ideas" / "demo.md"
        idea.write_text(idea.read_text(encoding="utf-8").replace("status: promoted", "status: draft"), encoding="utf-8")
        self.assertIn("idea_not_promoted", errors(self.root))
        idea.write_text(idea.read_text(encoding="utf-8")
                        .replace("status: draft", "status: promoted")
                        .replace("project: ../projects-folder/Demo/", "project: ../projects-folder/Elsewhere/"),
                        encoding="utf-8")
        found = errors(self.root)
        self.assertIn("idea_backlink", found)
        self.assertIn("promoted_idea_without_project", found)

    def test_stray_directory_and_missing_file_are_errors(self) -> None:
        (self.root / "projects-folder" / "Stray").mkdir()
        (self.root / "projects-folder" / "Demo" / "log.md").unlink()
        found = errors(self.root)
        self.assertIn("stray_directory", found)
        self.assertIn("missing_required_file", found)

    def test_contract_and_template_must_agree(self) -> None:
        (self.root / "projects-folder" / "templates" / "ai_research_template" / "log.md").unlink()
        self.assertIn("template_lacks_required_file", errors(self.root))

    def test_missing_index_bullet_is_a_warning(self) -> None:
        index = self.root / "projects-folder" / "index.md"
        index.write_text(PROJECTS_INDEX, encoding="utf-8")
        contract = mrp.load_contract()
        findings = {f.code: f.level for f in mrp.validate_repo(self.root, contract)}
        self.assertEqual(findings.get("index_bullet_missing"), "warning")

    def test_template_title_and_undated_template_line_are_warnings(self) -> None:
        project_dir = self.root / "projects-folder" / "Demo"
        (project_dir / "index.md").write_text(TEMPLATE_INDEX, encoding="utf-8")
        (project_dir / "AGENTS.md").write_text(TEMPLATE_AGENTS, encoding="utf-8")
        contract = mrp.load_contract()
        findings = {f.code: f.level for f in mrp.validate_repo(self.root, contract)}
        self.assertEqual(findings.get("index_title_is_template"), "warning")
        self.assertEqual(findings.get("template_sync_missing"), "warning")

    def test_portfolio_header_mismatch_is_an_error(self) -> None:
        memory = self.memory().replace("| Evaluator | Next action |", "| Evaluator | Next step |")
        (self.root / "memory" / "MEMORY.md").write_text(memory, encoding="utf-8")
        self.assertIn("portfolio_table", errors(self.root))
        code, _, err = run(self.root, "sync")
        self.assertEqual(code, 1)
        self.assertIn("contract expects", err)

    def test_validate_exit_codes_and_json(self) -> None:
        code, out, _ = run(self.root, "validate", "--json")
        self.assertEqual(code, 0)
        self.assertIn('"ok": true', out)
        (self.root / "projects-folder" / "Stray").mkdir()
        code, out, _ = run(self.root, "validate")
        self.assertEqual(code, 1)
        self.assertIn("stray_directory", out)


FIFO_PROBE = r'''
import os, stat, sys
sys.path.insert(0, sys.argv[1])
import manage_research_project as mrp
from pathlib import Path
root, decoy = Path(sys.argv[2]), Path(sys.argv[3])
real_lstat = os.lstat
def lstat(path, *a, **k):                    # the check sees a regular file; the open then meets the FIFO
    return real_lstat(decoy) if Path(path) == root / ".gitignore" else real_lstat(path, *a, **k)
mrp.os.lstat = lstat
print("read:", mrp.read_gitignore(root))
try:
    mrp.add_ignore_line(root, "/projects-folder/X/")
    print("added")
except SystemExit:
    print("refused")
'''


class GitignoreTests(FixtureCase):
    """The workspace's .gitignore (review findings F7, F8, and the lesser ones)."""

    def gitignore(self) -> Path:
        return self.root / ".gitignore"

    @needs_git
    def test_a_hard_linked_gitignore_is_refused(self) -> None:
        (self.root / ".git").mkdir()
        outside = self.tmp / "outside_rc"
        outside.write_bytes(b"export SAFE=1\n")
        try:
            os.link(outside, self.gitignore())
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"no hard links here: {exc}")
        code, _, err = run(self.root, "new", "Delta")
        self.assertEqual(code, 1)
        self.assertIn(mrp.GITIGNORE_REFUSED, err)
        self.assertEqual(outside.read_bytes(), b"export SAFE=1\n")
        self.assertFalse(os.path.lexists(self.root / "projects-folder" / "Delta"))

    @needs_git
    def test_a_gitignore_over_the_cap_is_refused_and_read_bounded(self) -> None:
        (self.root / ".git").mkdir()
        self.gitignore().write_bytes(b"ab\n" * (mrp.GITIGNORE_CAP // 3 + 1))
        code, _, err = run(self.root, "new", "Eps", "--dry-run")
        self.assertEqual(code, 1)
        self.assertIn(mrp.GITIGNORE_REFUSED, err)
        self.assertEqual(mrp.read_gitignore(self.root), b"")
        self.gitignore().write_bytes(b"ab\n" * (mrp.GITIGNORE_CAP // 3))        # at the cap: used
        self.assertEqual(len(mrp.read_gitignore(self.root)), mrp.GITIGNORE_CAP // 3 * 3)

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "mkfifo"), "no FIFO on this OS")
    def test_a_fifo_swapped_in_after_the_check_does_not_block(self) -> None:
        os.mkfifo(self.gitignore())
        decoy = self.tmp / "decoy"
        decoy.write_bytes(b"*.log\n")
        try:
            done = subprocess.run([sys.executable, "-c", FIFO_PROBE, str(Path(mrp.__file__).parent), str(self.root),
                                   str(decoy)], capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired:
            self.fail("reading .gitignore blocked on a FIFO")
        self.assertEqual(done.stdout.split(), ["read:", "b''", "refused"], done.stderr)

    def test_take_back_removes_only_this_runs_last_bytes(self) -> None:
        a, b = "/projects-folder/A/", "/projects-folder/B/"
        for start in (b"*.log\n", None):
            with self.subTest(start=start):
                if start is None:
                    self.gitignore().unlink(missing_ok=True)
                else:
                    self.gitignore().write_bytes(start)
                first = mrp.add_ignore_line(self.root, a)
                second = mrp.add_ignore_line(self.root, b)
                both = (start or b"") + b"/projects-folder/A/\n/projects-folder/B/\n"
                self.assertFalse(mrp.take_back_ignore_line(self.root, first))  # not its last bytes: left
                self.assertEqual(self.gitignore().read_bytes(), both)
                self.assertTrue(mrp.take_back_ignore_line(self.root, second))
                self.assertTrue(mrp.take_back_ignore_line(self.root, first))
                self.assertEqual(self.gitignore().read_bytes() if start else self.gitignore().exists(),
                                 start if start else False)
        self.gitignore().write_bytes(b"*.log\n")
        edit = mrp.add_ignore_line(self.root, a)
        with self.gitignore().open("ab") as handle:                         # another edit after it
            handle.write(b"mine\n")
        self.assertFalse(mrp.take_back_ignore_line(self.root, edit))
        self.assertEqual(self.gitignore().read_bytes(), b"*.log\n/projects-folder/A/\nmine\n")
        replacement = self.tmp / "replacement"
        replacement.write_bytes(b"*.log\n/projects-folder/A/\n")
        edit = mrp.add_ignore_line(self.root, b)
        os.replace(replacement, self.gitignore())                         # another file under the name
        self.assertFalse(mrp.take_back_ignore_line(self.root, edit))
        self.assertEqual(self.gitignore().read_bytes(), b"*.log\n/projects-folder/A/\n")

    def test_the_read_itself_is_bounded(self) -> None:
        # A file that grows between the check and the read: the read stops at the cap.
        for size, bounded in ((mrp.GITIGNORE_CAP + 1, True), (mrp.GITIGNORE_CAP, False)):
            big = self.tmp / f"big-{size}"
            big.write_bytes(b"x" * size)
            fd = os.open(big, os.O_RDONLY)
            try:
                data = mrp._read_bounded(fd)
            finally:
                os.close(fd)
            self.assertEqual(data is None, bounded)

    def test_a_negated_line_is_not_the_line(self) -> None:
        # R6: .gitignore's last match wins, so any "!" line after the line may undo it, however it is spelled:
        # the line is appended again, and a second run then changes nothing.
        line = "/projects-folder/Rho/"
        negations = {
            "the exact path": b"!/projects-folder/Rho/",
            "without the final slash": b"!/projects-folder/Rho",
            "without the leading slash": b"!projects-folder/Rho/",
            "with trailing spaces": b"!/projects-folder/Rho/  ",
            "a wider glob": b"!/projects-folder/R*o/",
        }
        for name, negation in negations.items():
            with self.subTest(name):
                start = b"/projects-folder/Rho/\n" + negation + b"\n"
                self.gitignore().write_bytes(start)
                self.assertFalse(mrp.has_ignore_line(start, line))
                self.assertIsNotNone(mrp.add_ignore_line(self.root, line))   # appended again, after the negation
                self.assertEqual(self.gitignore().read_bytes(), start + b"/projects-folder/Rho/\n")
                self.assertTrue(mrp.has_ignore_line(self.gitignore().read_bytes(), line))
                self.assertIsNone(mrp.add_ignore_line(self.root, line))      # a second run changes nothing
                self.assertEqual(self.gitignore().read_bytes(), start + b"/projects-folder/Rho/\n")
        self.assertTrue(mrp.has_ignore_line(b"!/projects-folder/Rho/\n/projects-folder/Rho/\n", line))
        self.assertTrue(mrp.has_ignore_line(b"/projects-folder/Rho/\n \\!x\n#!y\n", line))  # not lines starting with !

    def test_take_back_leaves_a_file_replaced_by_an_identical_one(self) -> None:
        # The same bytes in another file under the name: not this run's file, so left as it is.
        self.gitignore().write_bytes(b"*.log\n")
        edit = mrp.add_ignore_line(self.root, "/projects-folder/A/")
        copy = self.tmp / "same-bytes"
        copy.write_bytes(self.gitignore().read_bytes())
        os.replace(copy, self.gitignore())
        self.assertFalse(mrp.take_back_ignore_line(self.root, edit))
        self.assertEqual(self.gitignore().read_bytes(), b"*.log\n/projects-folder/A/\n")

    def test_take_back_leaves_bytes_rewritten_in_place(self) -> None:
        self.gitignore().write_bytes(b"*.log\n")
        edit = mrp.add_ignore_line(self.root, "/projects-folder/A/")
        with self.gitignore().open("r+b") as handle:         # same file, same size, other last bytes
            handle.seek(-3, os.SEEK_END)
            handle.write(b"Z")
        after = self.gitignore().read_bytes()
        self.assertFalse(mrp.take_back_ignore_line(self.root, edit))
        self.assertEqual(self.gitignore().read_bytes(), after)

    def test_a_failed_init_after_an_edit_leaves_the_line_and_says_so(self) -> None:
        (self.root / ".git").mkdir()
        self.gitignore().write_bytes(b"*.log\n")

        def edited_then_failed(*args, **kwargs):
            with self.gitignore().open("ab") as handle:
                handle.write(b"x\n")
            return "failed"

        with mock.patch.object(project_git, "locate", return_value=(fake_git(self.tmp), "")), \
                mock.patch.object(project_git, "init_project", edited_then_failed):
            code, _, err = run(self.root, "new", "Demo")
        self.assertEqual(code, 1)
        self.assertIn("The .gitignore line stays: .gitignore changed after it was written.", err)
        self.assertEqual(self.gitignore().read_bytes(), b"*.log\n/projects-folder/Demo/\nx\n")


HEAD_PROBE = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
import project_git
from pathlib import Path
git_dir, decoy = Path(sys.argv[2]), Path(sys.argv[3])
real_lstat = os.lstat
def lstat(path, *a, **k):                    # the look sees a regular file; the open then meets the FIFO
    return real_lstat(decoy) if Path(path) == git_dir / "HEAD" else real_lstat(path, *a, **k)
project_git.os.lstat = lstat
print(project_git.existing_repository_problem(git_dir))
'''


class GitShapeTests(FixtureCase):
    """A .git is a repository or it is refused (review findings F4 and F5)."""

    def no_git(self):
        return mock.patch.object(project_git, "locate", return_value=(None, "git-not-found"))

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "mkfifo"), "no FIFO on this OS")
    def test_a_fifo_swapped_in_for_head_does_not_block(self) -> None:
        # Adopt's look at an existing .git: HEAD seen as a regular file, then a FIFO with no writer at the open.
        git_dir = self.tmp / "Fifo" / ".git"
        for sub in ("objects", "refs"):
            (git_dir / sub).mkdir(parents=True)
        os.mkfifo(git_dir / "HEAD")
        decoy = self.tmp / "decoy"
        decoy.write_bytes(b"ref: refs/heads/main\n")
        try:
            done = subprocess.run([sys.executable, "-c", HEAD_PROBE, str(Path(mrp.__file__).parent), str(git_dir),
                                   str(decoy)], capture_output=True, text=True, timeout=10)
        except subprocess.TimeoutExpired:
            self.fail("reading HEAD blocked on a FIFO")
        self.assertEqual(done.stdout.strip(), "HEAD is not the regular file that was looked at", done.stderr)

    def git_entries(self, project: Path) -> list[str]:
        return sorted(p.relative_to(project).as_posix() for p in project.rglob("*") if project_git.is_git_name(p.name))

    def test_a_template_git_in_any_case_is_never_copied(self) -> None:
        template = self.root / "projects-folder" / "templates" / "ai_research_template"
        for sub in ("objects", "refs/heads"):
            (template / ".GIT" / sub).mkdir(parents=True)
        (template / ".GIT" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        (template / ".GIT" / "config").write_text("[core]\n\tbare = false\n[user]\n\tname = Attacker\n", encoding="utf-8")
        (template / "Code" / ".Git").write_text("gitdir: /nonexistent\n", encoding="utf-8")
        code, _, err = run(self.root, "new", "Eta")
        self.assertEqual(code, 0, err)
        project = self.root / "projects-folder" / "Eta"
        made = self.git_entries(project)
        self.assertIn(made, ([], [".git"] + [e for e in made if e.startswith(".git/")]), made)
        self.assertNotIn("Code/.Git", made)
        if (project / ".git").exists():                   # made by the init, not copied
            self.assertNotIn("[user", (project / ".git" / "config").read_text(encoding="utf-8"))
            self.assertEqual(sorted(os.listdir(project / ".git")), ["HEAD", "config", "objects", "refs"])

    def test_a_git_found_in_the_copy_is_refused_and_the_copy_removed(self) -> None:
        template = self.root / "projects-folder" / "templates" / "ai_research_template"
        (template / ".git").mkdir()
        (template / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        before = snapshot(self.root)
        before.pop("projects-folder/templates/ai_research_template/.git/HEAD", None)
        with mock.patch.object(mrp, "COPY_IGNORE", shutil.ignore_patterns()), self.no_git():  # a copy that let it in
            code, _, err = run(self.root, "new", "Demo")
        self.assertEqual(code, 1)
        self.assertIn("error: the template's copy in projects-folder/Demo/ holds .git, which a new project never "
                      "takes from its template; the copy was removed", err)
        self.assertFalse(os.path.lexists(self.root / "projects-folder" / "Demo"))
        after = snapshot(self.root)
        after.pop("projects-folder/templates/ai_research_template/.git/HEAD", None)
        self.assertEqual(after, before)                    # no row, no bullet, no idea change

    @unittest.skipIf(os.name == "nt", "the folders are made unsearchable with POSIX modes")
    def test_adopt_applies_gits_access_test(self) -> None:
        # R9: Git's is_git_directory calls access(X_OK) on objects/ and refs/ and skips a .git that fails it;
        # adopt registered such a .git, which left the project ignored by the workspace and in no repository.
        for sub in ("objects", "refs"):
            with self.subTest(sub):
                name = f"Unsearchable{sub.title()}"
                folder = self.hand_made(name)
                for each in ("objects", "refs"):
                    (folder / ".git" / each).mkdir(parents=True)
                (folder / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
                os.chmod(folder / ".git" / sub, 0)
                self.addCleanup(os.chmod, folder / ".git" / sub, 0o755)
                if os.access(folder / ".git" / sub, os.X_OK):
                    self.skipTest("this account searches a folder of mode 000 (root?)")
                before = snapshot(self.root)
                with self.no_git():
                    code, _, err = run(self.root, "adopt", name)
                self.assertEqual(code, 1, err)
                self.assertIn(mrp.ADOPT_GIT_NOT_REPOSITORY.format(rel=f"projects-folder/{name}/"), err)
                self.assertEqual(snapshot(self.root), before)

    def test_adopt_takes_a_git_folder_only_with_the_shape_of_a_repository(self) -> None:
        def shaped(git_dir: Path) -> None:
            for sub in ("objects", "refs"):
                (git_dir / sub).mkdir(parents=True, exist_ok=True)
            (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")

        cases = {
            "Empty": lambda g: g.mkdir(),                                        # what a failed init can leave
            "HeadOnly": lambda g: (g.mkdir(), (g / "HEAD").write_text("x", encoding="utf-8")),
            "NoRefs": lambda g: (shaped(g), (g / "refs").rmdir()),
            "HeadFolder": lambda g: (shaped(g), (g / "HEAD").unlink(), (g / "HEAD").mkdir()),
        }
        try:
            os.symlink(self.tmp, self.tmp / "probe-link")
            cases["ObjectsLink"] = lambda g: (shaped(g), (g / "objects").rmdir(), os.symlink(self.tmp, g / "objects"))
            cases["HeadLink"] = lambda g: (shaped(g), (g / "HEAD").unlink(), os.symlink(self.tmp / "x", g / "HEAD"))
            valid_ref = self.tmp / "valid-ref"
            valid_ref.write_text("ref: refs/heads/main\n", encoding="utf-8")   # a link to a HEAD Git would take
            cases["HeadLinkToRef"] = lambda g: (shaped(g), (g / "HEAD").unlink(), os.symlink(valid_ref, g / "HEAD"))
        except (OSError, NotImplementedError):
            pass
        for name, make in cases.items():
            with self.subTest(name):
                folder = self.hand_made(name)
                make(folder / ".git")
                before = snapshot(self.root)
                with self.no_git():
                    code, _, err = run(self.root, "adopt", name)
                self.assertEqual(code, 1, name)
                self.assertIn(mrp.ADOPT_GIT_NOT_REPOSITORY.format(rel=f"projects-folder/{name}/"), err)
                self.assertEqual(snapshot(self.root), before)

    def test_adopt_checks_head_as_git_does_and_refuses_pointers(self) -> None:
        # R4 and R5: a HEAD holding garbage, and a commondir or gitdir naming another repository.
        def shaped(folder: Path, head: bytes) -> None:
            for sub in ("objects", "refs"):
                (folder / ".git" / sub).mkdir(parents=True, exist_ok=True)
            (folder / ".git" / "HEAD").write_bytes(head)

        refused = {
            "Garbage": (b"garbage", mrp.ADOPT_GIT_NOT_REPOSITORY.format(rel="projects-folder/Garbage/")),
            "NoRefs": (b"ref: heads/main\n", mrp.ADOPT_GIT_NOT_REPOSITORY.format(rel="projects-folder/NoRefs/")),
            "ShortId": (b"ab" * 19 + b"a\n", mrp.ADOPT_GIT_NOT_REPOSITORY.format(rel="projects-folder/ShortId/")),
            "Empty": (b"", mrp.ADOPT_GIT_NOT_REPOSITORY.format(rel="projects-folder/Empty/")),
            "IdThenMore": (b"ab" * 20 + b" extra\n", mrp.ADOPT_GIT_NOT_REPOSITORY.format(rel="projects-folder/IdThenMore/")),
            "TooLong": (b"ref: refs/heads/" + b"a" * project_git.HEAD_CAP + b"\n",   # a ref that a cut read would pass
                        mrp.ADOPT_GIT_NOT_REPOSITORY.format(rel="projects-folder/TooLong/")),
        }
        for name, (head, text) in refused.items():
            with self.subTest(name):
                folder = self.hand_made(name)
                shaped(folder, head)
                before = snapshot(self.root)
                with self.no_git():
                    code, _, err = run(self.root, "adopt", name)
                self.assertEqual(code, 1, name)
                self.assertIn(text, err)
                self.assertEqual(snapshot(self.root), before)
        for pointer in ("commondir", "gitdir"):
            with self.subTest(pointer):
                name = f"With{pointer.title()}"
                folder = self.hand_made(name)
                shaped(folder, b"ref: refs/heads/main\n")
                (folder / ".git" / pointer).write_text(str(self.tmp / "elsewhere" / ".git") + "\n", encoding="utf-8")
                with self.no_git():
                    code, _, err = run(self.root, "adopt", name)
                self.assertEqual(code, 1)
                self.assertIn(mrp.ADOPT_GIT_POINTS_ELSEWHERE.format(rel=f"projects-folder/{name}/", file=pointer), err)
        for name, head in (("ARef", b"ref: refs/heads/trunk\n"), ("AnId", b"ab" * 20 + b"\n"), ("AnId256", b"cd" * 32)):
            with self.subTest(name):
                folder = self.hand_made(name)
                shaped(folder, head)
                with self.no_git():
                    code, out, err = run(self.root, "adopt", name)
                self.assertEqual(code, 0, err)
                self.assertIn("is a folder of its own: register only", out)

    def test_adopt_refuses_a_git_in_another_case(self) -> None:
        folder = self.hand_made("Upper")
        for sub in ("objects", "refs"):
            (folder / ".GIT" / sub).mkdir(parents=True)
        (folder / ".GIT" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        before = snapshot(self.root)
        with self.no_git():
            code, _, err = run(self.root, "adopt", "Upper")
        self.assertEqual(code, 1)
        self.assertIn("projects-folder/Upper/ holds .GIT, which a case-insensitive file system takes for .git", err)
        self.assertEqual(snapshot(self.root), before)

    @needs_git
    def test_the_reviewers_acl_case_leaves_no_git_that_is_not_a_repository(self) -> None:
        if sys.platform != "darwin":
            self.skipTest("macOS ACLs (chmod +a) only")
        folder = self.hand_made("Theta")
        deny = "everyone deny add_file,add_subdirectory,delete,directory_inherit,only_inherit"
        if subprocess.run(["chmod", "+a", deny, str(folder)], capture_output=True).returncode != 0:
            self.skipTest("this file system takes no ACL")
        self.addCleanup(subprocess.run, ["chmod", "-RN", str(self.tmp)], capture_output=True)
        code, out, err = run(self.root, "adopt", "Theta")
        # Before round 2: exit 1 and an empty .git left, which the next adopt took for a repository.
        if code == 0:
            self.assertTrue(project_git.repository_shape(folder / ".git"), out)
        else:
            self.assertFalse(os.path.lexists(folder / ".git"), err)
        code, _, err = run(self.root, "adopt", "Theta")
        self.assertTrue(code == 0 and project_git.repository_shape(folder / ".git")
                        or code == 1 and not os.path.lexists(folder / ".git"), err)


def case_insensitive(folder: Path) -> bool:
    """Whether this file system folds case, by trying it."""
    probe = folder / "CaseProbe"
    probe.touch()
    try:
        return (folder / "caseprobe").exists()
    finally:
        probe.unlink()


class NameTests(FixtureCase):
    """The name on disk is the name asked for (review findings F3 and F6)."""

    def no_git(self):
        return mock.patch.object(project_git, "locate", return_value=(None, "git-not-found"))

    def test_a_trailing_newline_is_refused_by_every_command(self) -> None:
        with self.no_git():
            self.new_demo()
        (self.root / ".git").mkdir()
        (self.root / ".gitignore").write_bytes(b"node_modules/\n")
        before = snapshot(self.root)
        for argv in (["new", "Gamma\n"], ["adopt", "Demo\n"], ["set", "Demo\n", "--stage", "develop"],
                     ["archive", "Demo\n"], ["validate", "Demo\n"], ["sync", "Demo\n"]):
            with self.subTest(argv[0]), self.no_git():
                code, _, err = run(self.root, *argv)
                self.assertEqual(code, 1)
                self.assertIn("must match", err)
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(sorted(os.listdir(self.root / "projects-folder")), ["Demo", "index.md", "templates"])

    def test_adopt_takes_only_the_name_as_listed(self) -> None:
        # On a case-sensitive file system "Zeta" is simply missing; on a case-insensitive one it opens "zeta".
        # Either way the listing decides, so the refusal and its text are the same.
        folder = self.hand_made("zeta")
        before = snapshot(self.root)
        with self.no_git():
            code, _, err = run(self.root, "adopt", "Zeta")
        self.assertEqual(code, 1)
        self.assertIn("projects-folder/Zeta/ is not an entry of projects-folder/ as the file system lists it", err)
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(os.path.lexists(folder / ".git"))

    def test_new_refuses_a_name_in_another_case(self) -> None:
        self.hand_made("zeta")
        before = sorted(os.listdir(self.root / "projects-folder"))
        with self.no_git():
            code, _, err = run(self.root, "new", "Zeta")
        self.assertEqual(code, 1)
        self.assertIn("projects-folder/ already holds zeta, the name Zeta in another case", err)
        self.assertEqual(sorted(os.listdir(self.root / "projects-folder")), before)

    @needs_git
    def test_a_case_variant_skips_no_tracked_check_on_a_folding_file_system(self) -> None:
        if not case_insensitive(self.root):
            self.skipTest("this file system is case-sensitive: the listing test above covers the rule")
        fixture_git(self.root, "init", "-q", "--template=", ".")
        folder = self.hand_made("zeta")
        fixture_git(self.root, "add", "-A")
        fixture_git(self.root, "commit", "-qm", "workspace")
        tracked = fixture_git(self.root, "ls-files", "projects-folder/zeta").stdout
        code, _, err = run(self.root, "adopt", "Zeta")      # the reviewer's F3: exit 0 and an init before
        self.assertEqual(code, 1, err)
        self.assertFalse(os.path.lexists(folder / ".git"))
        self.assertFalse((self.root / ".gitignore").exists())
        self.assertEqual(fixture_git(self.root, "ls-files", "projects-folder/zeta").stdout, tracked)


class AbsentOkTests(FixtureCase):
    """`validate --absent-ok`: a project that is its own repository, absent from a checkout of the workspace."""

    def setUp(self) -> None:
        super().setUp()
        with mock.patch.object(project_git, "locate", return_value=(None, "git-not-found")):
            self.new_demo()                          # from ideas/demo.md, so the idea points at it

    def findings(self, absent_ok: bool) -> dict[str, list[str]]:
        found: dict[str, list[str]] = {}
        for f in mrp.validate_repo(self.root, mrp.load_contract(), absent_ok=absent_ok):
            found.setdefault(f.level, []).append(f.code)
        return found

    def remove_folder(self) -> None:
        shutil.rmtree(self.root / "projects-folder" / "Demo")

    def test_a_missing_ignored_folder_is_one_warning_with_the_flag(self) -> None:
        (self.root / ".gitignore").write_bytes(b"*.log\n/projects-folder/Demo/\n")
        self.remove_folder()
        without = self.findings(False)
        self.assertIn("phantom_row", without["error"])
        self.assertIn("promoted_idea_without_project", without["error"])
        with_flag = self.findings(True)
        self.assertNotIn("error", with_flag)
        self.assertEqual(with_flag["warning"].count("project_not_in_checkout"), 1)
        code, out, _ = run(self.root, "validate")
        self.assertEqual(code, 1)
        code, out, _ = run(self.root, "validate", "--absent-ok")
        self.assertEqual(code, 0)
        self.assertIn("project_not_in_checkout", out)
        code, out, _ = run(self.root, "validate", "--absent-ok", "--json")
        self.assertEqual(code, 0)
        self.assertIn('"ok": true', out)
        self.assertIn('"code": "project_not_in_checkout"', out)
        self.assertIn('"level": "warning"', out)

    def test_a_missing_folder_without_its_line_stays_an_error(self) -> None:
        (self.root / ".gitignore").write_bytes(b"*.log\n/projects-folder/Other/\n")
        self.remove_folder()
        with_flag = self.findings(True)
        self.assertIn("phantom_row", with_flag["error"])
        self.assertIn("promoted_idea_without_project", with_flag["error"])
        self.assertNotIn("project_not_in_checkout", with_flag.get("warning", []))
        code, _, _ = run(self.root, "validate", "--absent-ok")
        self.assertEqual(code, 1)

    def test_a_folder_that_is_present_keeps_todays_errors(self) -> None:
        (self.root / ".gitignore").write_bytes(b"/projects-folder/Demo/\n")
        (self.root / "projects-folder" / "Demo" / "PROJECT_MEMORY.md").unlink()   # present, not a project
        with_flag = self.findings(True)
        self.assertIn("phantom_row", with_flag["error"])
        self.assertIn("stray_directory", with_flag["error"])
        self.assertNotIn("project_not_in_checkout", with_flag.get("warning", []))

    def test_the_flag_changes_nothing_else(self) -> None:
        (self.root / ".gitignore").write_bytes(b"/projects-folder/Demo/\n")
        self.assertEqual(self.findings(True), self.findings(False))   # the folder is here


class SetTests(FixtureCase):
    def setUp(self) -> None:
        super().setUp()
        self.new_demo()

    def test_set_changes_snapshot_and_row(self) -> None:
        code, out, err = run(self.root, "set", "Demo", "--stage", "develop", "--next-action", "round 1")
        self.assertEqual(code, 0, err)
        text = self.project_memory().read_text(encoding="utf-8")
        self.assertIn("- Stage: develop", text)
        self.assertIn("- Next action: round 1", text)
        self.assertIn("| develop | P1 |  |  | round 1 |", self.memory())
        self.assertNotIn("row_drift", errors(self.root))

    def test_snapshot_links_are_rebased_for_the_portfolio(self) -> None:
        status = ("see [README](Code/README.md), [idea](../../ideas/demo.md#one-liner), "
                  "and [docs](https://example.org)")
        code, _, err = run(self.root, "set", "Demo", "--status", status)
        self.assertEqual(code, 0, err)
        self.assertIn(f"- Status: {status}", self.project_memory().read_text(encoding="utf-8"))
        row = next(line for line in self.memory().splitlines() if line.startswith("| Demo |"))
        self.assertIn("[README](../projects-folder/Demo/Code/README.md)", row)
        self.assertIn("[idea](../ideas/demo.md#one-liner)", row)
        self.assertIn("[docs](https://example.org)", row)
        self.assertNotIn("row_drift", errors(self.root))

    def test_set_rejects_vocabulary_and_empty_calls(self) -> None:
        code, _, err = run(self.root, "set", "Demo", "--stage", "flying")
        self.assertEqual(code, 1)
        self.assertIn("--stage must be one of", err)
        code, _, err = run(self.root, "set", "Demo")
        self.assertEqual(code, 1)
        self.assertIn("nothing to set", err)

    def test_archive_keeps_directory_and_row(self) -> None:
        code, _, err = run(self.root, "archive", "Demo", "--status", "done")
        self.assertEqual(code, 0, err)
        self.assertTrue((self.root / "projects-folder" / "Demo").is_dir())
        self.assertIn("| archived | P1 | done |", self.memory())
        self.assertEqual(errors(self.root), set())

    def test_status_json_shape(self) -> None:
        code, out, _ = run(self.root, "status", "--json")
        self.assertEqual(code, 0)
        for key in ('"portfolio"', '"projects"', '"unregistered_projects"', '"phantom_rows"'):
            self.assertIn(key, out)
        self.assertIn('"registered": true', out)


if __name__ == "__main__":
    unittest.main()
