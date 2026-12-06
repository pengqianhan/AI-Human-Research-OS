"""The template's manifest: what is copied, what is not and why, the builder's entry checks, and the stubs.

Run as CI does: uv run --no-project --python 3.12 -- python -m unittest discover -s os-ui/workspace-template/tests
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import support as s


class CopiesTest(unittest.TestCase):
    """Both directions: every copy is a class B file, and every B file that is not copied is named with a reason."""

    def setUp(self):
        self.m = s.manifest()
        self.copies = self.m["copies"]["files"]
        self.not_copied = s.not_copied(self.m)

    def test_the_example_copies_its_idea_file_and_nothing_else(self):
        """Added in PR 7: a file added to example.copies goes into every workspace with the example, and into the
        installer; only the idea file may be there. Changed in PR 9: from its place in a workspace to its source
        beside the example's folder in this template."""
        self.assertEqual(self.m["example"]["copies"], {s.IDEA: s.IDEA_SOURCE[len(s.TEMPLATE_REL) + 1:]})

    def test_the_lists_are_sorted_and_disjoint(self):
        self.assertEqual(self.copies, sorted(set(self.copies)))
        self.assertEqual(set(self.copies) & set(self.not_copied), set())
        self.assertEqual(len(self.not_copied), len(set(self.not_copied)))

    def test_every_copy_is_a_class_b_file_of_the_kit(self):
        entries = s.kit_b_entries()
        outside = [rel for rel in self.copies if not any(s.kit_matches(e, rel) for e in entries)]
        self.assertEqual(outside, [], "a copy that is not class B in os-build/import/manifest.json")

    def test_every_copy_and_every_named_file_is_tracked(self):
        listing = s.tracked()
        self.assertEqual([rel for rel in self.copies if rel not in listing], [], "a copy Git does not track")
        self.assertEqual([rel for rel in self.not_copied if rel not in listing], [], "a not_copied name Git does not track")

    def test_every_b_file_not_copied_is_named_with_a_reason(self):
        entries = s.kit_b_entries()
        listing = s.tracked()
        b_files = {rel for rel in listing if any(s.kit_matches(e, rel) for e in entries)}
        self.assertEqual(sorted(b_files - set(self.copies) - set(self.not_copied)), [],
                         "a class B file that is neither copied nor named under not_copied")
        for group in self.m["not_copied"]["groups"]:
            self.assertTrue(group["reason"].strip())

    def test_tracked_files_under_each_copied_folder_are_classed(self):
        listing = s.tracked()
        named = set(self.copies) | set(self.not_copied)
        for folder in self.m["copied_folders"]["folders"]:
            self.assertTrue(folder.endswith("/"))
            with self.subTest(folder=folder):
                git = {rel for rel in listing if rel.startswith(folder)}
                ours = {rel for rel in named if rel.startswith(folder)}
                self.assertTrue(git, "a copied folder Git tracks nothing in")
                self.assertEqual(sorted(git - ours), [], "tracked here, but neither a copy nor named under not_copied")
                self.assertEqual(sorted(ours - git), [], "named here, but not tracked")

    def test_the_five_skills_are_copied_whole(self):
        listing = s.tracked()
        for name in s.FIVE:
            folder = f"research-skills-hub/open-paper-skills/{name}/"
            with self.subTest(skill=name):
                self.assertIn(folder, self.m["copied_folders"]["folders"])
                self.assertEqual(sorted(rel for rel in listing if rel.startswith(folder) and rel not in self.copies), [],
                                 "a file of a shipped skill that is not copied: the five skills go whole, tests included")

    def test_copied_executables_keep_their_mode_in_the_source(self):
        listing = s.tracked()
        for rel in self.copies:
            with self.subTest(rel=rel):
                self.assertEqual(listing[rel][0] == "100755", bool(os.stat(s.ROOT / rel).st_mode & 0o100))


class EntryCheckTest(unittest.TestCase):
    """The builder reads only its own source: each refused entry, and the layout rule."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="template-entries-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.src = s.make_source(self.tmp)
        self.script = self.src / s.SCRIPT_REL

    def plan(self):
        module = s.load_module(self.script, f"new_workspace_{id(self)}")
        return module, module.read_plan(self.script)

    def refused(self, change=None, setup=None):
        if change:
            s.edit_manifest(self.src, change)
        if setup:
            setup()
        module = s.load_module(self.script, f"new_workspace_{id(self)}")
        with self.assertRaises(module.Refused) as caught:
            module.read_plan(self.script)
        return caught.exception.reason, caught.exception.detail

    def swap_copy(self, old, new):
        def change(data):
            files = data["copies"]["files"]
            files[files.index(old)] = new
        return change

    def test_the_source_as_given_is_accepted(self):
        _, plan = self.plan()
        self.assertEqual(plan.root, self.src.resolve())
        self.assertEqual(len(plan.copies), len(s.manifest()["copies"]["files"]))

    def test_an_absolute_entry_is_refused(self):
        inside = str(self.src.resolve() / "os-harness" / "core.py")  # inside the source, so only this rule refuses it
        reason, detail = self.refused(self.swap_copy("os-harness/core.py", inside))
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "absolute"))

    def test_an_entry_with_dotdot_is_refused(self):
        reason, detail = self.refused(self.swap_copy("os-harness/core.py", "os-harness/../os-harness/core.py"))
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "dotdot"))

    def test_an_entry_resolving_outside_the_source_is_refused(self):
        def setup():
            outside = self.tmp / "elsewhere"
            shutil.move(str(self.src / "os-harness"), outside)
            os.symlink(outside, self.src / "os-harness")  # a folder link: no entry is itself a link
        reason, detail = self.refused(setup=setup)
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "outside"))
        self.assertTrue(detail["entry"].startswith("os-harness/"))

    def test_an_entry_through_a_sibling_whose_name_starts_with_the_roots_is_outside(self):
        def setup():
            sibling = self.tmp / (self.src.name + "-evil")  # "source-evil" begins with "source"
            sibling.mkdir()
            shutil.move(str(self.src / "os-harness"), sibling / "os-harness")
            os.symlink(sibling / "os-harness", self.src / "os-harness")
        reason, detail = self.refused(setup=setup)
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "outside"))

    def test_an_entry_through_a_folder_link_inside_the_root_is_refused(self):
        def setup():
            shutil.move(str(self.src / "os-harness"), self.src / "os-harness-real")
            os.symlink("os-harness-real", self.src / "os-harness")  # elsewhere inside the source
        reason, detail = self.refused(setup=setup)
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "link-in-path"))
        self.assertTrue(detail["entry"].startswith("os-harness/"))

    def test_destinations_differing_only_by_case_are_duplicates(self):
        reason, detail = self.refused(lambda data: data["links"]["files"].update(
            {".claude/skills/Paper-Search": "../../research-skills-hub/open-paper-skills/paper-search"}))
        self.assertEqual((reason, detail["rule"], detail["entry"]), ("bad-manifest", "duplicate", ".claude/skills/Paper-Search"))

    def test_a_name_outside_the_ascii_set_or_ending_with_a_dot_is_refused(self):
        greek = ("ideas/\u1fb7.md", "ideas/\u0391\u0342\u0345.md")  # a pair a case-folding volume merges
        cases = {
            "non-ascii stub": lambda data: data["stubs"]["files"].update({"ideas/caf\u00e9.md": "stubs/ideas/log.md"}),
            "the reviewer's Greek pair": lambda data: data["stubs"]["files"].update({g: "stubs/ideas/log.md" for g in greek}),
            "trailing dot": lambda data: data["copies"]["files"].__setitem__(
                data["copies"]["files"].index("os-harness/core.py"), "os-harness/core.py."),
            "a tilde": lambda data: data["stubs"]["files"].update({"ideas/notes~.md": "stubs/ideas/log.md"}),
            "a space": lambda data: data["stubs"]["files"].update({"ideas/my notes.md": "stubs/ideas/log.md"}),
            "a stub source": lambda data: data["stubs"]["files"].update({"ideas/x.md": "stubs/ideas/l\u00f6g.md"}),
        }
        for name, change in cases.items():
            with self.subTest(case=name):
                shutil.copy2(s.TEMPLATE / "manifest.json", self.src / s.TEMPLATE_REL / "manifest.json")
                reason, detail = self.refused(change)
                self.assertEqual((reason, detail["rule"]), ("bad-manifest", "not-a-name"))

    def test_a_windows_device_name_is_refused_in_any_case_with_any_extension(self):
        for name in ("con.md", "NUL", "aux.txt", "com1", "lpt9.json", "COM0", "Prn.tar.gz"):
            with self.subTest(name=name):
                shutil.copy2(s.TEMPLATE / "manifest.json", self.src / s.TEMPLATE_REL / "manifest.json")
                reason, detail = self.refused(lambda data: data["stubs"]["files"].update({f"ideas/{name}": "stubs/ideas/log.md"}))
                self.assertEqual((reason, detail["rule"]), ("bad-manifest", "not-a-name"))
        module = s.load_module(s.TEMPLATE / "new_workspace.py", "new_workspace_devices")
        for fine in ("console.md", "nullable.json", "com10", "lpt.md", "auxiliary"):
            with self.subTest(fine=fine):
                self.assertIsNone(module.path_problem(f"ideas/{fine}"))

    def test_a_link_target_outside_the_ascii_set_is_refused(self):
        reason, detail = self.refused(lambda data: data["links"]["files"].update(
            {".claude/skills/paper-search": "../../research-skills-hub/open-paper-skills/paper-se\u0430rch"}))
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "link-target"))

    def test_every_shipped_name_fits_the_set(self):
        module = s.load_module(s.TEMPLATE / "new_workspace.py", "new_workspace_names")
        m = s.manifest()
        names = [*m["copies"]["files"], *m["stubs"]["files"], *m["stubs"]["files"].values(), *m["links"]["files"],
                 *m["generated"]["files"], *s.not_copied(m)]
        self.assertEqual([n for n in names if module.path_problem(n)], [])
        self.assertEqual([t for t in m["links"]["files"].values() if module.path_problem(t.replace("../", ""))], [])

    def test_a_path_inside_a_link_spelled_in_another_case_is_refused(self):
        """The reviewer's four links: on a case-folding volume `.claude/Skills` is `.claude/skills`, so the
        links below it would be made through a link, and could lead out of the build folder."""
        def change(data):
            data["links"]["files"] = {
                ".claude/Skills": "../research-skills-hub/open-paper-skills",
                ".claude/skills/paper-search": "../../research-skills-hub/open-paper-skills/paper-search",
                ".agents/Skills": "../research-skills-hub",
                ".agents/skills/open-paper-skills/x": "../../../research-skills-hub/open-paper-skills/project-dispatch",
            }
        reason, detail = self.refused(change)
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "file-and-folder"))
        self.assertIn(detail["entry"], (".agents/Skills", ".claude/Skills"))

    def test_a_link_target_in_another_case_is_refused(self):
        reason, detail = self.refused(lambda data: data["links"]["files"].update(
            {".claude/skills/paper-search": "../../Research-Skills-Hub/open-paper-skills/paper-search"}))
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "link-target"))

    def test_an_entry_that_is_a_link_is_refused(self):
        def setup():
            path = self.src / "os-harness" / "core.py"
            path.unlink()
            os.symlink("harness.py", path)  # inside the source, so only this rule refuses it
        reason, detail = self.refused(setup=setup)
        self.assertEqual((reason, detail["rule"], detail["entry"]), ("bad-manifest", "link", "os-harness/core.py"))

    def test_a_missing_copy_is_refused(self):
        reason, detail = self.refused(setup=lambda: (self.src / "os-harness" / "core.py").unlink())
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "missing"))

    def test_a_copy_that_is_a_folder_is_refused(self):
        def setup():
            (self.src / "os-harness" / "core.py").unlink()
            (self.src / "os-harness" / "core.py").mkdir()
        reason, detail = self.refused(setup=setup)
        self.assertEqual((reason, detail["rule"], detail["entry"]), ("bad-manifest", "not-a-file", "os-harness/core.py"))

    def test_a_path_that_is_not_plain_names_is_refused(self):
        for bad in ("os-harness\\core.py", "os-harness//core.py", "./os-harness/core.py", ""):
            with self.subTest(path=bad):
                shutil.copy2(s.TEMPLATE / "manifest.json", self.src / s.TEMPLATE_REL / "manifest.json")
                reason, detail = self.refused(self.swap_copy("os-harness/core.py", bad))
                self.assertEqual((reason, detail["rule"]), ("bad-manifest", "not-a-path"))

    def test_a_file_both_copied_and_not_copied_is_refused(self):
        reason, detail = self.refused(lambda data: data["not_copied"]["groups"][0]["files"].append("os-harness/core.py"))
        self.assertEqual((reason, detail["rule"], detail["entry"]), ("bad-manifest", "copied-and-not-copied", "os-harness/core.py"))

    def test_a_generated_file_needs_a_known_renderer_that_is_copied(self):
        reason, detail = self.refused(lambda data: data["generated"]["files"].update({"memory/report.html": "?"}))
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "no-renderer"))
        shutil.copy2(s.TEMPLATE / "manifest.json", self.src / s.TEMPLATE_REL / "manifest.json")
        renderer = "research-skills-hub/open-paper-skills/paper-wiki-manager/scripts/generate_viz.py"
        reason, detail = self.refused(lambda data: data["copies"]["files"].remove(renderer))
        self.assertEqual((reason, detail["rule"], detail["entry"]), ("bad-manifest", "renderer-not-copied", renderer))

    def test_a_section_of_the_wrong_shape_is_refused(self):
        reason, detail = self.refused(lambda data: data["copies"].update({"files": "os-harness/"}))
        self.assertEqual((reason, detail["rule"], detail["entry"]), ("bad-manifest", "shape", "copies"))

    def test_a_manifest_of_another_format_is_refused(self):
        module = s.load_module(self.script, f"new_workspace_format_{id(self)}")
        s.edit_manifest(self.src, lambda data: data.update({"format": 2}))
        with self.assertRaises(module.Refused) as caught:
            module.read_plan(self.script)
        self.assertEqual((caught.exception.reason, caught.exception.detail["rule"]), ("bad-source", "manifest"))

    def test_a_stub_source_outside_the_template_is_refused(self):
        def change(data):
            data["stubs"]["files"]["inbox/index.md"] = "../../os-harness/core.py"
        reason, detail = self.refused(change)
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "dotdot"))

    def test_a_git_path_is_refused_as_source_and_as_destination(self):
        for change in (self.swap_copy("os-harness/core.py", ".git/config"),
                       lambda data: data["stubs"]["files"].update({"os-harness/.Git/hooks/post-commit": "stubs/gitignore"})):
            with self.subTest(change=change):
                shutil.copy2(s.TEMPLATE / "manifest.json", self.src / s.TEMPLATE_REL / "manifest.json")
                reason, detail = self.refused(change)
                self.assertEqual((reason, detail["rule"]), ("bad-manifest", "git-path"))

    def test_a_destination_leaving_the_workspace_is_refused(self):
        reason, detail = self.refused(lambda data: data["stubs"]["files"].update({"../escape.md": "stubs/gitignore"}))
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "dotdot"))

    def test_a_destination_written_twice_is_refused(self):
        reason, detail = self.refused(lambda data: data["stubs"]["files"].update({"os-harness/core.py": "stubs/gitignore"}))
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "duplicate"))

    def test_a_file_inside_a_link_is_refused(self):
        def change(data):
            data["stubs"]["files"][".claude/skills/paper-search/extra.md"] = "stubs/gitignore"
        reason, detail = self.refused(change)
        self.assertEqual((reason, detail["rule"], detail["entry"]), ("bad-manifest", "file-and-folder", ".claude/skills/paper-search"))

    def test_a_link_to_anything_but_a_folder_of_copies_is_refused(self):
        for target in ("../../../../outside", "/etc", "../../memory", "../../research-skills-hub/open-paper-skills/../x"):
            with self.subTest(target=target):
                shutil.copy2(s.TEMPLATE / "manifest.json", self.src / s.TEMPLATE_REL / "manifest.json")
                reason, detail = self.refused(lambda data: data["links"]["files"].update({".claude/skills/paper-search": target}))
                self.assertEqual((reason, detail["rule"]), ("bad-manifest", "link-target"))

    def test_an_example_section_of_the_wrong_shape_is_refused_even_without_the_example(self):
        """Replaces stage 1's test that refused any example: the section is now read, by its shape alone, always."""
        cases = {
            "no section": lambda data: data.pop("example"),
            "a short commit": lambda data: data["example"].update({"commit": "d38c161"}),
            "an author without an address": lambda data: data["example"].update({"author": "Someone"}),
            "a date that is not seconds and a zone": lambda data: data["example"].update({"date": "2026-11-26"}),
            "copies not a map": lambda data: data["example"].update({"copies": "ideas/x.md"}),
            "copies a list as before PR 9": lambda data: data["example"].update({"copies": ["ideas/x.md"]}),
        }
        for name, change in cases.items():
            with self.subTest(case=name):
                self.src = s.make_source(self.tmp / name.replace(" ", "-"))
                self.script = self.src / s.SCRIPT_REL
                reason, detail = self.refused(change)
                self.assertEqual((reason, detail["entry"], detail["rule"]), ("bad-manifest", "example", "shape"))
        self.src = s.make_source(self.tmp / "path")
        self.script = self.src / s.SCRIPT_REL
        reason, detail = self.refused(lambda data: data["example"].update({"path": "../elsewhere"}))
        self.assertEqual((reason, detail["rule"]), ("bad-manifest", "dotdot"))

    def test_the_example_files_are_not_read_without_the_example(self):
        """A source with none of the example's files (this one has only the manifest's copies and the template's
        own files) builds a plan without it; asking for the example there is refused as a missing copy, named by
        its source (changed in PR 9: the source is no longer the copy's own path)."""
        self.assertFalse((self.src / s.IDEA_SOURCE).exists())
        _, plan = self.plan()
        self.assertIsNone(plan.example)
        module = s.load_module(self.script, f"new_workspace_ex_{id(self)}")
        with self.assertRaises(module.Refused) as caught:
            module.read_plan(self.script, "nanochat_cpu")
        self.assertEqual((caught.exception.reason, caught.exception.detail), ("bad-manifest", {"entry": s.IDEA_SOURCE, "rule": "missing"}))
        with self.assertRaises(module.Refused) as caught:
            module.read_plan(self.script, "another")
        self.assertEqual(caught.exception.reason, "unknown-example")

    def test_an_edition_must_replace_a_stub_and_the_example_folder_must_hold_nothing_else(self):
        (self.src / s.IDEA_SOURCE).parent.mkdir()
        shutil.copy2(s.ROOT / "os-ui/workspace-template/stubs/ideas/log.md", self.src / s.IDEA_SOURCE)  # any file will do here

        def check(change, rule, entry):
            s.edit_manifest(self.src, change)
            module = s.load_module(self.script, f"new_workspace_ed_{id(self)}_{rule}")
            with self.assertRaises(module.Refused) as caught:
                module.read_plan(self.script, "nanochat_cpu")
            self.assertEqual((caught.exception.reason, caught.exception.detail), ("bad-manifest", {"entry": entry, "rule": rule}))

        original = s.manifest()["example"]
        check(lambda data: data["example"]["stubs"].update({"memory/other.md": "stubs/example/memory/MEMORY.md"}),
              "edition-not-a-stub", "memory/other.md")
        check(lambda data: data["example"].update({"stubs": original["stubs"], "path": "projects-folder/templates"}),
              "file-and-folder", "projects-folder/templates")

    def test_an_example_copy_at_a_path_the_workspace_already_gets_is_refused(self):
        """Added in PR 9: an example's copy is written as a stub is, from its source in this folder, so one at the
        path of a stub, of a stub its edition replaces, or of a copy is refused as a duplicate, never written over it."""
        (self.src / s.IDEA_SOURCE).parent.mkdir()
        shutil.copy2(s.ROOT / "os-ui/workspace-template/stubs/ideas/log.md", self.src / s.IDEA_SOURCE)  # any file will do here
        source = s.IDEA_SOURCE[len(s.TEMPLATE_REL) + 1:]
        for dest in ("ideas/log.md", "ideas/index.md", "os-harness/core.py"):
            with self.subTest(dest=dest):
                s.edit_manifest(self.src, lambda data: data["example"].update({"copies": {dest: source}}))
                module = s.load_module(self.script, f"new_workspace_dup_{id(self)}_{dest.replace('/', '_')}")
                with self.assertRaises(module.Refused) as caught:
                    module.read_plan(self.script, "nanochat_cpu")
                self.assertEqual((caught.exception.reason, caught.exception.detail), ("bad-manifest", {"entry": dest, "rule": "duplicate"}))

    def test_a_script_outside_os_ui_workspace_template_refuses(self):
        moved = self.tmp / "elsewhere" / "workspace-template"
        moved.parent.mkdir()
        shutil.copytree(self.src / s.TEMPLATE_REL, moved)
        module = s.load_module(moved / "new_workspace.py", f"new_workspace_moved_{id(self)}")
        with self.assertRaises(module.Refused) as caught:
            module.read_plan(moved / "new_workspace.py")
        self.assertEqual((caught.exception.reason, caught.exception.detail["rule"]), ("bad-source", "layout"))


class StubTest(unittest.TestCase):
    def setUp(self):
        self.m = s.manifest()
        self.stubs = {dest: (s.TEMPLATE / src).read_bytes() for dest, src in self.m["stubs"]["files"].items()}

    def test_every_stub_file_is_named_and_every_named_stub_exists(self):
        """Changed in stage 2: the example's stub editions are named under example.stubs."""
        on_disk = {p.relative_to(s.TEMPLATE).as_posix() for p in (s.TEMPLATE / "stubs").rglob("*") if p.is_file()}
        self.assertEqual(on_disk, set(self.m["stubs"]["files"].values()) | set(self.m["example"]["stubs"].values()))

    def test_no_stub_has_the_content_of_a_file_tracked_outside_this_folder(self):
        """Changed in PR 7: a stub of whitespace only is exempt, as in check_workspace.py's own-content: it carries no
        one's content (the project template's .gitkeep placeholders hold one newline, as other tracked files do)."""
        listing = s.tracked()
        theirs = {}
        for rel, (_mode, oid) in listing.items():
            if not rel.startswith(s.TEMPLATE_REL + "/"):
                theirs.setdefault(oid, rel)
        for dest, data in self.stubs.items():
            if not data.strip():
                continue
            with self.subTest(stub=dest):
                self.assertNotIn(s.blob_id(data), theirs, f"same content as {theirs.get(s.blob_id(data))}")

    def test_a_stub_for_a_file_not_copied_has_that_files_bytes(self):
        """Added in PR 7: the project template's three .gitkeep placeholders are not copied (the desktop installer's
        folder copy drops any file of that name) but each reaches a workspace as a stub of its source's bytes."""
        not_copied = set(s.not_copied(self.m))
        standing = {dest: data for dest, data in self.stubs.items() if dest in not_copied}
        template = "projects-folder/templates/ai_research_template"
        self.assertEqual(sorted(standing), [f"{template}/Code/.gitkeep", f"{template}/Code/Datasets/.gitkeep", f"{template}/Figs/.gitkeep"])
        for dest, data in standing.items():
            with self.subTest(stub=dest):
                self.assertEqual(data, (s.ROOT / dest).read_bytes())

    def test_no_file_a_workspace_gets_from_this_folder_has_a_name_a_packager_drops(self):
        """Added in PR 7: electron-builder's folder copy drops files named .gitkeep or .DS_Store, so none may be a
        source the installer carries (the desktop client's installer check holds the same rule)."""
        sources = [*self.m["copies"]["files"], *self.m["example"]["copies"].values(), *self.m["stubs"]["files"].values(),
                   *self.m["example"]["stubs"].values()]
        self.assertEqual([rel for rel in sources if rel.split("/")[-1] in (".gitkeep", ".DS_Store")], [])

    def test_stub_links_resolve_inside_the_new_workspace(self):
        paths = s.workspace_paths(self.m)
        for dest, data in self.stubs.items():
            if dest.endswith(".md"):
                with self.subTest(stub=dest):
                    self.assertEqual(s.dangling(dest, data.decode("utf-8"), paths), [])

    def test_stubs_name_nothing_a_new_workspace_lacks(self):
        forbidden = ["human/", "HANDOFF.md", "FILETREE.md", "verify.sh", "os-build/", "docs/", "CONTEXT.md"]
        hub = s.ROOT / "research-skills-hub"
        others = sorted({p.parent.name for p in hub.glob("*/*/SKILL.md")} - set(s.FIVE) - {"uv"}) if hub.is_dir() else []
        for dest, data in self.stubs.items():
            text = data.decode("utf-8")
            with self.subTest(stub=dest):
                self.assertEqual([word for word in forbidden if word in text], [])
                self.assertEqual([name for name in others if re.search(rf"`{re.escape(name)}`|/{re.escape(name)}/", text)], [])

    def test_the_kit_rehearsal_stubs_have_the_same_shape(self):
        """The template's stubs are the source of truth for a workspace's shape; the import kit's rehearsal
        stubs (a placeholder workspace with the example) must keep the same headings, tables, and defaults."""
        kit = s.KIT / "rehearsal-workspace"
        if not kit.is_dir():
            self.skipTest("os-build/import/rehearsal-workspace/ is absent (the import kit stays in the workspace repository)")
        kit_stubs = {p.relative_to(kit).as_posix(): p.read_text(encoding="utf-8") for p in kit.rglob("*") if p.is_file()}
        ours = {dest: data.decode("utf-8") for dest, data in self.stubs.items()}
        self.assertEqual(sorted(set(kit_stubs) - set(ours)), [], "a kit stub with no template stub")

        def headings(text, marks="#"):
            return [line for line in text.splitlines() if re.match(rf"^{marks} ", line)]

        def table_heads(text):
            lines = text.splitlines()
            return [(lines[i], lines[i + 1]) for i in range(len(lines) - 1)
                    if lines[i].startswith("|") and re.match(r"^\|(---\|)+$", lines[i + 1])]

        def policy(text):
            section = text.split("## Research Policy", 1)[1].split("\n## ", 1)[0]
            return [tuple(cell.strip() for cell in line.split("|")[1:3]) for line in section.splitlines()[4:] if line.startswith("|")]

        mem_kit, mem_ours = kit_stubs["memory/MEMORY.md"], ours["memory/MEMORY.md"]
        self.assertEqual(headings(mem_ours, "##"), headings(mem_kit, "##"))
        self.assertEqual(table_heads(mem_ours), table_heads(mem_kit))
        self.assertEqual(policy(mem_ours), policy(mem_kit))
        self.assertEqual(json.loads(ours["memory/paper-sources.json"]), json.loads(kit_stubs["memory/paper-sources.json"]))
        self.assertEqual(headings(ours["projects-folder/index.md"]), headings(kit_stubs["projects-folder/index.md"]))
        for rel in kit_stubs:
            if rel.startswith("paper-wiki/"):
                with self.subTest(stub=rel):
                    self.assertEqual(headings(ours[rel], "#{1,2}"), headings(kit_stubs[rel], "#{1,2}"))
                    self.assertEqual(s.relative_links(ours[rel]), s.relative_links(kit_stubs[rel]))


if __name__ == "__main__":
    unittest.main()
