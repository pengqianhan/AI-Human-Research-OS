"""README.md against the script: the step list, every reason code, and every rule it can give."""

from __future__ import annotations

import re
import unittest

import support as s


class ReadmeTest(unittest.TestCase):
    def setUp(self):
        self.readme = (s.TEMPLATE / "README.md").read_text(encoding="utf-8")
        self.source = (s.TEMPLATE / "new_workspace.py").read_text(encoding="utf-8")
        self.module = s.load_module(s.TEMPLATE / "new_workspace.py", "new_workspace_readme")

    def test_the_step_list_is_the_scripts(self):
        """Changed in stage 2: the row lists the steps without the example, with it, and of the bundle-building command;
        and in stage 3, of the refresh (a dry run stops after `compare`)."""
        row = next(line for line in self.readme.splitlines() if line.startswith("| `step` |"))
        plain, rest = row.split("|")[2].split("one of", 1)[1].split("With `--example`:", 1)
        example, rest = rest.split("The bundle-building command:", 1)
        bundle, refresh = rest.split("The refresh:", 1)
        self.assertEqual(re.findall(r"`([a-z-]+)`", plain), list(self.module.STEPS))
        self.assertEqual(re.findall(r"`([a-z-]+)`", example), list(self.module.EXAMPLE_STEPS))
        self.assertEqual(re.findall(r"`([a-z-]+)`", bundle), list(self.module.BUNDLE_STEPS))
        self.assertEqual(re.findall(r"`([a-z-]+)`", refresh), [*self.module.REFRESH_STEPS, "compare"])

    def test_the_reason_codes_are_the_ones_the_script_can_give(self):
        table = self.readme.split("| Reason | When | Fields |", 1)[1].split("\n\n", 1)[0]
        documented = set(re.findall(r"^\| `([a-z-]+)` \|", table, re.M))
        raised = set(re.findall(r'Refused\("([a-z-]+)"', self.source))
        raised |= set(self.module.GIT_REASONS.values())
        raised |= set(re.findall(r'"reason": "([a-z-]+)"', self.source))
        self.assertEqual(documented, raised)

    def test_every_rule_is_in_its_reasons_list(self):
        """Each rule in the list of the reason that gives it: bad-manifest's list, and bad-source's row."""
        src = self.source
        manifest_rules = set(re.findall(r'Refused\("bad-manifest"[^)]*rule="([a-z-]+)"', src))
        manifest_rules |= set(re.findall(r'return "([a-z-]+)"', src.split("def path_problem", 1)[1].split("\ndef ", 1)[0]))
        source_rules = set(re.findall(r'Refused\("bad-source"[^)]*rule="([a-z-]+)"', src))
        source_rules |= set(re.findall(r'exec_source\(plan, [A-Z_\[\]".a-z/-]+, "([a-z-]+)"', src))
        self.assertTrue({"not-a-name", "link-in-path", "render-input"} <= manifest_rules, manifest_rules)
        self.assertTrue({"git-module", "renderer-module", "render-input", "layout"} <= source_rules, source_rules)
        listed = self.readme.split("The `bad-manifest` rules:", 1)[1].split("\n## ", 1)[0]
        self.assertEqual(set(re.findall(r"^\s*- `([a-z-]+)`", listed, re.M)), manifest_rules)
        row = next(line for line in self.readme.splitlines() if line.startswith("| `bad-source` |"))
        self.assertEqual(set(re.findall(r"\(`([a-z-]+)`\)", row)), source_rules)


if __name__ == "__main__":
    unittest.main()
