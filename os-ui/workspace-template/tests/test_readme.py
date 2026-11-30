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
        row = next(line for line in self.readme.splitlines() if line.startswith("| `step` |"))
        self.assertEqual(re.findall(r"`([a-z-]+)`", row.split("|")[2].split("one of", 1)[1]), list(self.module.STEPS))

    def test_the_reason_codes_are_the_ones_the_script_can_give(self):
        table = self.readme.split("| Reason | When | Fields |", 1)[1].split("\n\n", 1)[0]
        documented = set(re.findall(r"^\| `([a-z-]+)` \|", table, re.M))
        raised = set(re.findall(r'Refused\("([a-z-]+)"', self.source))
        raised |= set(self.module.GIT_REASONS.values())
        raised |= set(re.findall(r'"reason": "([a-z-]+)"', self.source))
        self.assertEqual(documented, raised)

    def test_every_rule_the_script_can_give_is_documented(self):
        rules = set(re.findall(r'rule="([a-z-]+)"', self.source))
        rules |= set(re.findall(r'return "([a-z-]+)"', self.source.split("def path_problem", 1)[1].split("\ndef ", 1)[0]))
        rules |= set(re.findall(r'exec_source\(plan, [A-Z_\[\]".a-z/-]+, "([a-z-]+)"', self.source))
        self.assertTrue({"git-module", "renderer-module", "link-in-path"} <= rules, rules)
        missing = sorted(rule for rule in rules if f"`{rule}`" not in self.readme)
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
