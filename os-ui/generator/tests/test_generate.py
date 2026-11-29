"""The generator on a workspace built in a temporary folder at run time.

Each case copies generate.py and the skills installer's script and target table
into a fresh folder, writes the rest as literals, and runs the generator there
as a subprocess with a throwaway HOME and USERPROFILE. Nothing is read from
this checkout's own workspace files, so the tests pass in a tree without them.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
GENERATOR = HERE.parent / "generate.py"
ROOT = HERE.parents[2]
INSTALLER = Path("research-skills-hub/open-paper-skills/research-skill-installer")
INSTALLER_FILES = ["scripts/install_research_skill.py", "assets/targets.toml"]

EMPTY_WARNING = "[generator] warning: portfolio has 0 rows"
MEMORY = (
    "# Memory\n\n"
    "## Active Projects\n\n"
    "| Project | Path | Owner | Stage | Priority | Status | Evaluator | Next action |\n"
    "|---|---|---|---|---|---|---|---|\n"
)
ROW = "| demo | [projects-folder/demo/](../projects-folder/demo/) | human | probe | P1 | active | none | start |\n"
SKILL = "---\nname: example\ndescription: An example skill for the generator's tests.\n---\n"


class GeneratorWorkspaceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "home"
        self.home.mkdir()
        self.ws = Path(tmp.name) / "workspace"

    def build(self, *, rows: str = "", skill: bool = True, memory: str | None = MEMORY) -> None:
        """The smallest workspace the generator passes on.

        AGENTS.md marks the root; the installer must load and list its targets;
        validation needs one hub skill and memory/MEMORY.md with its Active
        Projects table (`memory=None` leaves the file out). Everything else the
        generator reads (projects-folder/, HANDOFF.md, the policy and decisions
        sections) is only warned about when absent.
        """
        (self.ws / "os-ui" / "generator").mkdir(parents=True)
        shutil.copy2(GENERATOR, self.ws / "os-ui" / "generator" / "generate.py")
        (self.ws / "AGENTS.md").write_text("# Test workspace\n", encoding="utf-8")
        for rel in INSTALLER_FILES:
            dest = self.ws / INSTALLER / rel
            dest.parent.mkdir(parents=True)
            shutil.copy2(ROOT / INSTALLER / rel, dest)
        if skill:
            skill_dir = self.ws / "research-skills-hub" / "open-paper-skills" / "example"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(SKILL, encoding="utf-8")
        if memory is not None:
            (self.ws / "memory").mkdir()
            (self.ws / "memory" / "MEMORY.md").write_text(memory + rows, encoding="utf-8")

    def run_generator(self) -> subprocess.CompletedProcess[str]:
        env = {k: v for k, v in os.environ.items() if k not in ("CODEX_HOME", "CLAUDE_CONFIG_DIR")}
        env["HOME"] = env["USERPROFILE"] = str(self.home)
        return subprocess.run(
            [sys.executable, str(self.ws / "os-ui" / "generator" / "generate.py")],
            cwd=self.ws,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )

    def snapshot(self) -> dict:
        path = self.ws / "os-ui" / "frontend" / "public" / "state.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_empty_portfolio_warns_and_passes(self):
        self.build(rows="")
        result = self.run_generator()
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn(EMPTY_WARNING, result.stderr)
        self.assertNotIn("[validate] FAIL", result.stderr)
        self.assertIn("[validate] PASS", result.stdout)
        state = self.snapshot()
        self.assertEqual(state["portfolio"], [])
        # The global targets resolve under the throwaway home, not the real one.
        global_targets = [t for t in state["store"]["targets"] if t["scope"] == "global"]
        self.assertTrue(global_targets)
        for target in global_targets:
            self.assertTrue(Path(target["path"]).is_relative_to(self.home), target["path"])

    def test_one_row_passes_as_before(self):
        self.build(rows=ROW)
        result = self.run_generator()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn(EMPTY_WARNING, result.stderr)
        self.assertIn("[validate] PASS", result.stdout)
        portfolio = self.snapshot()["portfolio"]
        self.assertEqual([row["project"] for row in portfolio], ["demo"])
        self.assertEqual(portfolio[0]["path"], "projects-folder/demo/")

    def assert_portfolio_unreadable(self, reason: str) -> None:
        result = self.run_generator()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f"[validate] FAIL: {reason}, so the portfolio cannot be read", result.stderr)
        self.assertNotIn(EMPTY_WARNING, result.stderr)

    def test_memory_without_the_table_fails(self):
        # A malformed workspace, not an empty one: no Active Projects section.
        self.build(memory="# Memory\n\nNo table here.\n")
        self.assert_portfolio_unreadable("memory/MEMORY.md has no '## Active Projects' table")

    def test_heading_without_a_table_fails(self):
        self.build(memory="# Memory\n\n## Active Projects\n\nNone yet.\n")
        self.assert_portfolio_unreadable("memory/MEMORY.md has no '## Active Projects' table")

    def test_memory_absent_fails(self):
        self.build(memory=None)
        self.assert_portfolio_unreadable("memory/MEMORY.md not found")

    def test_no_hub_skill_still_fails(self):
        # The other rules stay: "no hub skills found" still fails validation.
        self.build(rows=ROW, skill=False)
        result = self.run_generator()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("[validate] FAIL: no hub skills found", result.stderr)


if __name__ == "__main__":
    unittest.main()
