"""The two source files new_workspace.py executes, project_git.py and generate_viz.py: each read once,
compiled, and executed in its process (never an import loader, never bytecode), each copied from those same
bytes, and viz.html rendered in that process. No program is started from the build folder, and no child
Python at all. Every generate_viz.py name used is pinned by name and call shape."""

from __future__ import annotations

import importlib.util
import inspect
import io
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import support as s

RENDERER = "research-skills-hub/open-paper-skills/paper-wiki-manager/scripts/generate_viz.py"
GIT_MODULE = "research-skills-hub/open-paper-skills/research-project-manager/scripts/project_git.py"
USED = {"_walk_concepts", "_build_graph", "_load_localized_notes", "_render_html"}


class RendererNamesTest(unittest.TestCase):
    """Each name new_workspace.py takes from generate_viz.py, and the chain it copies, by name and call shape."""

    @classmethod
    def setUpClass(cls):
        cls.viz = s.load_module(s.ROOT / RENDERER, "generate_viz_for_template_checks")
        cls.nw = s.load_module(s.TEMPLATE / "new_workspace.py", "new_workspace_render_names")

    def shape(self, name, *params):
        thing = getattr(self.viz, name, None)
        if thing is None:
            self.fail(f"generate_viz.{name} is gone; new_workspace.py calls it")
        got = list(inspect.signature(thing).parameters)
        if got[: len(params)] != list(params):
            self.fail(f"generate_viz.{name} changed its call shape: new_workspace.py passes {params}, it now takes {got}")

    def test_the_script_uses_exactly_the_names_pinned_here(self):
        text = (s.TEMPLATE / "new_workspace.py").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"\bviz\.([A-Za-z_]\w*)\(", text)), USED)  # calls, not "viz.html"
        self.assertEqual(set(self.nw.RENDERER_NAMES), USED)

    def test_the_functions_keep_their_call_shapes(self):
        self.shape("_walk_concepts", "bundle_root")
        self.shape("_build_graph", "concepts")
        self.shape("_load_localized_notes", "bundle_root")
        self.shape("_render_html", "bundle_name", "graph")
        self.shape("generate_visualization", "bundle_root", "out_path")

    def test_the_chain_is_still_the_one_generate_visualization_runs(self):
        body = inspect.getsource(self.viz.generate_visualization)
        for call in ("_walk_concepts(bundle_root)", "_build_graph(concepts)", '_load_localized_notes(',
                     '_render_html(name, graph)', 'write_text(html, encoding="utf-8")'):
            self.assertIn(call, body, f"generate_visualization no longer calls {call}; new_workspace.render copies its chain")

    def test_the_bundle_name_is_the_one_main_uses(self):
        main = inspect.getsource(self.viz.main)
        found = re.search(r'"--bundle-name",\s*default="([^"]*)"', main)
        self.assertIsNotNone(found, "generate_viz.main no longer has --bundle-name with a default")
        self.assertEqual(found.group(1), self.nw.BUNDLE_NAME)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="template-render-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src = s.make_source(self.tmp)
        self.out = self.tmp / "out"
        self.out.mkdir()
        self.fake = s.fake_git(self.tmp / "fake-bin")
        self.marker = self.tmp / "RAN"

    def module(self):
        return s.load_module(self.src / s.SCRIPT_REL, f"new_workspace_render_{id(self)}")

    def in_process(self, module, target, env=None):
        buffer = io.StringIO()
        env = {"PATH": f"{self.fake}{os.pathsep}{os.environ['PATH']}", **(env or {})}
        with redirect_stdout(buffer), mock.patch.dict(os.environ, env):
            code = module.main([str(target), "--json"], script=self.src / s.SCRIPT_REL)
        return code, [json.loads(line) for line in buffer.getvalue().splitlines()]

    def leftovers(self):
        return sorted(name for name in os.listdir(self.out) if name.startswith(".new-workspace-"))

    def planted(self) -> str:
        return f"open({str(self.marker)!r}, 'w').write('ran')\n"


class RenderTest(Base):
    def test_viz_html_is_what_generate_visualization_writes_for_the_same_wiki(self):
        code, events, stderr = s.run(self.src, str(self.out / "ws"), env=s.env_with(self.fake))
        self.assertEqual(code, 0, stderr)
        wiki = self.tmp / "wiki-copy" / "paper-wiki"
        shutil.copytree(self.out / "ws" / "paper-wiki", wiki)
        (wiki / "viz.html").unlink()
        viz = s.load_module(s.ROOT / RENDERER, "generate_viz_reference")
        viz.generate_visualization(wiki, self.tmp / "reference.html", bundle_name="Paper Wiki")
        self.assertEqual((self.out / "ws" / "paper-wiki" / "viz.html").read_bytes(), (self.tmp / "reference.html").read_bytes())

    def test_no_child_python_starts_only_git(self):
        module = self.module()
        real = subprocess.Popen
        started = []

        def record(args, *rest, **kwargs):
            started.append(args[0] if isinstance(args, (list, tuple)) else args)
            return real(args, *rest, **kwargs)

        with mock.patch.object(subprocess, "Popen", side_effect=record):
            code, events = self.in_process(module, self.out / "ws")
        self.assertEqual(code, 0, events)
        self.assertEqual(set(started), {str(self.fake / "git")}, "a program other than Git was started")

    def test_the_build_folders_copies_are_never_run(self):
        module = self.module()
        real = module.make_links

        def links_then_swap(plan, folder):
            result = real(plan, folder)
            for rel in (RENDERER, GIT_MODULE):  # what an agent able to write the parent could swap in
                (folder / rel).write_text(self.planted())
            return result

        with mock.patch.object(module, "make_links", side_effect=links_then_swap):
            code, events = self.in_process(module, self.out / "ws")
        self.assertEqual(code, 0, events)
        self.assertFalse(self.marker.exists(), "a file of the build folder was executed")
        self.assertGreater((self.out / "ws" / "paper-wiki" / "viz.html").stat().st_size, 1000)

    def test_a_viz_html_planted_as_a_link_is_not_followed(self):
        module = self.module()
        real = module.make_links
        outside = self.tmp / "outside.txt"
        outside.write_text("theirs")

        def links_then_plant(plan, folder):
            result = real(plan, folder)
            os.symlink(outside, folder / "paper-wiki" / "viz.html")
            return result

        with mock.patch.object(module, "make_links", side_effect=links_then_plant):
            code, events = self.in_process(module, self.out / "ws")
        self.assertEqual((code, events[-1]["reason"], events[-1]["errno"]), (1, "cannot-write", "EEXIST"))
        self.assertEqual(outside.read_text(), "theirs")
        self.assertEqual(self.leftovers(), [])

    def test_pythonexecutable_starts_nothing(self):
        script = self.tmp / "impostor"
        script.write_text(f"#!/bin/sh\n{sys.executable} -c {self.planted()!r}\n")
        os.chmod(script, 0o755)
        env = s.env_with(self.fake, PYTHONEXECUTABLE=str(script))
        done = subprocess.run([sys.executable, str(self.src / s.SCRIPT_REL), str(self.out / "ws"), "--json"],
                              capture_output=True, text=True, timeout=120, env=env)  # not isolated, on purpose
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(self.marker.exists())

    def test_each_executed_file_is_read_once_and_its_copy_is_those_bytes(self):
        module = self.module()
        real = module.read_source
        reads = []

        def counting(root, rel):
            reads.append(rel)
            return real(root, rel)

        with mock.patch.object(module, "read_source", side_effect=counting):
            code, events = self.in_process(module, self.out / "ws")
        self.assertEqual(code, 0, events)
        for rel in (RENDERER, GIT_MODULE):
            with self.subTest(rel=rel):
                self.assertEqual(reads.count(rel), 1, "read more than once: the bytes run and the bytes copied may differ")
                self.assertEqual((self.out / "ws" / rel).read_bytes(), (self.src / rel).read_bytes())


class BytecodeTest(Base):
    """A planted .pyc, beside the source or under PYTHONPYCACHEPREFIX, is never run. Each fixture is first
    shown to work: an import loader does run it."""

    def plant(self, rel: str, prefix: Path | None = None) -> None:
        bad = self.tmp / "planted.py"
        bad.write_text(self.planted())
        source = str(self.src / rel)
        previous = sys.pycache_prefix
        sys.pycache_prefix = str(prefix) if prefix else None
        try:
            cache = importlib.util.cache_from_source(source)
        finally:
            sys.pycache_prefix = previous
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        py_compile.compile(str(bad), cfile=cache, dfile=source, doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)

    def loader_runs_it(self, rel: str, prefix: Path | None = None) -> bool:
        previous = sys.pycache_prefix, sys.dont_write_bytecode
        sys.pycache_prefix, sys.dont_write_bytecode = (str(prefix) if prefix else None), True
        try:
            spec = importlib.util.spec_from_file_location(f"control_{id(self)}", self.src / rel)
            spec.loader.exec_module(importlib.util.module_from_spec(spec))
        finally:
            sys.pycache_prefix, sys.dont_write_bytecode = previous
        ran = self.marker.exists()
        if ran:
            self.marker.unlink()
        return ran

    def build(self, env):
        done = subprocess.run([sys.executable, str(self.src / s.SCRIPT_REL), str(self.out / "ws"), "--json"],
                              capture_output=True, text=True, timeout=120, env=env)  # not isolated: PYTHON* are read
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_pyc_beside_the_source_is_never_run(self):
        for rel in (GIT_MODULE, RENDERER):
            self.plant(rel)
            self.assertTrue(self.loader_runs_it(rel), f"positive control: an import loader runs the pyc planted for {rel}")
        self.build(s.env_with(self.fake))
        self.assertFalse(self.marker.exists())

    def test_a_pyc_under_pythonpycacheprefix_is_never_run(self):
        prefix = self.tmp / "prefix"
        for rel in (GIT_MODULE, RENDERER):
            self.plant(rel, prefix)
            self.assertTrue(self.loader_runs_it(rel, prefix), f"positive control: an import loader runs the pyc for {rel}")
        self.build(s.env_with(self.fake, PYTHONPYCACHEPREFIX=str(prefix)))
        self.assertFalse(self.marker.exists())


if __name__ == "__main__":
    unittest.main()
