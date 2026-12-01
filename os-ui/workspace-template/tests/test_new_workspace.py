"""new_workspace.py: what a built workspace holds, the target rules, build beside then rename, the links,
the renderer, and the result contract. Every build here runs from a plain-folder copy of this source in a
temporary folder, so the checkout itself is only read."""

from __future__ import annotations

import errno
import io
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import support as s

STEPS = ["read-manifest", "check-target", "find-git", "git-init", "copy-files", "write-stubs", "make-links", "render-viz",
         "move-into-place"]
GIT_FILES = {".git/HEAD", ".git/config"}  # what a clean init writes as files (test_git checks them)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="template-build-")).resolve()
        self.addCleanup(self._chmod_and_remove, self.tmp)
        self.src = s.make_source(self.tmp)
        self.m = s.manifest()
        self.out = self.tmp / "out"
        self.out.mkdir()

    @staticmethod
    def _chmod_and_remove(path: Path):
        for dirpath, dirnames, _ in os.walk(path):
            for name in dirnames:
                p = os.path.join(dirpath, name)
                if not os.path.islink(p):
                    os.chmod(p, 0o755)
        shutil.rmtree(path)

    def module(self):
        return s.load_module(self.src / s.SCRIPT_REL, f"new_workspace_{id(self)}_{len(os.listdir(self.tmp))}")

    def run_in_process(self, module, target, *args):
        """main() in this process (for patching), its events parsed; it must leave the signal mask and the stop
        handlers as it found them."""
        buffer = io.StringIO()
        before = s.signal_state(module)
        with redirect_stdout(buffer):
            code = module.main([str(target), "--json", *args], script=self.src / s.SCRIPT_REL)
        self.assertEqual(s.signal_state(module), before, "main left the signal mask or a stop handler changed")
        return code, [json.loads(line) for line in buffer.getvalue().splitlines()]

    def leftovers(self, folder: Path):
        return sorted(name for name in os.listdir(folder) if name.startswith(".new-workspace-"))

    def expected_tree(self):
        m = self.m
        want = {}
        for rel in m["copies"]["files"]:
            want[rel] = ("file", ((s.ROOT / rel).read_bytes(), bool(os.stat(s.ROOT / rel).st_mode & 0o100)))
        for dest, src in m["stubs"]["files"].items():
            want[dest] = ("file", ((s.TEMPLATE / src).read_bytes(), False))
        for rel, target in m["links"]["files"].items():
            want[rel] = ("link", target)
        return want


class BuildTest(Base):
    def test_a_workspace_holds_exactly_what_the_manifest_names(self):
        target = self.out / "ws"
        code, events, stderr = s.run(self.src, str(target))
        self.assertEqual(code, 0, stderr)
        self.assertEqual([e["step"] for e in events if e["event"] == "step"], STEPS)
        done = events[-1]
        self.assertEqual(done["event"], "done")
        self.assertEqual(done["target"], str(target))
        self.assertEqual(done["copied"], [])
        self.assertEqual(sorted(done["linked"]), sorted(self.m["links"]["files"]))
        got = s.tree(target)
        generated = set(self.m["generated"]["files"])
        self.assertEqual(sorted(set(got) - generated - GIT_FILES), sorted(self.expected_tree()))
        self.assertEqual(GIT_FILES - set(got), set())
        want = self.expected_tree()
        for rel, item in want.items():
            with self.subTest(rel=rel):
                self.assertEqual(got[rel], item)
        for rel in generated:
            self.assertEqual(got[rel][0], "file")
            self.assertGreater(len(got[rel][1][0]), 0)
        self.assertEqual(self.leftovers(self.out), [])

    def test_an_executable_copy_stays_executable(self):
        rel = "research-skills-hub/open-paper-skills/research-skill-installer/scripts/install_research_skill.py"
        self.assertTrue(os.stat(s.ROOT / rel).st_mode & 0o100)
        target = self.out / "ws"
        code, _, stderr = s.run(self.src, str(target))
        self.assertEqual(code, 0, stderr)
        self.assertTrue(os.stat(target / rel).st_mode & 0o100)
        self.assertFalse(os.stat(target / "os-harness" / "core.py").st_mode & 0o111)

    def test_the_clients_three_markers_are_there(self):
        target = self.out / "ws"
        self.assertEqual(s.run(self.src, str(target))[0], 0)
        for marker in ("AGENTS.md", "os-harness/harness.py", "os-ui/generator/generate.py"):
            self.assertTrue((target / marker).is_file(), marker)

    def test_untracked_and_ignored_files_in_a_copied_folder_never_reach_a_workspace(self):
        mark = b"PLANTED-5e1f0c7a"
        planted = {
            "os-harness/sessions/1.jsonl": b'{"prompt": "%s"}\n' % mark,  # ignored by os-harness/.gitignore
            "os-harness/__pycache__/core.cpython-312.pyc": mark,  # ignored by the root .gitignore
            "os-harness/stray_notes.md": mark + b", untracked\n",
            "os-ui/generator/.venv/pyvenv.cfg": mark + b"\n",
            ".env": b"KEY=" + mark + b"\n",
            "research-skills-hub/open-paper-skills/paper-search/scripts/scratch.py": mark + b"\n",
        }
        for rel, data in planted.items():
            (self.src / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.src / rel).write_bytes(data)
        target = self.out / "ws"
        code, _, stderr = s.run(self.src, str(target))
        self.assertEqual(code, 0, stderr)
        got = s.tree(target)
        self.assertEqual([rel for rel in planted if rel in got], [])
        self.assertFalse(any(mark in item[1][0] for item in got.values() if item[0] == "file"))

    def test_the_build_name_and_path_appear_in_no_file(self):
        module = self.module()
        name = ".new-workspace-feedfacecafe0001"
        target = self.out / "ws"
        with mock.patch.object(module, "build_name", return_value=name):
            code, events = self.run_in_process(module, target)
        self.assertEqual(code, 0, events)
        build_path = str(self.out / name).encode()
        for rel, (kind, item) in s.tree(target).items():
            content = item[0] if kind == "file" else item.encode()
            with self.subTest(rel=rel):
                self.assertNotIn(name.encode(), content)
                self.assertNotIn(build_path, content)

    def test_the_build_folder_is_private_to_its_owner_while_it_is_built(self):
        module = self.module()
        real = module.render
        seen = []

        def record(plan, viz, folder):
            seen.append((folder.name, folder.parent, os.stat(folder).st_mode & 0o777))
            return real(plan, viz, folder)

        with mock.patch.object(module, "render", side_effect=record):
            code, events = self.run_in_process(module, self.out / "ws")
        self.assertEqual(code, 0, events)
        (name, parent, mode), = seen
        self.assertTrue(name.startswith(".new-workspace-") and parent == self.out)
        self.assertEqual(mode, 0o700)

    def test_only_where_links_cannot_be_made_is_a_skill_copied(self):
        module = self.module()
        for err in (errno.EEXIST, errno.ENOENT, errno.EACCES):
            with self.subTest(errno=errno.errorcode[err]):
                with mock.patch.object(module, "make_link", side_effect=OSError(err, os.strerror(err))):
                    code, events = self.run_in_process(module, self.out / "ws")
                self.assertEqual((code, events[-1]["reason"], events[-1]["errno"]), (1, "cannot-write", errno.errorcode[err]))
                self.assertEqual(self.leftovers(self.out), [])
                self.assertFalse(os.path.lexists(self.out / "ws"))

    def test_each_way_the_os_says_links_cannot_be_made_takes_the_copy_fallback(self):
        module = self.module()
        members = [errno.EPERM] + [getattr(errno, n) for n in ("ENOTSUP", "EOPNOTSUPP", "ENOSYS") if hasattr(errno, n)]
        self.assertEqual(module.NO_LINKS - {-1}, set(members))
        windows = OSError(errno.EINVAL, "A required privilege is not held by the client")
        windows.winerror = 1314
        # By position: on Linux ENOTSUP and EOPNOTSUPP are one number, and each case needs a target of its own.
        for at, exc in enumerate([OSError(e, os.strerror(e)) for e in members] + [windows]):
            with self.subTest(errno=errno.errorcode.get(exc.errno), winerror=getattr(exc, "winerror", None)):
                target = self.out / f"ws-{at}"
                with mock.patch.object(module, "make_link", side_effect=exc):
                    code, events = self.run_in_process(module, target)
                self.assertEqual(code, 0, events)
                self.assertEqual(sorted(events[-1]["copied"]), sorted(self.m["links"]["files"]))

    def test_where_a_link_cannot_be_made_the_skill_is_copied_and_named(self):
        module = self.module()
        with mock.patch.object(module, "make_link", side_effect=OSError(1, "Operation not permitted")):
            code, events = self.run_in_process(module, self.out / "ws")
        self.assertEqual(code, 0, events)
        done = events[-1]
        self.assertEqual(done["linked"], [])
        self.assertEqual(sorted(done["copied"]), sorted(self.m["links"]["files"]))
        got = s.tree(self.out / "ws")
        for link, target in self.m["links"]["files"].items():
            base = os.path.normpath(os.path.join(os.path.dirname(link), target))
            for rel in self.m["copies"]["files"]:
                if rel.startswith(base + "/"):
                    with self.subTest(rel=rel, link=link):
                        self.assertEqual(got[link + rel[len(base):]], got[rel])

    def test_the_folder_gets_the_mode_a_new_folder_would(self):
        target = self.out / "ws"
        self.assertEqual(s.run(self.src, str(target))[0], 0)
        mask = os.umask(0)
        os.umask(mask)
        self.assertEqual(os.stat(target).st_mode & 0o777, 0o777 & ~mask)

    def test_the_plain_output_has_the_same_events_without_json(self):
        done = subprocess.run([sys.executable, "-I", "-B", str(self.src / s.SCRIPT_REL), str(self.out / "ws")],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = done.stdout.splitlines()
        self.assertEqual(lines[: len(STEPS)], [f"step step={name}" for name in STEPS])
        self.assertTrue(lines[-1].startswith(f"done target={self.out / 'ws'} linked="))

    def test_a_value_with_newlines_or_controls_stays_on_one_line(self):
        name = "ws\nevent=done\u2028x\r\x1b[2Jy\\z"
        for args in ((), ("--json",)):
            with self.subTest(args=args):
                target = self.out / f"{len(args)}{name}"
                done = subprocess.run([sys.executable, "-I", "-B", str(self.src / s.SCRIPT_REL), str(target), *args],
                                      capture_output=True, text=True, timeout=120)
                self.assertEqual(done.returncode, 0, done.stderr)
                lines = done.stdout.split("\n")[:-1]
                self.assertEqual(len(lines), len(STEPS) + 1, lines)
                self.assertEqual(lines, done.stdout.splitlines(), "a line separator inside a line")
                self.assertTrue(lines[-1].startswith("done") or json.loads(lines[-1])["event"] == "done")
                self.assertFalse(any(c in lines[-1] for c in "\r\x1b\u2028"))
                if not args:  # plain: each escape spelled out, the backslash doubled
                    for escaped in ("ws\\nevent=done", "\\u2028x\\r", "\\u001b[2Jy", "y\\\\z"):
                        self.assertIn(escaped, lines[-1])
                if args:
                    self.assertEqual(json.loads(lines[-1])["target"], str(target))

    def test_the_command_takes_a_target_or_the_bundle_file_never_both(self):
        """Replaces stage 1's test that refused --example: it is accepted now (tests/test_example.py), and the
        usage errors are a target with --build-example-bundle, or neither (argparse's own message, exit 2)."""
        for args in ((str(self.out / "ws"), "--build-example-bundle", str(self.out / "b.bundle")), ()):
            with self.subTest(args=args):
                code, events, _ = s.run(self.src, *args)
                self.assertEqual((code, events), (2, []))
        self.assertEqual(os.listdir(self.out), [])
        code, events, _ = s.run(self.src, str(self.out / "ws"), "--example", "another")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "unknown-example"}))
        self.assertEqual(os.listdir(self.out), [])

    def test_the_script_never_names_the_system_temporary_folder(self):
        text = (s.TEMPLATE / "new_workspace.py").read_text(encoding="utf-8")
        for word in ("tempfile", "gettempdir", "TMPDIR", "/tmp"):
            self.assertNotIn(word, text)


class TargetTest(Base):
    def assertRefused(self, target, reason, **detail):
        before = sorted(os.listdir(target.parent)) if target.parent.is_dir() else None
        code, events, stderr = s.run(self.src, str(target))
        self.assertEqual(code, 1, stderr)
        failed = events[-1]
        self.assertEqual((failed["event"], failed["reason"]), ("failed", reason), events)
        for key, value in detail.items():
            self.assertEqual(failed[key], value)
        if reason != "cannot-write":  # refused by the target check itself, before anything is built
            self.assertEqual([e["step"] for e in events if e["event"] == "step"][-1], "check-target")
        if before is not None:
            self.assertEqual(sorted(os.listdir(target.parent)), before, "the target's folder changed")
        return failed

    def test_an_existing_empty_folder_is_used(self):
        target = self.out / "ws"
        target.mkdir()
        code, events, stderr = s.run(self.src, str(target))
        self.assertEqual(code, 0, stderr)
        self.assertTrue((target / "AGENTS.md").is_file())

    def test_a_folder_holding_only_a_hidden_file_is_not_empty(self):
        target = self.out / "ws"
        target.mkdir()
        (target / ".DS_Store").write_bytes(b"x")
        self.assertRefused(target, "not-empty")
        self.assertEqual(os.listdir(target), [".DS_Store"])

    def test_a_file_or_a_link_is_not_a_folder(self):
        (self.out / "file").write_text("x")
        self.assertRefused(self.out / "file", "not-a-folder")
        (self.out / "empty").mkdir()
        os.symlink(self.out / "empty", self.out / "link")
        self.assertRefused(self.out / "link", "not-a-folder")
        self.assertEqual(os.listdir(self.out / "empty"), [])

    def test_a_missing_parent_is_refused(self):
        self.assertRefused(self.out / "absent" / "ws", "no-parent")
        self.assertFalse((self.out / "absent").exists())

    def test_the_source_and_any_folder_inside_it_are_refused(self):
        self.assertRefused(self.src, "target-inside-source")
        self.assertRefused(self.src / "new-ws", "target-inside-source")
        self.assertRefused(self.src / "os-harness" / "new-ws", "target-inside-source")
        os.symlink(self.src, self.out / "into-source")  # the same folder by another name
        self.assertRefused(self.out / "into-source" / "new-ws", "target-inside-source")
        self.assertFalse((self.src / "new-ws").exists())

    def test_the_source_spelled_in_another_case_is_refused_where_the_volume_folds_case(self):
        other = self.src.parent / self.src.name.swapcase()
        if not other.is_dir():
            self.skipTest("this volume tells names apart by case (the CI runner's does)")
        self.assertRefused(other / "new-ws", "target-inside-source")
        self.assertRefused(other / "os-harness" / "new-ws", "target-inside-source")
        self.assertFalse((self.src / "new-ws").exists())

    def test_a_folder_that_cannot_be_written_is_refused_with_the_os_reason(self):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root can write anywhere")
        locked = self.out / "locked"
        locked.mkdir()
        os.chmod(locked, 0o555)
        failed = self.assertRefused(locked / "ws", "cannot-write")
        self.assertTrue(failed["os_reason"])
        self.assertEqual(failed["errno"], "EACCES")

    def test_inside_another_git_repository_is_a_note_not_a_failure(self):
        outer = self.out / "outer"
        (outer / ".git").mkdir(parents=True)  # a folder named .git; no Git runs
        code, events, stderr = s.run(self.src, str(outer / "ws"))
        self.assertEqual(code, 0, stderr)
        note = {"code": "inside-git-repository", "path": str(outer)}
        self.assertIn({"event": "note", **note}, events)
        self.assertEqual(events[-1]["notes"], [note])
        code, events, _ = s.run(self.src, str(self.out / "plain"))
        self.assertEqual((code, events[-1]["notes"]), (0, []))
        self.assertFalse([e for e in events if e["event"] == "note"])


class FailureTest(Base):
    """A failure at any step after the build folder exists removes it and leaves the target as it was."""

    def test_a_renderer_failure_leaves_nothing(self):
        renderer = self.src / "research-skills-hub/open-paper-skills/paper-wiki-manager/scripts/generate_viz.py"
        renderer.write_text("def _walk_concepts(root):\n    raise RuntimeError('to the log')\n"
                            "_build_graph = _load_localized_notes = _render_html = _walk_concepts\n")
        target = self.out / "ws"
        code, events, stderr = s.run(self.src, str(target))
        self.assertEqual(code, 1)
        self.assertEqual(events[-1], {"event": "failed", "reason": "render-failed", "path": "paper-wiki/viz.html", "error": "RuntimeError"})
        self.assertIn("to the log", stderr)
        self.assertFalse(os.path.lexists(target))
        self.assertEqual(self.leftovers(self.out), [])

    def test_a_renderer_that_does_not_load_is_refused_before_anything_is_written(self):
        renderer = self.src / "research-skills-hub/open-paper-skills/paper-wiki-manager/scripts/generate_viz.py"
        for text, detail in (("import sys\nsys.exit(3)\n", {"error": "SystemExit"}), ("x = 1\n", {"missing": "_walk_concepts"})):
            with self.subTest(detail=detail):
                renderer.write_text(text)
                code, events, _ = s.run(self.src, str(self.out / "ws"))
                self.assertEqual((code, events[-1]["reason"], events[-1]["rule"]), (1, "bad-source", "renderer-module"))
                self.assertEqual({k: events[-1][k] for k in detail}, detail)
                self.assertEqual(os.listdir(self.out), [])

    def test_a_target_filled_during_the_build_is_left_as_it_is(self):
        module = self.module()
        target = self.out / "ws"
        target.mkdir()
        real = module.render

        def render_then_fill(plan, viz, folder):
            real(plan, viz, folder)
            (target / "arrived.txt").write_text("someone else's")

        with mock.patch.object(module, "render", side_effect=render_then_fill):
            code, events = self.run_in_process(module, target)
        self.assertEqual((code, events[-1]["reason"]), (1, "not-empty"))
        self.assertEqual(os.listdir(target), ["arrived.txt"])
        self.assertEqual(self.leftovers(self.out), [])

    def test_a_target_replaced_by_a_file_during_the_build_is_not_a_folder(self):
        module = self.module()
        target = self.out / "ws"
        target.mkdir()
        real = module.render

        def render_then_replace(plan, viz, folder):
            real(plan, viz, folder)
            target.rmdir()
            target.write_text("someone else's")

        with mock.patch.object(module, "render", side_effect=render_then_replace):
            code, events = self.run_in_process(module, target)
        self.assertEqual((code, events[-1]["reason"]), (1, "not-a-folder"))
        self.assertEqual(target.read_text(), "someone else's")
        self.assertEqual(self.leftovers(self.out), [])

    def test_a_build_folder_replaced_during_the_build_is_left_alone(self):
        module = self.module()
        name = ".new-workspace-feedfacecafe0002"

        def swap_then_fail(plan, folder):
            folder.rename(self.out / "moved-away")
            folder.mkdir()
            (folder / "not-ours.txt").write_text("x")
            raise OSError(5, "Input/output error")

        with mock.patch.object(module, "build_name", return_value=name), \
                mock.patch.object(module, "make_links", side_effect=swap_then_fail), \
                mock.patch.object(sys, "stderr", io.StringIO()):
            code, events = self.run_in_process(module, self.out / "ws")
        self.assertEqual((code, events[-1]["reason"]), (1, "internal"))
        self.assertEqual(os.listdir(self.out / name), ["not-ours.txt"])

    def test_an_interrupt_leaves_nothing(self):
        module = self.module()
        for exc in (KeyboardInterrupt(), module.Interrupted()):
            with self.subTest(exc=type(exc).__name__):
                with mock.patch.object(module, "make_links", side_effect=exc):
                    code, events = self.run_in_process(module, self.out / "ws")
                self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "interrupted"}))
                self.assertFalse(os.path.lexists(self.out / "ws"))
                self.assertEqual(self.leftovers(self.out), [])

    def test_an_interrupt_after_the_rename_reports_done(self):
        module = self.module()
        target = self.out / "ws"
        real = module.move_into_place

        def move_then_interrupt(*args):
            real(*args)
            raise KeyboardInterrupt()

        with mock.patch.object(module, "move_into_place", side_effect=move_then_interrupt):
            code, events = self.run_in_process(module, target)
        self.assertEqual(code, 0)
        self.assertEqual([e["event"] for e in events if e["event"] in ("done", "failed")], ["done"])
        self.assertTrue((target / "AGENTS.md").is_file())

    def test_an_interrupt_just_after_done_is_printed_adds_nothing(self):
        module = self.module()
        real = module.Output.emit
        fired = []

        def emit_then_interrupt(out, event):
            real(out, event)
            if event["event"] == "done" and not fired:
                fired.append(True)
                raise KeyboardInterrupt()

        with mock.patch.object(module.Output, "emit", emit_then_interrupt):
            code, events = self.run_in_process(module, self.out / "ws")
        self.assertEqual((code, fired), (0, [True]))
        self.assertEqual([e["event"] for e in events if e["event"] in ("done", "failed")], ["done"])

    def test_a_second_signal_during_cleanup_does_not_stop_it(self):
        module = self.module()
        real = shutil.rmtree

        def signalled_rmtree(*args, **kwargs):
            os.kill(os.getpid(), signal.SIGINT)  # held off while the build folder is removed
            return real(*args, **kwargs)

        with mock.patch.object(module, "render", side_effect=KeyboardInterrupt()), \
                mock.patch.object(module.shutil, "rmtree", side_effect=signalled_rmtree):
            code, events = self.run_in_process(module, self.out / "ws")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "interrupted"}))
        self.assertEqual(self.leftovers(self.out), [])

    def test_sigterm_sighup_and_sigquit_during_the_build_leave_nothing(self):
        fake = s.fake_git(self.tmp / "fake-bin")
        for name in ("SIGTERM", "SIGHUP", "SIGQUIT"):
            if not hasattr(signal, name):
                continue
            with self.subTest(signal=name):
                target = self.out / f"ws-{name}"
                proc = subprocess.Popen([sys.executable, "-I", "-B", str(self.src / s.SCRIPT_REL), str(target), "--json"],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                        env=s.env_with(fake, FAKE_GIT_MODE="slow", FAKE_GIT_SLEEP="1"))
                try:
                    for line in proc.stdout:
                        if json.loads(line).get("step") == "git-init":
                            break
                    time.sleep(0.5)  # the fake Git is running, inside the build folder
                    proc.send_signal(getattr(signal, name))
                    out, _ = proc.communicate(timeout=30)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
                self.assertEqual(json.loads(out.splitlines()[-1]), {"event": "failed", "reason": "interrupted"})
                self.assertEqual(proc.returncode, 1)
                self.assertFalse(os.path.lexists(target))
                self.assertEqual(self.leftovers(self.out), [])

    def test_a_storm_of_sigterm_until_exit_leaves_nothing(self):
        """SIGTERM back to back until the process has exited: the build folder is gone every time."""
        fake = s.fake_git(self.tmp / "fake-bin")
        runs, printed = 10, 0
        for run in range(runs):
            target = self.out / f"ws-{run}"
            proc = subprocess.Popen([sys.executable, "-I", "-B", str(self.src / s.SCRIPT_REL), str(target), "--json"],
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                    env=s.env_with(fake, FAKE_GIT_MODE="slow", FAKE_GIT_SLEEP="1"))
            try:
                for line in proc.stdout:
                    if json.loads(line).get("step") == "git-init":
                        break
                while proc.poll() is None:
                    try:
                        proc.send_signal(signal.SIGTERM)
                    except ProcessLookupError:
                        break
                rest = proc.stdout.read()
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
                proc.stdout.close()
            printed += '"interrupted"' in rest
            with self.subTest(run=run):
                self.assertFalse(os.path.lexists(target))
                self.assertEqual(self.leftovers(self.out), [])
        self.assertGreater(printed, 0, "no run printed its failed event")

    def test_a_stop_still_pending_when_main_ends_is_not_delivered_late(self):
        """A stop that arrives during the cleanup stays blocked; main drops it instead of letting it raise from
        its own end."""
        module = self.module()
        real = module.Output.end

        def end_while_signalled(out, event):
            os.kill(os.getpid(), signal.SIGTERM)  # after the cleanup; blocked by the stop being handled: pending
            return real(out, event)

        with mock.patch.object(module.Output, "end", end_while_signalled), \
                mock.patch.object(module, "render", side_effect=lambda *a: os.kill(os.getpid(), signal.SIGTERM)):
            code, events = self.run_in_process(module, self.out / "ws")  # raises here if the stop came late
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "interrupted"}))
        self.assertEqual(self.leftovers(self.out), [])

    def started(self, fake, target, **env):
        return subprocess.Popen([sys.executable, "-I", "-B", str(self.src / s.SCRIPT_REL), str(target), "--json"],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=s.env_with(fake, **env))

    def test_a_stop_the_moment_done_is_read_changes_nothing(self):
        fake = s.fake_git(self.tmp / "fake-bin")
        codes = []
        for run in range(12):
            target = self.out / f"done-{run}"
            proc = self.started(fake, target)
            try:
                for line in proc.stdout:
                    if json.loads(line)["event"] == "done":
                        proc.send_signal(signal.SIGTERM)
                        break
                proc.stdout.read()
                codes.append(proc.wait(timeout=30))
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                proc.stdout.close()
            self.assertTrue((target / "AGENTS.md").is_file())
        self.assertEqual(codes, [0] * 12, "the exit status disagreed with done")

    def test_a_stop_as_failed_is_about_to_print_still_prints_it(self):
        """Once build has ended the stops are blocked: a stop sent just before the failed event is printed is
        dropped, never raised from main without an event."""
        module = self.module()
        fake = s.fake_git(self.tmp / "fake-bin")
        real = module.Output.end

        def end_while_signalled(out, event):
            os.kill(os.getpid(), signal.SIGTERM)
            return real(out, event)

        with mock.patch.object(module.Output, "end", end_while_signalled), mock.patch.object(sys, "stderr", io.StringIO()), \
                mock.patch.dict(os.environ, {"PATH": f"{fake}{os.pathsep}{os.environ['PATH']}", "FAKE_GIT_MODE": "fail"}):
            code, events = self.run_in_process(module, self.out / "ws")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-failed"}))
        self.assertEqual(self.leftovers(self.out), [])

    def test_a_storm_after_failed_still_exits_1(self):
        fake = s.fake_git(self.tmp / "fake-bin")
        codes = []
        for run in range(5):
            proc = self.started(fake, self.out / f"failed-{run}", FAKE_GIT_MODE="fail")
            try:
                for line in proc.stdout:
                    if json.loads(line)["event"] == "failed":
                        break
                while proc.poll() is None:
                    try:
                        proc.send_signal(signal.SIGTERM)
                        proc.send_signal(signal.SIGINT)
                    except ProcessLookupError:
                        break
                proc.stdout.read()
                codes.append(proc.wait(timeout=30))
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                proc.stdout.close()
        self.assertEqual(codes, [1] * 5, "the exit status disagreed with failed")
        self.assertEqual(self.leftovers(self.out), [])

    def test_a_removal_that_fails_is_named_in_the_failed_event(self):
        module = self.module()
        fake = s.fake_git(self.tmp / "fake-bin")
        log = io.StringIO()

        def no_removal(*args, **kwargs):  # a removal that fails without a word, as rmtree(ignore_errors=True) can
            return None

        no_removal.avoids_symlink_attacks = True  # project_git.py reads this of rmtree when it loads
        with mock.patch.object(module.shutil, "rmtree", no_removal), mock.patch.object(sys, "stderr", log), \
                mock.patch.dict(os.environ, {"PATH": f"{fake}{os.pathsep}{os.environ['PATH']}", "FAKE_GIT_MODE": "fail"}):
            code, events = self.run_in_process(module, self.out / "ws")
        left = self.leftovers(self.out)
        self.assertEqual(len(left), 1)
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-failed", "left": str(self.out / left[0])}))
        self.assertIn(f"could not be removed: {self.out / left[0]}", log.getvalue())
        shutil.rmtree(self.out / left[0])

    @unittest.skipUnless(hasattr(os, "chflags") and hasattr(stat, "UF_IMMUTABLE"), "no immutable flag here (macOS has one)")
    def test_an_immutable_file_in_the_build_folder_is_named_when_it_stays(self):
        """The reviewer's case: a file made immutable, then the target filled."""
        module = self.module()
        target = self.out / "ws"
        target.mkdir()
        real = module.render
        locked = []

        def render_then_lock(plan, viz, folder):
            real(plan, viz, folder)
            os.chflags(folder / "AGENTS.md", stat.UF_IMMUTABLE)
            locked.append(folder / "AGENTS.md")
            (target / "arrived.txt").write_text("someone else's")

        try:
            with mock.patch.object(module, "render", side_effect=render_then_lock), mock.patch.object(sys, "stderr", io.StringIO()):
                code, events = self.run_in_process(module, target)
            self.assertEqual((code, events[-1]["reason"]), (1, "not-empty"))
            self.assertEqual(events[-1]["left"], str(locked[0].parent))
        finally:
            for path in locked:
                os.chflags(path, 0)

    def test_a_stop_right_after_git_is_forked_leaves_no_git_running(self):
        """The reviewer's injection: the stop arrives inside Popen, after the fork, before the runner holds the
        process; for --version, the one Git run in the build folder (no Git runs init)."""
        fake = s.fake_git(self.tmp / "fake-bin")
        for run in ("--version",):
            with self.subTest(run=run):
                module = self.module()
                real_load, real_popen = module.load_git, subprocess.Popen
                pids = []

                def short_deadline(plan):
                    pg = real_load(plan)
                    pg.DEADLINE = 1.0
                    return pg

                def popen(args, *rest, **kwargs):
                    proc = real_popen(args, *rest, **kwargs)
                    if run in list(args):
                        pids.append(proc.pid)
                        os.kill(os.getpid(), signal.SIGTERM)
                    return proc

                try:
                    with mock.patch.object(module, "load_git", side_effect=short_deadline), \
                            mock.patch.object(subprocess, "Popen", side_effect=popen), \
                            mock.patch.dict(os.environ, {"PATH": f"{fake}{os.pathsep}{os.environ['PATH']}", "FAKE_GIT_MODE": "hang"}):
                        code, events = self.run_in_process(module, self.out / f"ws{run}")
                    self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "interrupted"}))
                    self.assertEqual(len(pids), 1)
                    with self.assertRaises(ProcessLookupError, msg="Git outlived the build"):
                        os.kill(pids[0], 0)
                    self.assertEqual(self.leftovers(self.out), [])
                finally:
                    for pid in pids:
                        try:
                            os.killpg(pid, signal.SIGKILL)
                        except (ProcessLookupError, PermissionError):
                            pass

    @unittest.skipUnless(hasattr(signal, "pthread_sigmask"), "no signal mask here")
    def test_started_with_sigterm_blocked_it_can_still_be_stopped_and_git_inherits_no_block(self):
        fake = s.fake_git(self.tmp / "fake-bin")
        log = self.tmp / "git.log"
        target = self.out / "ws"
        proc = subprocess.Popen([sys.executable, "-I", "-B", str(self.src / s.SCRIPT_REL), str(target), "--json"],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                env=s.env_with(fake, FAKE_GIT_MODE="slow", FAKE_GIT_SLEEP="1", FAKE_GIT_LOG=str(log)),
                                preexec_fn=lambda: signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM]))
        try:
            for line in proc.stdout:
                if json.loads(line).get("step") == "git-init":
                    break
            time.sleep(0.3)
            proc.send_signal(signal.SIGTERM)
            out = proc.stdout.read()
            code = proc.wait(timeout=30)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
        self.assertEqual((code, json.loads(out.splitlines()[-1])), (1, {"event": "failed", "reason": "interrupted"}))
        self.assertEqual(self.leftovers(self.out), [])
        self.assertTrue(s.fake_log(log))
        self.assertEqual([r["mask"] for r in s.fake_log(log)], [[]] * len(s.fake_log(log)))

    @unittest.skipUnless(hasattr(signal, "pthread_sigmask"), "no signal mask here")
    def test_called_in_process_main_restores_the_mask_and_handlers_it_found(self):
        module = self.module()
        fake = s.fake_git(self.tmp / "fake-bin")
        log = self.tmp / "git.log"
        before = signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM])
        handler = signal.getsignal(signal.SIGTERM)
        try:
            with mock.patch.dict(os.environ, {"PATH": f"{fake}{os.pathsep}{os.environ['PATH']}", "FAKE_GIT_LOG": str(log)}):
                code, events = self.run_in_process(module, self.out / "ws")
            self.assertEqual(code, 0, events)
            self.assertIn(signal.SIGTERM, signal.pthread_sigmask(signal.SIG_BLOCK, []))
            self.assertIs(signal.getsignal(signal.SIGTERM), handler)
            self.assertEqual([r["mask"] for r in s.fake_log(log)], [[]], "Git inherited a blocked signal (--version: no Git runs init)")
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, before)

    def test_a_fifo_swapped_in_for_a_source_after_the_checks_does_not_hang(self):
        module = self.module()
        real = module.check_target

        def check_then_swap(raw, root):
            result = real(raw, root)
            path = self.src / "os-harness" / "core.py"
            path.unlink()
            os.mkfifo(path)
            return result

        def too_long(signum, frame):
            raise TimeoutError("reading a FIFO hung the build")

        previous = signal.signal(signal.SIGALRM, too_long)
        signal.alarm(20)
        try:
            with mock.patch.object(module, "check_target", side_effect=check_then_swap):
                code, events = self.run_in_process(module, self.out / "ws")
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
        self.assertEqual((code, events[-1]["reason"], events[-1]["rule"], events[-1]["entry"]),
                         (1, "bad-manifest", "not-a-file", "os-harness/core.py"))
        self.assertEqual(self.leftovers(self.out), [])

    def test_a_failure_right_after_the_build_folder_is_made_removes_it(self):
        module = self.module()
        real = os.lstat
        failed = []

        def lstat(path, *args, **kwargs):
            if Path(path).name.startswith(".new-workspace-") and not failed:
                failed.append(path)
                raise OSError(errno.EIO, "Input/output error")
            return real(path, *args, **kwargs)

        with mock.patch.object(module.os, "lstat", side_effect=lstat):
            code, events = self.run_in_process(module, self.out / "ws")
        self.assertEqual((code, events[-1]["reason"], events[-1]["errno"]), (1, "cannot-write", "EIO"))
        self.assertTrue(failed)
        self.assertEqual(self.leftovers(self.out), [])

    def test_any_other_base_exception_still_prints_failed_and_leaves_nothing(self):
        module = self.module()

        class Odd(BaseException):
            pass

        for exc in (SystemExit(5), Odd()):
            with self.subTest(exc=type(exc).__name__):
                with mock.patch.object(module, "make_links", side_effect=exc), mock.patch.object(sys, "stderr", io.StringIO()):
                    code, events = self.run_in_process(module, self.out / "ws")
                self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "internal", "error": type(exc).__name__}))
                self.assertEqual(self.leftovers(self.out), [])

    def test_a_signal_while_the_build_folder_is_made_leaves_nothing(self):
        module = self.module()
        real = module.BuildFolder.__init__

        def made_then_signalled(folder, parent):
            real(folder, parent)
            os.kill(os.getpid(), signal.SIGTERM)  # after the mkdir, before `folder` is bound

        with mock.patch.object(module.BuildFolder, "__init__", made_then_signalled):
            code, events = self.run_in_process(module, self.out / "ws")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "interrupted"}))
        self.assertEqual(self.leftovers(self.out), [])

    def test_a_signal_while_the_rename_is_looked_at_changes_nothing(self):
        module = self.module()
        real = module.BuildFolder.landed

        def signalled_landed(folder, target):
            os.kill(os.getpid(), signal.SIGTERM)  # held off while landed() decides
            return real(folder, target)

        with mock.patch.object(module.BuildFolder, "landed", signalled_landed):
            with mock.patch.object(module, "render", side_effect=KeyboardInterrupt()):
                code, events = self.run_in_process(module, self.out / "ws")
            self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "interrupted"}))
            self.assertEqual(self.leftovers(self.out), [])
            real_move = module.move_into_place

            def move_then_interrupt(*args):
                real_move(*args)
                raise KeyboardInterrupt()

            with mock.patch.object(module, "move_into_place", side_effect=move_then_interrupt):
                code, events = self.run_in_process(module, self.out / "ws2")
        self.assertEqual((code, [e["event"] for e in events if e["event"] in ("done", "failed")]), (0, ["done"]))
        self.assertTrue((self.out / "ws2" / "AGENTS.md").is_file())

    def test_an_unexpected_fault_leaves_nothing_and_names_only_its_type(self):
        module = self.module()
        with mock.patch.object(module, "make_links", side_effect=ValueError("boom")):
            buffer = io.StringIO()
            with redirect_stdout(buffer), mock.patch.object(sys, "stderr", io.StringIO()):
                code = module.main([str(self.out / "ws"), "--json"], script=self.src / s.SCRIPT_REL)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(buffer.getvalue().splitlines()[-1]), {"event": "failed", "reason": "internal", "error": "ValueError"})
        self.assertFalse(os.path.lexists(self.out / "ws"))
        self.assertEqual(self.leftovers(self.out), [])

    def test_a_bad_manifest_is_refused_before_anything_is_written(self):
        s.edit_manifest(self.src, lambda data: data["copies"]["files"].append("/etc/hosts"))
        code, events, _ = s.run(self.src, str(self.out / "ws"))
        self.assertEqual((code, events[-1]["reason"], events[-1]["rule"]), (1, "bad-manifest", "absolute"))
        self.assertEqual(os.listdir(self.out), [])


if __name__ == "__main__":
    unittest.main()
