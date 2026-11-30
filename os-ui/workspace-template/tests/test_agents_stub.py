"""The workspace edition of AGENTS.md: a stub that keeps the client's three markers true and points only
at what a new workspace holds. Its links and forbidden names are checked with every stub (test_manifest)."""

from __future__ import annotations

import re
import unittest

import support as s

WORKSPACE_TS = s.ROOT / "os-ui" / "client" / "src" / "main" / "workspace.ts"


class AgentsStubTest(unittest.TestCase):
    def setUp(self):
        self.m = s.manifest()
        self.text = (s.TEMPLATE / self.m["stubs"]["files"]["AGENTS.md"]).read_text(encoding="utf-8")

    def test_the_clients_markers_are_all_written(self):
        if not WORKSPACE_TS.is_file():
            self.skipTest("os-ui/client/src/main/workspace.ts is absent")
        found = re.search(r"export const MARKERS = \[([^\]]*)\]", WORKSPACE_TS.read_text(encoding="utf-8"))
        markers = re.findall(r'"([^"]+)"', found.group(1))
        self.assertIn("AGENTS.md", markers)
        written = set(self.m["copies"]["files"]) | set(self.m["stubs"]["files"])
        self.assertEqual([marker for marker in markers if marker not in written], [])
        self.assertEqual(self.m["stubs"]["files"]["AGENTS.md"], "stubs/AGENTS.md")

    def test_it_names_each_of_the_five_skills(self):
        self.assertEqual([name for name in s.FIVE if f"`{name}" not in self.text], [])

    def test_it_names_no_address_and_no_one(self):
        self.assertNotRegex(self.text, r"://|@|github|Human Owner")

    def test_it_differs_from_the_instance_edition(self):
        instance = s.ROOT / "AGENTS.md"
        if instance.is_file():
            self.assertNotEqual(self.text, instance.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
