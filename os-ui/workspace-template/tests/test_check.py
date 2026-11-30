"""check_workspace.py: it passes on a workspace this source builds, and fails where a check should.
CI runs the check itself too, into the runner's temporary folder."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support as s

CHECK_REL = f"{s.TEMPLATE_REL}/check_workspace.py"
NAMES = ["build", "markers", "tree", "git-clean", "own-content", "stub-links", "copy-links", "git-state", "generator",
         "validate", "paper-wiki", "skills", "read-only"]
EXAMPLE_NAMES = ["build", "bundle", "markers", "tree", "git-clean", "example-git", "own-content", "stub-links", "copy-links",
                 "git-state", "ignored", "generator", "validate", "paper-wiki", "adopt", "skills", "read-only"]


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
        if not (s.ROOT / s.IDEA).is_file():
            self.skipTest(f"the source has no {s.IDEA}")

    def bundled_source(self, base: Path) -> Path:
        """A plain-folder source with the check and the idea, and the bundle this checkout builds at the manifest's place."""
        out = self.tmp / "nanochat_cpu.bundle"
        if not out.exists():
            done = subprocess.run([sys.executable, "-I", "-B", str(s.ROOT / s.SCRIPT_REL), "--build-example-bundle", str(out), "--json"],
                                  capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr)
        src = s.make_source(base, extra=(CHECK_REL, s.IDEA))
        shutil.copy2(out, src / s.manifest()["example"]["bundle"])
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
        fails example-git (its own reading of the objects, and Git's fsck and count)."""
        self.real()
        plant = ('\n\ndef _plant(place):\n'
                 '    body = b"blob 6\\0stray\\n"\n'
                 '    name = hashlib.sha1(body).hexdigest()\n'
                 '    (place / ".git" / "objects" / name[:2]).mkdir(exist_ok=True)\n'
                 '    path = place / ".git" / "objects" / name[:2] / name[2:]\n'
                 '    if not path.exists():\n'
                 '        path.write_bytes(zlib.compress(body))\n\n\n')
        cases = {
            "a done event naming another commit": (
                [('done["example"] = {"name": plan.example.name, "commit": plan.example.commit,',
                  'done["example"] = {"name": plan.example.name, "commit": "0" * 40,')], "build"),
            "an object more": (
                [("def check_example(place: Path, ex: Example, state: ExampleState) -> None:\n",
                  "def check_example(place: Path, ex: Example, state: ExampleState) -> None:\n    _plant(place)\n    return\n"),
                 ('if __name__ == "__main__":', plant + 'if __name__ == "__main__":')], "example-git"),
        }
        for case, (edits, name) in cases.items():
            with self.subTest(case=case):
                base = self.tmp / case.replace(" ", "-")
                src = self.bundled_source(base)
                script = src / s.SCRIPT_REL
                text = script.read_text(encoding="utf-8")
                for old, new in edits:
                    self.assertEqual(text.count(old), 1, old)
                    text = text.replace(old, new)
                script.write_text(text, encoding="utf-8")
                code, lines, out = check(src, base / "run", "--example", "nanochat_cpu")
                self.assertEqual((code, lines.get(name)), (1, "FAIL"), out)

    def test_neither_a_repository_nor_a_bundle_fails_and_is_never_skipped(self):
        src = s.make_source(self.tmp, extra=(CHECK_REL,))
        code, lines, text = check(src, self.tmp / "run", "--example", "nanochat_cpu")
        self.assertEqual((code, lines), (1, {"build": "FAIL"}), text)


if __name__ == "__main__":
    unittest.main()
