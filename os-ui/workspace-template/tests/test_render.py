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
import signal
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
        before = s.signal_state(module)
        with redirect_stdout(buffer), mock.patch.dict(os.environ, env):
            code = module.main([str(target), "--json"], script=self.src / s.SCRIPT_REL)
        self.assertEqual(s.signal_state(module), before, "main left the signal mask or a stop handler changed")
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
        """Every way a process can start, watched: subprocess.Popen, and os's fork, exec, spawn, posix_spawn,
        system, and popen. Only the fake Git may start (Popen may use posix_spawn for it)."""
        module = self.module()
        git = str(self.fake / "git")
        real_popen = subprocess.Popen
        started = []

        def popen(args, *rest, **kwargs):
            started.append(("Popen", args[0] if isinstance(args, (list, tuple)) else args))
            return real_popen(args, *rest, **kwargs)

        def watcher(name, real):
            def watch(*args, **kwargs):
                program = str(args[0]) if args else ""
                started.append((name, program))
                if name in ("posix_spawn", "posix_spawnp") and program == git:
                    return real(*args, **kwargs)
                raise AssertionError(f"os.{name} started {program!r}")
            return watch

        names = [n for n in ("fork", "forkpty", "system", "popen", "posix_spawn", "posix_spawnp", "execl", "execle",
                             "execlp", "execlpe", "execv", "execve", "execvp", "execvpe", "spawnl", "spawnle", "spawnlp",
                             "spawnlpe", "spawnv", "spawnve", "spawnvp", "spawnvpe") if hasattr(os, n)]
        patches = [mock.patch.object(os, n, watcher(n, getattr(os, n))) for n in names]
        patches.append(mock.patch.object(subprocess, "Popen", side_effect=popen))
        for patch in patches:
            patch.start()
        try:
            code, events = self.in_process(module, self.out / "ws")
        finally:
            for patch in reversed(patches):
                patch.stop()
        self.assertEqual(code, 0, events)
        self.assertTrue(started)
        self.assertEqual({program for _, program in started}, {git}, f"a program other than Git was started: {started}")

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

    def test_an_impostor_as_sys_executable_starts_nothing(self):
        """What PYTHONEXECUTABLE does to a start that reads it (without -I): sys.executable is another program."""
        script = self.tmp / "impostor"
        script.write_text(f"#!/bin/sh\n{sys.executable} -I -B -c {self.planted()!r}\n")
        os.chmod(script, 0o755)
        module = self.module()
        with mock.patch.object(sys, "executable", str(script)):
            code, events = self.in_process(module, self.out / "ws")
        self.assertEqual(code, 0, events)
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


class RenderInputTest(Base):
    """viz.html is rendered from the template's wiki stubs in the source, held to the manifest's stub list."""

    def reference(self) -> bytes:
        wiki = self.tmp / "reference-wiki" / "paper-wiki"
        shutil.copytree(s.TEMPLATE / "stubs" / "paper-wiki", wiki)
        viz = s.load_module(s.ROOT / RENDERER, "generate_viz_render_input")
        viz.generate_visualization(wiki, self.tmp / "reference.html", bundle_name="Paper Wiki")
        return (self.tmp / "reference.html").read_bytes()

    def test_a_link_and_a_fifo_in_the_build_folders_wiki_change_nothing_and_hang_nothing(self):
        module = self.module()
        real = module.make_links
        secret = self.tmp / "secret.md"
        secret.write_text("---\ntype: Paper\ntitle: SECRET-7c1e\n---\nSECRET-7c1e body\n")

        def links_then_plant(plan, folder):
            result = real(plan, folder)
            os.symlink(secret, folder / "paper-wiki" / "papers" / "leak.md")
            os.mkfifo(folder / "paper-wiki" / "topics" / "hang.md")
            return result

        def too_long(signum, frame):
            raise TimeoutError("the build hung on the planted FIFO")

        previous = signal.signal(signal.SIGALRM, too_long)
        signal.alarm(30)
        try:
            with mock.patch.object(module, "make_links", side_effect=links_then_plant):
                code, events = self.in_process(module, self.out / "ws")
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
        self.assertEqual(code, 0, events)
        viz = (self.out / "ws" / "paper-wiki" / "viz.html").read_bytes()
        self.assertNotIn(b"SECRET-7c1e", viz)
        self.assertEqual(viz, self.reference())

    def refused_by(self, setup):
        setup()
        code, events, _ = s.run(self.src, str(self.out / "ws"), env=s.env_with(self.fake))
        self.assertEqual(code, 1, events)
        self.assertEqual(self.leftovers(), [])
        return events[-1]["reason"], events[-1]["rule"], events[-1]["entry"]

    def test_a_stub_folder_holding_more_than_the_manifest_names_is_refused(self):
        wiki = self.src / s.TEMPLATE_REL / "stubs" / "paper-wiki"
        cases = {
            "a stray note": lambda: (wiki / "papers" / "stray.md").write_text("---\ntype: Paper\n---\n"),
            "a FIFO": lambda: os.mkfifo(wiki / "topics" / "hang.md"),
            "a link": lambda: os.symlink(self.tmp, wiki / "concepts" / "elsewhere"),
        }
        for name, setup in cases.items():
            with self.subTest(case=name):
                for extra in (wiki / "papers" / "stray.md", wiki / "topics" / "hang.md", wiki / "concepts" / "elsewhere"):
                    if os.path.lexists(extra):
                        os.unlink(extra)
                self.assertEqual(self.refused_by(setup)[:2], ("bad-source", "render-input"))

    def test_a_wiki_stub_changed_in_the_source_after_its_copy_is_refused(self):
        module = self.module()
        real = module.make_links
        stub = self.src / s.TEMPLATE_REL / "stubs" / "paper-wiki" / "index.md"

        def links_then_change(plan, folder):
            result = real(plan, folder)
            stub.write_text(stub.read_text() + "changed after the copy\n")
            return result

        with mock.patch.object(module, "make_links", side_effect=links_then_change):
            code, events = self.in_process(module, self.out / "ws")
        self.assertEqual((code, events[-1]["reason"], events[-1]["rule"]), (1, "bad-source", "render-input"))
        self.assertEqual(self.leftovers(), [])

    def test_a_renderer_raising_any_base_exception_while_it_renders_is_render_failed(self):
        renderer = self.src / RENDERER
        for raised in ("SystemExit(4)", "KeyboardInterrupt()"):
            with self.subTest(raised=raised):
                renderer.write_text(f"def _walk_concepts(root):\n    raise {raised}\n"
                                    "_build_graph = _load_localized_notes = _render_html = _walk_concepts\n")
                code, events, _ = s.run(self.src, str(self.out / "ws"), env=s.env_with(self.fake))
                self.assertEqual((code, events[-1]["reason"], events[-1]["error"]), (1, "render-failed", raised.split("(")[0]))
                self.assertEqual(os.listdir(self.out), [])

    def test_a_wiki_stub_whose_source_is_not_its_own_path_under_stubs_is_refused(self):
        def setup():
            s.edit_manifest(self.src, lambda data: data["stubs"]["files"].update({"paper-wiki/index.md": "stubs/inbox/index.md"}))
        self.assertEqual(self.refused_by(setup), ("bad-manifest", "render-input", "paper-wiki/index.md"))

    def test_a_source_file_raising_any_base_exception_while_it_loads_is_bad_source(self):
        for raised in ("class Odd(BaseException):\n    pass\nraise Odd()\n", "raise KeyboardInterrupt()\n", "raise SystemExit(4)\n"):
            for rel, rule in ((RENDERER, "renderer-module"), (GIT_MODULE, "git-module")):
                with self.subTest(raised=raised.splitlines()[-1], rel=rel):
                    original = (s.ROOT / rel).read_bytes()
                    (self.src / rel).write_text(raised)
                    try:
                        code, events, _ = s.run(self.src, str(self.out / "ws"), env=s.env_with(self.fake))
                    finally:
                        (self.src / rel).write_bytes(original)
                    self.assertEqual((code, events[-1]["reason"], events[-1]["rule"]), (1, "bad-source", rule), events)
                    self.assertEqual(os.listdir(self.out), [])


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

    def build(self, prefix: Path | None = None):
        """In process, with sys.pycache_prefix as PYTHONPYCACHEPREFIX would set it."""
        module = self.module()
        previous = sys.pycache_prefix
        sys.pycache_prefix = str(prefix) if prefix else None
        try:
            code, events = self.in_process(module, self.out / "ws")
        finally:
            sys.pycache_prefix = previous
        self.assertEqual(code, 0, events)

    def test_a_pyc_beside_the_source_is_never_run(self):
        for rel in (GIT_MODULE, RENDERER):
            self.plant(rel)
            self.assertTrue(self.loader_runs_it(rel), f"positive control: an import loader runs the pyc planted for {rel}")
        self.build()
        self.assertFalse(self.marker.exists())

    def test_a_pyc_under_pythonpycacheprefix_is_never_run(self):
        prefix = self.tmp / "prefix"
        for rel in (GIT_MODULE, RENDERER):
            self.plant(rel, prefix)
            self.assertTrue(self.loader_runs_it(rel, prefix), f"positive control: an import loader runs the pyc for {rel}")
        self.build(prefix)
        self.assertFalse(self.marker.exists())


if __name__ == "__main__":
    unittest.main()
