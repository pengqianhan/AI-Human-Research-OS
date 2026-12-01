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


def check(source: Path, folder: Path):
    done = subprocess.run([sys.executable, "-I", "-B", str(source / CHECK_REL), str(folder)],  # as CI starts it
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


if __name__ == "__main__":
    unittest.main()
