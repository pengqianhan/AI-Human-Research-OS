"""new_workspace.py --refresh (README.md, "Refresh a workspace"). Every test builds its own workspace in its own
temporary folder, from a plain-folder copy of this source, and refreshes only that workspace (or a folder of its
own that the refresh must refuse); nothing else is ever a refresh's target."""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest import mock

import support as s

REFRESH_STEPS = ["read-manifest", "check-target", "compare", "write"]
CHANGED, DELETED = "os-harness/core.py", "os-harness/git_state.py"  # two copies, neither a marker
TEMPLATES = "projects-folder/templates"  # a folder of copies holding no marker
MARKERS = ("AGENTS.md", "os-harness/harness.py", "os-ui/generator/generate.py")


def snapshot(root: Path) -> dict:
    """Every entry under `root`, links not followed: kind, mode, inode, modification time, and a file's digest or a
    link's target; for a folder its kind, inode, and modification time."""
    found = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            info = os.lstat(path)
            if stat.S_ISREG(info.st_mode):
                extra = hashlib.sha256(path.read_bytes()).hexdigest()
            elif stat.S_ISLNK(info.st_mode):
                extra = os.readlink(path)
            else:
                extra = ""
            found[str(path.relative_to(root))] = (stat.S_IFMT(info.st_mode), info.st_mode, info.st_ino, info.st_mtime_ns, extra)
    found["."] = os.lstat(root).st_mtime_ns
    return found


def leftovers(root: Path) -> list:
    return sorted(str(p.relative_to(root)) for p in root.rglob(".new-workspace-refresh-*"))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="template-refresh-")).resolve()
        self.addCleanup(self._chmod_and_remove, self.tmp)
        self.src = s.make_source(self.tmp)
        self.ws = self.tmp / "ws"
        code, events, stderr = s.run(self.src, str(self.ws))
        self.assertEqual(code, 0, stderr)
        self.m = s.manifest()

    @staticmethod
    def _chmod_and_remove(path: Path):
        for dirpath, dirnames, _ in os.walk(path):
            for name in dirnames:
                p = os.path.join(dirpath, name)
                if not os.path.islink(p):
                    os.chmod(p, 0o755)
        shutil.rmtree(path)

    def refresh(self, *args: str, target: Path = None):
        return s.run(self.src, "--refresh", str(target or self.ws), *args)

    def module(self):
        return s.load_module(self.src / s.SCRIPT_REL, f"new_workspace_refresh_{id(self)}_{len(os.listdir(self.tmp))}")

    def in_process(self, module, *args: str):
        """main() in this process, for patching; it must leave the signal mask and the stop handlers as it found them."""
        buffer = io.StringIO()
        before = s.signal_state(module)
        with redirect_stdout(buffer), mock.patch.object(sys, "stderr", io.StringIO()):
            code = module.main(["--refresh", str(self.ws), *args, "--json"], script=self.src / s.SCRIPT_REL)
        self.assertEqual(s.signal_state(module), before, "main left the signal mask or a stop handler changed")
        return code, [json.loads(line) for line in buffer.getvalue().splitlines()]

    def source(self, rel: str):
        return (self.src / rel).read_bytes(), bool(os.stat(self.src / rel).st_mode & stat.S_IXUSR)

    def held(self, rel: str):
        return (self.ws / rel).read_bytes(), bool(os.stat(self.ws / rel).st_mode & stat.S_IXUSR)

    def change_two(self):
        """A copy changed and a copy deleted; the person's own changes besides: a stub edited, a file added."""
        (self.ws / CHANGED).write_text("changed by a person\n")
        (self.ws / DELETED).unlink()
        with open(self.ws / "AGENTS.md", "a") as handle:
            handle.write("a person's own line\n")
        (self.ws / "notes.md").write_text("a file the manifest does not name\n")

    def files(self, events, kinds=("changed", "created")):
        return [(e["event"], e["path"]) for e in events if e["event"] in kinds]


class RefreshTest(Base):
    def test_exactly_the_changed_copies_are_written_and_reported(self):
        self.change_two()
        before = snapshot(self.ws)
        code, events, stderr = self.refresh()
        self.assertEqual(code, 0, stderr)
        self.assertEqual([e["step"] for e in events if e["event"] == "step"], REFRESH_STEPS)
        self.assertEqual(self.files(events), [("changed", CHANGED), ("created", DELETED)])
        self.assertEqual({k: events[-1][k] for k in ("event", "changed", "created", "unchanged", "dry_run", "notes")},
                         {"event": "done", "changed": 1, "created": 1, "unchanged": len(self.m["copies"]["files"]) - 2,
                          "dry_run": False, "notes": []})
        for rel in (CHANGED, DELETED):
            self.assertEqual(self.held(rel), self.source(rel), rel)
        after = snapshot(self.ws)
        written = {CHANGED, DELETED, "os-harness"}  # the two files, and the folder whose entries changed
        self.assertEqual(sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k) and k not in written), [])
        self.assertIn("a person's own line", (self.ws / "AGENTS.md").read_text())
        self.assertTrue((self.ws / "notes.md").exists())
        self.assertEqual(leftovers(self.ws), [])
        code, events, _ = self.refresh()  # a second refresh: nothing changed, nothing written
        self.assertEqual((code, self.files(events), events[-1]["changed"], events[-1]["created"]), (0, [], 0, 0))
        self.assertEqual(snapshot(self.ws), after)

    def test_the_executable_bit_alone_is_a_change(self):
        executable = next(rel for rel in self.m["copies"]["files"] if os.stat(self.src / rel).st_mode & stat.S_IXUSR)
        os.chmod(self.ws / executable, 0o644)
        os.chmod(self.ws / CHANGED, 0o755)
        code, events, _ = self.refresh()
        self.assertEqual((code, sorted(self.files(events))), (0, sorted([("changed", CHANGED), ("changed", executable)])))
        for rel in (CHANGED, executable):
            self.assertEqual(self.held(rel), self.source(rel), rel)

    def test_a_copy_with_a_second_name_is_replaced_and_the_other_name_keeps_the_old_bytes(self):
        """The rename replaces the name only: a file outside the workspace hard-linked to a copy is unchanged. The
        person's bytes keep the copy's size, so the copy is read and compared, whatever its link count; a second copy
        with a second name and the source's bytes is unchanged and never written."""
        (self.tmp / "outside").mkdir()
        other = self.tmp / "outside" / "core.py"
        os.link(self.ws / CHANGED, other)
        os.link(self.ws / "os-harness/harness.py", self.tmp / "outside" / "harness.py")
        data = (self.ws / CHANGED).read_bytes()
        person = bytes([data[0] ^ 1]) + data[1:]
        with open(self.ws / CHANGED, "r+b") as handle:  # in place: both names show the person's bytes
            handle.write(person)
        before = snapshot(self.tmp / "outside")
        code, events, stderr = self.refresh()
        self.assertEqual((code, self.files(events)), (0, [("changed", CHANGED)]), stderr)
        self.assertEqual(self.held(CHANGED), self.source(CHANGED))
        self.assertEqual(snapshot(self.tmp / "outside"), before)
        self.assertEqual(other.read_bytes(), person)
        self.assertEqual(os.stat(self.ws / "os-harness/harness.py").st_nlink, 2)

    def test_a_missing_folder_of_copies_is_made(self):
        shutil.rmtree(self.ws / TEMPLATES)
        code, events, _ = self.refresh()
        wanted = [rel for rel in self.m["copies"]["files"] if rel.startswith(TEMPLATES + "/")]
        self.assertEqual((code, self.files(events)), (0, [("created", rel) for rel in wanted]))
        for rel in wanted:
            self.assertEqual(self.held(rel), self.source(rel), rel)

    def test_dry_run_names_what_would_change_and_writes_nothing(self):
        self.change_two()
        before = snapshot(self.ws)
        code, events, _ = self.refresh("--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual([e["step"] for e in events if e["event"] == "step"], REFRESH_STEPS[:3])
        self.assertEqual(self.files(events, ("would-change", "would-create")), [("would-change", CHANGED), ("would-create", DELETED)])
        self.assertEqual(self.files(events), [])
        self.assertEqual((events[-1]["changed"], events[-1]["created"], events[-1]["dry_run"]), (1, 1, True))
        self.assertEqual(snapshot(self.ws), before)

    def test_a_leftover_of_a_killed_refresh_is_left_as_it_is(self):
        leftover = self.ws / "os-harness" / ".new-workspace-refresh-00000000deadbeef"
        leftover.write_text("a kill left this\n")
        (self.ws / CHANGED).write_text("changed\n")
        code, events, _ = self.refresh()
        self.assertEqual((code, self.files(events)), (0, [("changed", CHANGED)]))
        self.assertEqual(leftover.read_text(), "a kill left this\n")

    def test_a_link_path_that_holds_copies_is_noted_and_left(self):
        """Where links could not be made, the build copied the skill at the link's path: those files are noted, not
        refreshed. A link that is a link is never noted."""
        rel = ".claude/skills/paper-search"
        (self.ws / rel).unlink()
        shutil.copytree(self.ws / "research-skills-hub/open-paper-skills/paper-search", self.ws / rel)
        (self.ws / rel / "SKILL.md").write_text("an old copy\n")
        before = snapshot(self.ws / ".claude")
        code, events, _ = self.refresh()
        self.assertEqual(code, 0)
        self.assertEqual([e for e in events if e["event"] == "note"], [{"event": "note", "code": "link-holds-copies", "path": rel}])
        self.assertEqual(events[-1]["notes"], [{"code": "link-holds-copies", "path": rel}])
        self.assertEqual(snapshot(self.ws / ".claude"), before)

    def test_the_example_and_both_git_folders_are_never_touched(self):
        import test_example as te  # a small example committed in a repository in this test's own folder
        src, tree, pin = te.small_source(self, self.tmp / "with-example")
        ws = self.tmp / "ws-example"
        code, events, stderr = s.run(src, str(ws), "--example", "small_ex")
        self.assertEqual(code, 0, stderr)
        place = ws / te.PLACE
        (ws / CHANGED).write_text("changed\n")
        (place / "a.md").write_text("the person's own edit of the example\n")
        before = {"git": snapshot(ws / ".git"), "example-git": snapshot(place / ".git"), "example": snapshot(place),
                  "idea": snapshot(ws / "ideas")}
        code, events, stderr = s.run(src, "--refresh", str(ws))
        self.assertEqual((code, self.files(events)), (0, [("changed", CHANGED)]), stderr)
        self.assertEqual({"git": snapshot(ws / ".git"), "example-git": snapshot(place / ".git"), "example": snapshot(place),
                          "idea": snapshot(ws / "ideas")}, before)


class TargetTest(Base):
    def assertRefused(self, target: Path, reason: str, **detail):
        before = snapshot(self.tmp)
        code, events, stderr = self.refresh(target=target)
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": reason, **detail}), stderr)
        self.assertEqual(snapshot(self.tmp), before, "a refused refresh wrote something")

    def test_a_missing_target_is_refused_and_never_made(self):
        self.assertRefused(self.tmp / "absent", "no-workspace")
        self.assertFalse(os.path.lexists(self.tmp / "absent"))
        self.assertRefused(self.tmp / "absent" / "below", "no-workspace")

    def test_a_file_or_a_link_is_not_a_folder(self):
        (self.tmp / "file").write_text("x")
        os.symlink(self.ws, self.tmp / "link-to-ws")
        self.assertRefused(self.tmp / "file", "not-a-folder")
        self.assertRefused(self.tmp / "link-to-ws", "not-a-folder")

    def test_a_folder_without_a_marker_is_not_a_workspace(self):
        for marker in MARKERS:
            with self.subTest(marker=marker):
                aside = self.tmp / "aside"
                os.rename(self.ws / marker, aside)
                try:
                    self.assertRefused(self.ws, "not-a-workspace", marker=marker)
                    os.symlink(aside, self.ws / marker)  # a marker that is a link is no marker
                    self.assertRefused(self.ws, "not-a-workspace", marker=marker)
                finally:
                    if os.path.islink(self.ws / marker):
                        os.unlink(self.ws / marker)
                    os.rename(aside, self.ws / marker)
        folder = self.ws / "os-harness"  # a link at a marker's folder
        os.rename(folder, self.tmp / "os-harness-aside")
        os.symlink(self.tmp / "os-harness-aside", folder)
        self.assertRefused(self.ws, "not-a-workspace", marker="os-harness/harness.py")

    def test_the_source_a_folder_inside_it_or_one_holding_it(self):
        self.assertRefused(self.src, "target-inside-source")
        self.assertRefused(self.src / "os-harness", "target-inside-source")
        inner = s.make_source(self.ws / "inner")  # a source inside this workspace
        before = snapshot(self.tmp)
        code, events, _ = s.run(inner, "--refresh", str(self.ws))
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "source-inside-target"}))
        self.assertEqual(snapshot(self.tmp), before)

    def test_a_workspace_inside_a_folder_named_git_is_refused(self):
        (self.tmp / "x" / ".GIT").mkdir(parents=True)
        os.rename(self.ws, self.tmp / "x" / ".GIT" / "ws")
        self.assertRefused(self.tmp / "x" / ".GIT" / "ws", "target-in-git")

    def test_a_folder_named_git_reached_through_a_linked_parent_is_refused(self):
        """The target's parent is taken by its real path: `link-to-git/inner/ws`, the link pointing at `repo/.GIT`,
        is inside a folder named .git, and nothing is written there."""
        (self.tmp / "repo" / ".GIT" / "inner").mkdir(parents=True)
        os.rename(self.ws, self.tmp / "repo" / ".GIT" / "inner" / "ws")
        os.symlink(self.tmp / "repo" / ".GIT", self.tmp / "link-to-git")
        (self.tmp / "repo" / ".GIT" / "inner" / "ws" / CHANGED).write_text("a copy a refresh would rewrite\n")
        self.assertRefused(self.tmp / "link-to-git" / "inner" / "ws", "target-in-git")


class BlockedTest(Base):
    """A link at a copy's name or at a folder on the way, anything but a regular file at a copy's name, and a file
    where a folder of copies should be: each refused in the look pass, with nothing written anywhere, the place a
    link points to included."""

    def assertBlocked(self, path: str, rule: str):
        (self.ws / DELETED).unlink()  # a copy the refresh would otherwise write
        if os.path.lexists(self.ws / ".python-version"):
            (self.ws / ".python-version").unlink()  # and one before every blocked place: the look ends before any write
        before = snapshot(self.tmp)
        code, events, stderr = self.refresh()
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "refresh-blocked", "path": path, "rule": rule}), stderr)
        self.assertEqual(self.files(events), [])
        self.assertEqual(snapshot(self.tmp), before, "a blocked refresh wrote something")

    def test_a_link_at_a_copys_name(self):
        (self.tmp / "outside").mkdir()
        (self.tmp / "outside" / "core.py").write_text("the place the link points to\n")
        (self.ws / CHANGED).unlink()
        os.symlink(self.tmp / "outside" / "core.py", self.ws / CHANGED)
        self.assertBlocked(CHANGED, "link")
        self.assertEqual((self.tmp / "outside" / "core.py").read_text(), "the place the link points to\n")

    def test_a_link_at_a_folder_on_the_way(self):
        os.rename(self.ws / TEMPLATES, self.tmp / "templates-outside")
        os.symlink(self.tmp / "templates-outside", self.ws / TEMPLATES)
        first = next(rel for rel in self.m["copies"]["files"] if rel.startswith(TEMPLATES + "/"))
        (self.tmp / "templates-outside" / first[len(TEMPLATES) + 1:]).write_text("a refresh through the link would rewrite this\n")
        self.assertBlocked(TEMPLATES, "link")

    def test_a_folder_or_a_fifo_at_a_copys_name(self):
        (self.ws / CHANGED).unlink()
        (self.ws / CHANGED).mkdir()
        self.assertBlocked(CHANGED, "not-a-file")
        (self.ws / CHANGED).rmdir()
        os.mkfifo(self.ws / CHANGED)
        (self.ws / DELETED).write_text("x")  # for assertBlocked to delete again
        self.assertBlocked(CHANGED, "not-a-file")

    def test_a_file_where_a_folder_of_copies_should_be(self):
        shutil.rmtree(self.ws / TEMPLATES)
        (self.ws / TEMPLATES).write_text("not a folder\n")
        self.assertBlocked(TEMPLATES, "not-a-folder")


class CommandTest(Base):
    def test_no_program_is_started_and_no_source_file_is_executed(self):
        self.change_two()
        module = self.module()
        stop = AssertionError("refresh started a program or executed a source file")
        starts = ["system", "popen", "fork", "posix_spawn", "posix_spawnp", *(n for n in dir(os) if n.startswith(("exec", "spawn")))]
        with ExitStack() as patched:
            for target, name in [(module, "load_git"), (module, "load_renderer"), (module, "exec_source"), (subprocess, "Popen"),
                                 *((os, n) for n in starts if hasattr(os, n))]:
                patched.enter_context(mock.patch.object(target, name, side_effect=stop))
            code, events = self.in_process(module)
        self.assertEqual((code, self.files(events)), (0, [("changed", CHANGED), ("created", DELETED)]))

    def test_usage_errors(self):
        before = snapshot(self.tmp)
        for args in (("--refresh", str(self.ws), str(self.tmp / "other")),
                     ("--refresh", str(self.ws), "--build-example-bundle", str(self.tmp / "b.bundle")),
                     ("--refresh", str(self.ws), "--example", "nanochat_cpu"),
                     (str(self.tmp / "other"), "--dry-run"),
                     ("--build-example-bundle", str(self.tmp / "b.bundle"), "--dry-run")):
            with self.subTest(args=args):
                code, events, _ = s.run(self.src, *args)
                self.assertEqual((code, events), (2, []))
        self.assertEqual(snapshot(self.tmp), before)

    def test_the_source_is_held_to_the_manifest_as_for_a_build(self):
        (self.src / CHANGED).unlink()
        (self.ws / DELETED).unlink()
        before = snapshot(self.ws)
        code, events, _ = self.refresh()
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "bad-manifest", "entry": CHANGED, "rule": "missing"}))
        self.assertEqual(snapshot(self.ws), before)

    def test_a_write_that_fails_ends_the_run_with_what_changed_reported(self):
        self.change_two()
        module = self.module()
        real = os.rename
        calls = []

        def second_fails(*args, **kwargs):
            calls.append(args)
            if len(calls) == 2:
                raise OSError(28, "No space left on device")
            return real(*args, **kwargs)

        with mock.patch.object(os, "rename", side_effect=second_fails):
            code, events = self.in_process(module)
        self.assertEqual((code, self.files(events)), (1, [("changed", CHANGED)]))
        self.assertEqual((events[-1]["event"], events[-1]["reason"], events[-1]["path"], events[-1]["errno"]),
                         ("failed", "cannot-write", DELETED, "ENOSPC"))  # the copy being written is named
        self.assertEqual(self.held(CHANGED), self.source(CHANGED))
        self.assertFalse(os.path.lexists(self.ws / DELETED))
        self.assertEqual(leftovers(self.ws), [])


class NewFileTest(Base):
    """The new file beside a copy's name is created exclusively and never through a link: a file or a link already
    at that name (a leftover, or planted) is never written through, and the run ends cannot-write."""

    def test_something_at_the_new_files_name_is_never_written_through(self):
        (self.tmp / "outside").mkdir()
        outside = self.tmp / "outside" / "target"
        outside.write_text("the place a link points to\n")
        name = ".new-workspace-refresh-00000000feedface"
        for case in ("a file", "a link"):
            with self.subTest(case=case):
                planted = self.ws / "os-harness" / name
                if case == "a file":
                    planted.write_bytes(b"x" * (len((self.src / CHANGED).read_bytes()) + 100))  # longer than the source
                else:
                    os.symlink(outside, planted)
                (self.ws / CHANGED).write_text("changed\n")
                module = self.module()
                before = {"ws": snapshot(self.ws), "outside": snapshot(self.tmp / "outside")}
                with mock.patch.object(module.secrets, "token_hex", return_value="00000000feedface"):
                    code, events = self.in_process(module)
                self.assertEqual((code, self.files(events), events[-1]["reason"]), (1, [], "cannot-write"))
                self.assertEqual({"ws": snapshot(self.ws), "outside": snapshot(self.tmp / "outside")}, before)
                os.unlink(planted)


class StopTest(Base):
    """Each of the four handled stops, sent to the command itself while it looks, and while it writes a copy: the
    look ends with nothing written; a write is finished and reported before the stop takes effect, and no new file
    is left beside it."""

    def each_stop(self):
        """(signal, a fresh workspace with two copies to write) for each handled stop."""
        module = self.module()
        for number, sig in enumerate(module.STOP_SIGNALS):
            with self.subTest(signal=signal.Signals(sig).name):
                self.ws = self.tmp / f"ws-{number}"
                code, events, stderr = s.run(self.src, str(self.ws))
                self.assertEqual(code, 0, stderr)
                self.change_two()
                yield sig

    def test_a_stop_during_the_look_writes_nothing(self):
        for sig in self.each_stop():
            module = self.module()
            real = module.look
            before = snapshot(self.ws)

            def stop_then_look(*args, **kwargs):
                os.kill(os.getpid(), sig)
                return real(*args, **kwargs)

            with mock.patch.object(module, "look", side_effect=stop_then_look):
                code, events = self.in_process(module)
            self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "interrupted"}))
            self.assertEqual(snapshot(self.ws), before)

    def test_a_stop_during_a_write_lets_that_copy_land_whole(self):
        for sig in self.each_stop():
            module = self.module()
            real = os.write
            sent = []

            def stop_then_write(fd, data):
                if not sent:
                    sent.append(True)
                    os.kill(os.getpid(), sig)
                return real(fd, data)

            with mock.patch.object(os, "write", side_effect=stop_then_write):
                code, events = self.in_process(module)
            self.assertEqual((code, self.files(events), events[-1]), (1, [("changed", CHANGED)], {"event": "failed", "reason": "interrupted"}))
            self.assertEqual(self.held(CHANGED), self.source(CHANGED))
            self.assertFalse(os.path.lexists(self.ws / DELETED))
            self.assertEqual(leftovers(self.ws), [])


if __name__ == "__main__":
    unittest.main()
