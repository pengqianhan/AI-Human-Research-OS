"""check_workspace.py: it passes on a workspace this source builds, and fails where a check should.
CI runs the check itself too, into the runner's temporary folder."""

from __future__ import annotations

import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import support as s

CHECK_REL = f"{s.TEMPLATE_REL}/check_workspace.py"
NAMES = ["build", "markers", "tree", "git-clean", "own-content", "stub-links", "copy-links", "git-state", "generator",
         "validate", "paper-wiki", "skills", "read-only", "refresh"]  # refresh: added in stage 3
EXAMPLE_NAMES = ["build", "bundle", "markers", "tree", "git-clean", "example-git", "own-content", "stub-links", "copy-links",
                 "git-state", "ignored", "generator", "validate", "paper-wiki", "adopt", "skills", "read-only", "refresh"]


def check(source: Path, folder: Path, *args: str):
    done = subprocess.run([sys.executable, "-I", "-B", str(source / CHECK_REL), str(folder), *args],  # as CI starts it
                          capture_output=True, text=True, timeout=600)
    lines = {}
    for line in done.stdout.splitlines():
        if line.startswith(("OK ", "FAIL ", "REPORT ", "SKIP ")):
            status, rest = line.split(None, 1)
            lines[rest.split(":", 1)[0]] = status
    return done.returncode, lines, done.stdout + done.stderr


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="template-check-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_the_check_passes_on_a_workspace_built_from_this_source(self):
        code, lines, text = check(s.ROOT, self.tmp / "run")
        self.assertEqual(code, 0, text)
        self.assertEqual(list(lines), NAMES, text)
        expected = {name: "OK" for name in NAMES} | {"copy-links": "REPORT"}
        if not os.path.lexists(s.ROOT / ".git"):
            expected["own-content"] = "SKIP"
        self.assertEqual(lines, expected, text)
        self.assertIn("check: passed", text)

    def test_a_folder_that_is_not_empty_is_refused(self):
        (self.tmp / "run").mkdir()
        (self.tmp / "run" / "x").write_text("x")
        code, _, _ = check(s.ROOT, self.tmp / "run")
        self.assertEqual(code, 2)
        self.assertEqual(os.listdir(self.tmp / "run"), ["x"])

    def test_a_stub_link_the_workspace_lacks_fails(self):
        src = s.make_source(self.tmp, extra=(CHECK_REL,))
        with open(src / s.TEMPLATE_REL / "stubs" / "AGENTS.md", "a") as handle:
            handle.write("\nSee [the handoff](HANDOFF.md).\n")
        code, lines, text = check(src, self.tmp / "run")
        self.assertEqual((code, lines.get("stub-links")), (1, "FAIL"), text)
        self.assertIn("AGENTS.md -> HANDOFF.md", text)

    def test_a_file_the_manifest_does_not_name_fails(self):
        src = s.make_source(self.tmp, extra=(CHECK_REL,))
        script = src / s.SCRIPT_REL
        text = script.read_text(encoding="utf-8")
        guard = 'if __name__ == "__main__":'
        script.write_text(text.replace(guard, (
            "_real_make_links = make_links\n\n\n"
            "def make_links(plan, folder):\n"
            "    (folder / 'unnamed.txt').write_text('x')\n"
            "    return _real_make_links(plan, folder)\n\n\n" + guard), 1), encoding="utf-8")
        code, lines, text = check(src, self.tmp / "run")
        self.assertEqual((code, lines.get("tree")), (1, "FAIL"), text)
        self.assertIn("unnamed unnamed.txt", text)

    def test_a_swapped_copy_stub_or_viz_fails(self):
        for rel in ("os-harness/core.py", "memory/MEMORY.md", "paper-wiki/viz.html"):
            with self.subTest(rel=rel):
                base = self.tmp / rel.replace("/", "-")
                base.mkdir()
                src = s.make_source(base, extra=(CHECK_REL,))
                script = src / s.SCRIPT_REL
                text = script.read_text(encoding="utf-8")
                guard = 'if __name__ == "__main__":'
                script.write_text(text.replace(guard, (
                    "_real_render = render\n\n\n"
                    "def render(plan, viz, folder):\n"
                    "    _real_render(plan, viz, folder)\n"
                    f"    (folder / {rel!r}).write_text('swapped')  # what an agent able to write the parent could do\n\n\n"
                    + guard), 1), encoding="utf-8")
                code, lines, out = check(src, base / "run")
                self.assertEqual((code, lines.get("tree")), (1, "FAIL"), out)
                self.assertIn(rel, out)

    def test_a_link_pointed_elsewhere_fails(self):
        src = s.make_source(self.tmp, extra=(CHECK_REL,))
        script = src / s.SCRIPT_REL
        text = script.read_text(encoding="utf-8")
        guard = 'if __name__ == "__main__":'
        script.write_text(text.replace(guard, (
            "_real_render = render\n\n\n"
            "def render(plan, viz, folder):\n"
            "    _real_render(plan, viz, folder)\n"
            "    link = folder / '.claude' / 'skills' / 'paper-search'\n"
            "    link.unlink()\n"
            "    link.symlink_to('../../research-skills-hub/open-paper-skills/project-dispatch')\n\n\n" + guard), 1),
            encoding="utf-8")
        code, lines, out = check(src, self.tmp / "run")
        self.assertEqual((code, lines.get("tree")), (1, "FAIL"), out)
        self.assertIn(".claude/skills/paper-search links to", out)

    def test_an_unnamed_empty_folder_or_a_changed_executable_bit_fails(self):
        cases = {
            "an empty folder": ("    (folder / 'empty-unnamed').mkdir()\n", "unnamed folder empty-unnamed"),
            "an executable bit": ("    (folder / 'os-harness' / 'core.py').chmod(0o755)\n",
                                  "os-harness/core.py's executable bit differs"),
        }
        for name, (line, expected) in cases.items():
            with self.subTest(case=name):
                base = self.tmp / name.replace(" ", "-")
                base.mkdir()
                src = s.make_source(base, extra=(CHECK_REL,))
                script = src / s.SCRIPT_REL
                text = script.read_text(encoding="utf-8")
                guard = 'if __name__ == "__main__":'
                script.write_text(text.replace(guard, (
                    "_real_render = render\n\n\n"
                    "def render(plan, viz, folder):\n"
                    "    _real_render(plan, viz, folder)\n" + line + "\n\n" + guard), 1), encoding="utf-8")
                code, lines, out = check(src, base / "run")
                self.assertEqual((code, lines.get("tree")), (1, "FAIL"), out)
                self.assertIn(expected, out)

    def test_a_git_that_is_not_a_clean_init_fails(self):
        src = s.make_source(self.tmp, extra=(CHECK_REL,))
        script = src / s.SCRIPT_REL
        text = script.read_text(encoding="utf-8")
        guard = 'if __name__ == "__main__":'
        script.write_text(text.replace(guard, (
            "def check_git(pg, folder):\n"
            "    (folder / '.git' / 'description').write_text('x')  # what a clean init does not write\n\n\n" + guard), 1),
            encoding="utf-8")
        code, lines, text = check(src, self.tmp / "run")
        self.assertEqual((code, lines.get("git-clean")), (1, "FAIL"), text)
        self.assertEqual(lines.get("tree"), "FAIL", text)

    def test_a_refresh_that_does_or_says_otherwise_fails(self):
        """The refresh check judges what the refresh did and what it said: a refresh made to rewrite every copy, to
        report a wrong count, or to remove a file the manifest does not name, each fails it."""
        cases = {
            "every copy rewritten": ('        return "unchanged" if held == data else "changed"\n', '        return "changed"\n'),
            "a wrong count": ('"unchanged": counts["unchanged"],', '"unchanged": counts["unchanged"] + 1,'),
            "an unnamed file removed": ("        out.end({\"event\": \"done\", \"target\": str(target), \"changed\"",
                                        "        if os.path.lexists(target / \"refresh-check.md\"):\n"
                                        "            os.unlink(target / \"refresh-check.md\")\n"
                                        "        out.end({\"event\": \"done\", \"target\": str(target), \"changed\""),
        }
        for case, (old, new) in cases.items():
            with self.subTest(case=case):
                base = self.tmp / case.replace(" ", "-")
                src = s.make_source(base, extra=(CHECK_REL,))
                script = src / s.SCRIPT_REL
                text = script.read_text(encoding="utf-8")
                self.assertEqual(text.count(old), 1, old)
                script.write_text(text.replace(old, new), encoding="utf-8")
                code, lines, text = check(src, base / "run")
                self.assertEqual((code, lines.get("refresh")), (1, "FAIL"), text)

    def test_a_stub_with_the_content_of_a_tracked_file_fails(self):
        """The source is made a Git checkout here (an index, no commit), in the test's folder only."""
        src = s.make_source(self.tmp, extra=(CHECK_REL,))
        shutil.copy2(src / "os-harness" / "index.md", src / s.TEMPLATE_REL / "stubs" / "inbox" / "index.md")
        pg = s.project_git()
        command, reason = pg.locate(self.tmp)
        if command is None:
            self.skipTest(f"no Git by project_git's rule ({reason})")
        for args in (["init", "-q", "--template=", "-b", "main"], ["add", "-A"]):
            subprocess.run([*command, "-C", str(src), *args], check=True, env=pg.git_env(), capture_output=True, timeout=60)
        code, lines, text = check(src, self.tmp / "run")
        self.assertEqual((code, lines.get("own-content")), (1, "FAIL"), text)
        self.assertIn("inbox/index.md has the content of os-harness/index.md", text)

    def _as_checkout(self, src: Path) -> None:
        """The source made a Git checkout (an index, no commit), in the test's folder only."""
        pg = s.project_git()
        command, reason = pg.locate(self.tmp)
        if command is None:
            self.skipTest(f"no Git by project_git's rule ({reason})")
        for args in (["init", "-q", "--template=", "-b", "main"], ["add", "-A"]):
            subprocess.run([*command, "-C", str(src), *args], check=True, env=pg.git_env(), capture_output=True, timeout=60)

    def test_own_content_a_whitespace_only_stub_equal_to_a_tracked_file_passes(self):
        """Added in PR 7: the project template's .gitkeep stubs hold one newline, and the source tracks a file of
        that content outside this folder; a file of whitespace only carries no one's content, so it passes."""
        src = s.make_source(self.tmp, extra=(CHECK_REL,))
        stub = src / s.TEMPLATE_REL / "stubs/projects-folder/templates/ai_research_template/Figs/gitkeep"
        self.assertEqual(stub.read_bytes(), b"\n")
        (src / "tracked-newline.txt").write_bytes(b"\n")
        self._as_checkout(src)
        code, lines, text = check(src, self.tmp / "run")
        self.assertEqual(lines.get("own-content"), "OK", text)

    def test_own_content_a_stub_with_one_non_whitespace_byte_equal_to_a_tracked_file_fails(self):
        """Added in PR 7: the exemption is for whitespace only; one more byte and the stub is held as before."""
        src = s.make_source(self.tmp, extra=(CHECK_REL,))
        (src / s.TEMPLATE_REL / "stubs/projects-folder/templates/ai_research_template/Figs/gitkeep").write_bytes(b"x\n")
        (src / "tracked-x.txt").write_bytes(b"x\n")
        self._as_checkout(src)
        code, lines, text = check(src, self.tmp / "run")
        self.assertEqual((code, lines.get("own-content")), (1, "FAIL"), text)
        self.assertIn("projects-folder/templates/ai_research_template/Figs/.gitkeep has the content of tracked-x.txt", text)


class ExampleCheckTest(unittest.TestCase):
    """The check with the example. Where the source is not a Git checkout with the idea file, the passing case and
    the adopt cases skip with the reason; the case with neither a repository nor a bundle runs anywhere."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="template-check-example-")).resolve()
        self.addCleanup(self._remove, self.tmp)

    @staticmethod
    def _remove(path: Path):
        for dirpath, dirnames, filenames in os.walk(path):
            for name in dirnames + filenames:
                p = os.path.join(dirpath, name)
                if not os.path.islink(p):
                    os.chmod(p, 0o755)
        shutil.rmtree(path)

    def real(self):
        if not os.path.lexists(s.ROOT / ".git"):
            self.skipTest("the source is not a Git checkout")
        if not (s.ROOT / s.IDEA_SOURCE).is_file():
            self.skipTest(f"the source has no {s.IDEA_SOURCE}")

    def bundled_source(self, base: Path) -> Path:
        """A plain-folder source with the check and the idea, and the bundle this checkout builds at the manifest's place."""
        out = self.tmp / "nanochat_cpu.bundle"
        if not out.exists():
            done = subprocess.run([sys.executable, "-I", "-B", str(s.ROOT / s.SCRIPT_REL), "--build-example-bundle", str(out), "--json"],
                                  capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr)
        src = s.make_source(base, extra=(CHECK_REL, s.IDEA_SOURCE))
        shutil.copy2(out, src / s.manifest()["example"]["bundle"])
        return src

    def repository_source(self, base: Path) -> Path:
        """bundled_source made a Git repository in the test's own folder, holding the example's files (read from
        that bundle) committed at the manifest's source path, so a build takes the repository route. The identity
        is on the command line only."""
        src = self.bundled_source(base)
        pg = s.project_git()
        command, reason = pg.locate(src)
        if command is None:
            self.skipTest(f"no Git by project_git's rule ({reason})")
        nw = s.load_module(src / s.SCRIPT_REL, f"new_workspace_check_repo_{id(self)}")
        ex = nw.read_example(s.manifest())
        bundle = src / s.manifest()["example"]["bundle"]
        for rel, data in nw.example_files(nw.read_bundle(bundle.read_bytes(), ex), ex):
            (src / ex.source / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / ex.source / rel).write_bytes(data)
        bundle.unlink()
        for args in (["init", "-q", "--template=", "-b", "main"], ["add", "--", ex.source],
                     ["-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "example"]):
            done = subprocess.run([*command, *args], cwd=src, env=pg.git_env(), capture_output=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
        return src

    def test_the_check_passes_with_the_example(self):
        self.real()
        code, lines, text = check(s.ROOT, self.tmp / "run", "--example", "nanochat_cpu")
        self.assertEqual(code, 0, text)
        self.assertEqual(list(lines), EXAMPLE_NAMES, text)
        self.assertEqual(lines, {name: "OK" for name in EXAMPLE_NAMES} | {"copy-links": "REPORT"}, text)

    def test_an_edition_adopt_would_not_write_fails(self):
        """An edition with a line adopt does not write, and a base stub changed without its edition: each fails."""
        self.real()
        for case, rel in (("an extra line in the edition", "stubs/example/gitignore"), ("a changed base stub", "stubs/gitignore")):
            with self.subTest(case=case):
                base = self.tmp / case.replace(" ", "-")
                src = self.bundled_source(base)
                with open(src / s.TEMPLATE_REL / rel, "a") as handle:
                    handle.write("# a line\n")
                code, lines, text = check(src, base / "run", "--example", "nanochat_cpu")
                self.assertEqual((code, lines.get("adopt")), (1, "FAIL"), text)
                self.assertIn("adopt wrote .gitignore other than its edition", text)

    def test_the_check_judges_by_what_it_computes_itself(self):
        """A done event naming another commit fails build; an object more, let past the builder's own checks,
        fails example-git (its own reading of the objects, and Git's fsck and count); a bundle whose pack the
        bundle-building command damaged (from a source with a repository, so the build itself is whole) fails
        bundle, Git's clone of it among the findings."""
        self.real()
        plant = ('\n\ndef _plant(place):\n'
                 '    body = b"blob 6\\0stray\\n"\n'
                 '    name = hashlib.sha1(body).hexdigest()\n'
                 '    (place / ".git" / "objects" / name[:2]).mkdir(exist_ok=True)\n'
                 '    path = place / ".git" / "objects" / name[:2] / name[2:]\n'
                 '    if not path.exists():\n'
                 '        path.write_bytes(zlib.compress(body))\n\n\n')
        damage = ('\n\ndef _damaged(data, ex):\n'  # the last zlib stream's end zeroed, the pack's SHA-1 taken after
                  '    head = bundle_header(ex.commit)\n'
                  '    pack = data[len(head):-20]\n'
                  '    pack = pack[:-24] + bytes(24)\n'
                  '    return head + pack + hashlib.sha1(pack).digest()\n\n\n')
        cases = {
            "a done event naming another commit": (
                [('done["example"] = {"name": plan.example.name, "commit": plan.example.commit,',
                  'done["example"] = {"name": plan.example.name, "commit": "0" * 40,')], "build", ""),
            "an object more": (
                [("def check_example(place: Path, ex: Example, state: ExampleState) -> None:\n",
                  "def check_example(place: Path, ex: Example, state: ExampleState) -> None:\n    _plant(place)\n    return\n"),
                 ('if __name__ == "__main__":', plant + 'if __name__ == "__main__":')], "example-git", ""),
            "a bundle whose pack is damaged": (  # by the bundle-building command only, in place of its read-back
                [("    example_files(read_bundle(data, ex), ex)  # its own bytes, back through the reader\n",
                  "    data = _damaged(data, ex)\n"),
                 ('if __name__ == "__main__":', damage + 'if __name__ == "__main__":')], "bundle", "git clone of the bundle exit"),
        }
        for case, (edits, name, said) in cases.items():
            with self.subTest(case=case):
                base = self.tmp / case.replace(" ", "-")
                src = self.repository_source(base) if name == "bundle" else self.bundled_source(base)
                script = src / s.SCRIPT_REL
                text = script.read_text(encoding="utf-8")
                for old, new in edits:
                    self.assertEqual(text.count(old), 1, old)
                    text = text.replace(old, new)
                script.write_text(text, encoding="utf-8")
                code, lines, out = check(src, base / "run", "--example", "nanochat_cpu")
                self.assertEqual((code, lines.get(name)), (1, "FAIL"), out)
                self.assertIn(said, out)

    def test_a_git_the_rule_cannot_give_the_bundle_judge_fails_bundle_and_the_run_goes_on(self):
        """bundle_judge's fsck and rev-parse go through guarded_git, which raises LookupError when the rule gives
        no Git: that fails bundle, with the reason, and every later check still runs."""
        self.real()
        cw = s.load_module(s.TEMPLATE / "check_workspace.py", f"check_workspace_judge_rule_{id(self)}")
        printed = io.StringIO()
        with mock.patch.object(cw, "bundle_judge", side_effect=LookupError("no Git by project_git's rule (timed-out)")), \
                redirect_stdout(printed):
            code = cw.main([str(self.tmp / "run"), "--example", "nanochat_cpu"])
        lines = printed.getvalue().splitlines()
        failed = [line for line in lines if line.startswith("FAIL")]
        self.assertEqual((code, lines[-1]), (1, "check: FAILED (1)"), printed.getvalue())
        self.assertEqual(len(failed), 1, printed.getvalue())
        self.assertTrue(failed[0].startswith("FAIL   bundle: ") and failed[0].endswith("no Git by project_git's rule (timed-out)"),
                        failed[0])
        self.assertEqual([line.split()[1].rstrip(":") for line in lines[:-1]], EXAMPLE_NAMES)

    def test_neither_a_repository_nor_a_bundle_fails_and_is_never_skipped(self):
        src = s.make_source(self.tmp, extra=(CHECK_REL,))
        code, lines, text = check(src, self.tmp / "run", "--example", "nanochat_cpu")
        self.assertEqual((code, lines), (1, {"build": "FAIL"}), text)


class TimeoutTest(unittest.TestCase):
    """A program the check starts that passes its deadline fails that check, naming the command and the deadline,
    and the run ends `check: FAILED` with exit 1, never a traceback. The stand-in is the suite's fake Git, first on
    PATH, which sleeps on every command but --version and init; the deadline of the project_git the check loads is
    cut to 1 s. No real Git is made to hang, and subprocess.run kills the fake, which leaves no child."""

    def test_a_git_past_its_deadline_fails_its_check_and_ends_the_run(self):
        if not os.path.lexists(s.ROOT / ".git"):
            self.skipTest("the source is not a Git checkout: own-content, whose Git read is the one made to hang, "
                          "is skipped there")
        tmp = Path(tempfile.mkdtemp(prefix="template-check-timeout-")).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        fake = s.fake_git(tmp / "bin")
        cw = s.load_module(s.TEMPLATE / "check_workspace.py", f"check_workspace_timeout_{id(self)}")
        real_load = cw.load

        def short(path, name):
            module = real_load(path, name)
            if name.startswith("project_git"):
                module.DEADLINE = 1.0
            return module

        printed = io.StringIO()
        env = {"PATH": f"{fake}{os.pathsep}{os.environ.get('PATH', '')}", "FAKE_GIT_MODE": "hang-reads"}
        with mock.patch.dict(os.environ, env), mock.patch.object(cw, "load", side_effect=short), redirect_stdout(printed):
            code = cw.main([str(tmp / "run")])
        lines = printed.getvalue().splitlines()
        failed = [line for line in lines if line.startswith("FAIL")]
        self.assertEqual((code, len(failed), lines[-1]), (1, 1, "check: FAILED (1)"), printed.getvalue())
        self.assertTrue(failed[0].startswith("FAIL   own-content: "), failed[0])
        self.assertIn("ls-files -z --stage -- . passed its 1 s deadline; no check after it ran", failed[0])
        self.assertEqual([line.split()[1].rstrip(":") for line in lines[:-1]], ["build", "markers", "tree", "git-clean", "own-content"])


class GitRuleTest(unittest.TestCase):
    """A Git project_git's rule cannot give fails each check that asks for it, with the rule's reason, and the run
    goes on; own-content is skipped for one reason only, a source that is not a Git checkout."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="template-check-rule-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_a_git_the_rule_cannot_give_fails_own_content_and_the_run_goes_on(self):
        """The reviewer's case, in this process: the fake Git first on PATH runs the real one, except that its
        --version sleeps in the source root only, and the check's project_git gives locate a 1 s deadline. So
        locate(ROOT) answers timed-out while the build's own Git works."""
        if not os.path.lexists(s.ROOT / ".git"):
            self.skipTest("the source is not a Git checkout: own-content is skipped there, by design")
        pg = s.project_git()
        real, reason = pg.locate(s.ROOT)
        if real is None:
            self.skipTest(f"no Git by project_git's rule ({reason})")
        fake = s.fake_git(self.tmp / "bin")
        cw = s.load_module(s.TEMPLATE / "check_workspace.py", f"check_workspace_rule_{id(self)}")
        real_load = cw.load

        def short(path, name):
            module = real_load(path, name)
            if name.startswith("project_git"):
                locate = module.locate
                module.locate = lambda workspace, *args, **kwargs: locate(workspace, *args, **{**kwargs, "deadline": 1.0})
            return module

        printed = io.StringIO()
        env = {"PATH": f"{fake}{os.pathsep}{os.environ.get('PATH', '')}", "FAKE_GIT_MODE": "hang-version-at",
               "FAKE_GIT_AT": str(s.ROOT), "FAKE_GIT_REAL": real[0]}
        with mock.patch.dict(os.environ, env), mock.patch.object(cw, "load", side_effect=short), redirect_stdout(printed):
            code = cw.main([str(self.tmp / "run")])
        text = printed.getvalue()
        lines = text.splitlines()
        self.assertEqual(code, 1, text)
        self.assertIn("FAIL   own-content: no Git by project_git's rule (timed-out)", lines, text)
        self.assertFalse([line for line in lines if line.startswith("SKIP") and "own-content" in line], text)
        self.assertEqual([line for line in lines if line.startswith("FAIL")], ["FAIL   own-content: no Git by project_git's rule (timed-out)"])
        self.assertEqual(lines[-1], "check: FAILED (1)")
        self.assertIn("refresh", lines[-2], "the run did not go on to the checks that need no Git")

    def test_a_source_that_is_not_a_checkout_skips_own_content_and_can_pass(self):
        src = s.make_source(self.tmp, extra=(CHECK_REL,))
        self.assertFalse(os.path.lexists(src / ".git"))
        code, lines, text = check(src, self.tmp / "run")
        self.assertEqual((code, lines.get("own-content")), (0, "SKIP"), text)
        self.assertIn("SKIP   own-content: the source is not a Git checkout", text)
        self.assertIn("check: passed", text)


class BundleJudgeTest(unittest.TestCase):
    """The bundle's second judge, alone: a guarded Git clones the bundle and fscks the clone, so a pack this
    check's own reader never saw is still read (git bundle verify reads only the header)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="template-check-judge-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pg = s.project_git()
        if self.pg.locate(self.tmp)[0] is None:
            self.skipTest("no Git by project_git's rule")
        self.cw = s.load_module(s.TEMPLATE / "check_workspace.py", f"check_workspace_judge_{id(self)}")
        self.nw = s.load_module(s.TEMPLATE / "new_workspace.py", f"new_workspace_judge_{id(self)}")
        ex = self.nw.read_example(s.manifest())
        self.tree, self.commit, objects = self.nw.objects_for({"a.md": b"a\n", "sub/b.md": b"b\n"}, ex)
        self.good = self.nw.write_bundle(self.commit, objects)

    def judge(self, data: bytes, commit: str = None, tree: str = None):
        bundle = self.tmp / f"{len(os.listdir(self.tmp))}.bundle"
        bundle.write_bytes(data)
        return self.cw.bundle_judge(self.pg, bundle, self.tmp / f"clone-{bundle.stem}", commit or self.commit,
                                    tree or self.tree)

    def test_a_good_bundle_passes(self):
        self.assertEqual(self.judge(self.good), [])

    def test_a_damaged_pack_fails(self):
        pack = self.good[len(self.nw.bundle_header(self.commit)):-20]
        damaged = pack[:-24] + bytes(24)  # the last zlib stream's end zeroed; header and SHA-1 consistent
        problems = self.judge(self.nw.bundle_header(self.commit) + damaged + hashlib.sha1(damaged).digest())
        self.assertTrue(problems and problems[0].startswith("git clone of the bundle exit"), problems)

    def test_a_pack_git_stores_but_fsck_refuses_fails(self):
        """A tree out of Git's order: index-pack stores it, and only the fsck checks refuse it (the clone's
        transfer.fsckObjects and the fsck --strict --full after it, each a second layer to the other)."""
        ex = self.nw.read_example(s.manifest())
        blobs = {name: b"%s\n" % name for name in (b"a.md", b"b.md")}
        ids = {name: hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() for name, data in blobs.items()}
        body = b"".join(b"100644 " + name + b"\0" + bytes.fromhex(ids[name]) for name in (b"b.md", b"a.md"))
        tree = hashlib.sha1(b"tree %d\0" % len(body) + body).hexdigest()
        commit_body = self.nw.commit_body(tree, ex)
        commit = hashlib.sha1(b"commit %d\0" % len(commit_body) + commit_body).hexdigest()
        objects = {ids[name]: (b"blob", data) for name, data in blobs.items()}
        objects.update({tree: (b"tree", body), commit: (b"commit", commit_body)})
        problems = self.judge(self.nw.write_bundle(commit, objects), commit, tree)
        self.assertTrue(problems, "a tree out of Git's order passed the judge")

    def test_another_commit_or_tree_fails(self):
        self.assertIn("the bundle's clone is at", " ".join(self.judge(self.good, commit="1" * 40)))
        self.assertIn("the bundle's clone is at", " ".join(self.judge(self.good, tree="1" * 40)))


if __name__ == "__main__":
    unittest.main()
