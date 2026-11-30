"""The example project (README.md, "The example"): one commit, pinned, from the source's committed tree or from a
bundle at the manifest's place; its .git allowlist and files; the bundle-building command; and each guard, by a
test that fails when that guard alone is removed.

Most tests use a small example committed in a Git repository made in the test's own folder, with the identity on
the command line only, and the manifest's pin set to that example's commit. The tests of the real example read
this checkout's Git (read-only) and skip, with the reason, where the source is not a checkout or lacks the idea
file (the import kit's default export has neither)."""

from __future__ import annotations

import errno
import hashlib
import io
import json
import os
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import support as s

EXAMPLE_STEPS = ["read-manifest", "check-target", "find-git", "git-init", "example-commit", "example-checkout", "copy-files",
                 "write-stubs", "make-links", "render-viz", "move-into-place"]
BUNDLE_STEPS = ["read-manifest", "check-target", "find-git", "example-commit", "example-checkout", "move-into-place"]
SMALL = {"a.md": b"hello\n", "sub/b.txt": b"x\r\ny\n", "sub/.gitkeep": b""}
PLACE = "projects-folder/small_ex"
IDEA = "ideas/small-idea.md"
IDENTITY = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]  # on the command line only
EVENTS = ["applypatch-msg", "pre-applypatch", "post-applypatch", "pre-commit", "pre-merge-commit", "prepare-commit-msg",
          "commit-msg", "post-commit", "pre-rebase", "post-checkout", "post-merge", "pre-push", "pre-receive", "update",
          "proc-receive", "post-receive", "post-update", "reference-transaction", "push-to-checkout", "pre-auto-gc",
          "post-rewrite", "sendemail-validate", "fsmonitor-watchman", "p4-changelist", "p4-prepare-changelist",
          "p4-post-changelist", "p4-pre-submit", "post-index-change"]


def found_git(test):
    pg = s.project_git()
    command, reason = pg.locate(s.ROOT)
    if command is None:
        test.skipTest(f"no Git by project_git's rule ({reason})")
    return pg, command


def git(test, cwd: Path, *args: str, stdin: bytes = None) -> bytes:
    """Git in a test's own repository, with project_git's environment (no global or system config)."""
    pg, command = found_git(test)
    done = subprocess.run([*command, *args], cwd=cwd, env=pg.git_env(), input=stdin, capture_output=True, timeout=60)
    if done.returncode != 0:
        raise AssertionError(f"git {args}: {done.stderr.decode(errors='replace')[:400]}")
    return done.stdout


def set_example(src: Path, tree: str, **extra) -> str:
    """Point a source's manifest at the small example and pin the commit its tree makes; the pinned id."""
    module = s.load_module(src / s.SCRIPT_REL, f"new_workspace_pin_{abs(hash((str(src), tree)))}")
    pinned = []

    def change(data):
        data["example"].update({"name": "small_ex", "source": PLACE, "path": PLACE, "copies": [IDEA], **extra})
        if "commit" not in extra:
            data["example"]["commit"] = module.example_commit_id(tree, module.read_example(data))
        pinned.append(data["example"]["commit"])

    s.edit_manifest(src, change)
    return pinned[0]


def small_source(test, base: Path, files=None, index=(), whole=False) -> tuple:
    """(source, tree id, pinned id): a plain-folder source made a Git repository holding the small example (and,
    with `whole`, every file of the source, so a clone or linked worktree of it is a source too). `index` puts
    (mode, bytes or an id, path below the example) entries straight into the index: links, executables,
    gitlinks, and names a case-folding volume cannot hold side by side."""
    src = s.make_source(base)
    (src / "ideas").mkdir(exist_ok=True)
    (src / IDEA).write_text("# A small idea\n")
    for rel, data in (SMALL if files is None else files).items():
        (src / PLACE / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / PLACE / rel).write_bytes(data)
    git(test, src, "init", "-q", "--template=", "-b", "main")
    git(test, src, "add", "-A" if whole else PLACE)
    for mode, data, rel in index:
        oid = data if isinstance(data, str) else git(test, src, "hash-object", "-w", "--stdin", stdin=data).decode().strip()
        git(test, src, "update-index", "--add", "--cacheinfo", f"{mode},{oid},{PLACE}/{rel}")
    git(test, src, *IDENTITY, "commit", "-q", "-m", "small example")
    tree = git(test, src, "rev-parse", f"HEAD:{PLACE}").decode().strip()
    return src, tree, set_example(src, tree)


def plain_source(base: Path, like: Path, bundle: bytes = None) -> Path:
    """A plain-folder source (no repository) with `like`'s manifest and idea, and `bundle` at the manifest's place."""
    src = s.make_source(base)
    shutil.copy2(like / s.TEMPLATE_REL / "manifest.json", src / s.TEMPLATE_REL / "manifest.json")
    (src / "ideas").mkdir(exist_ok=True)
    shutil.copy2(like / IDEA, src / IDEA)
    if bundle is not None:
        place = src / json.loads((src / s.TEMPLATE_REL / "manifest.json").read_text())["example"]["bundle"]
        place.write_bytes(bundle)
    return src


def snapshot(root: Path) -> dict:
    """Every entry under `root`: kind, size, modification time, and a file's digest; a folder's time included."""
    found = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            info = os.lstat(path)
            digest = hashlib.sha256(path.read_bytes()).hexdigest() if stat.S_ISREG(info.st_mode) else ""
            found[str(path.relative_to(root))] = (stat.S_IFMT(info.st_mode), info.st_size, info.st_mtime_ns, digest)
    found["."] = os.lstat(root).st_mtime_ns
    return found


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="template-example-")).resolve()
        self.addCleanup(self._remove, self.tmp)
        self.out = self.tmp / "out"
        self.out.mkdir()

    @staticmethod
    def _remove(path: Path):
        for dirpath, dirnames, filenames in os.walk(path):
            for name in dirnames + filenames:
                p = os.path.join(dirpath, name)
                if not os.path.islink(p):
                    os.chmod(p, 0o755)
        shutil.rmtree(path)

    def module(self, src: Path):
        return s.load_module(src / s.SCRIPT_REL, f"new_workspace_example_{id(self)}_{len(os.listdir(self.tmp))}")

    def main(self, module, src: Path, *args: str):
        """main() in this process, for patching; it must leave the signal mask and the stop handlers as it found them."""
        buffer = io.StringIO()
        before = s.signal_state(module)
        with redirect_stdout(buffer), mock.patch.object(sys, "stderr", io.StringIO()) as err:
            code = module.main([*args, "--json"], script=src / s.SCRIPT_REL)
        self.assertEqual(s.signal_state(module), before, "main left the signal mask or a stop handler changed")
        return code, [json.loads(line) for line in buffer.getvalue().splitlines()], err.getvalue()

    def steps(self, events):
        return [e["step"] for e in events if e["event"] == "step"]

    def leftovers(self, folder: Path = None):
        return sorted(n for n in os.listdir(folder or self.out) if n.startswith((".new-workspace-", ".example-")))

    def assertNothingLeft(self, target: Path):
        self.assertFalse(os.path.lexists(target), "the target was written")
        self.assertEqual(self.leftovers(target.parent), [])

    def bundle_of(self, src: Path) -> bytes:
        code, events, stderr = s.run(src, "--build-example-bundle", str(self.tmp / "made.bundle"))
        self.assertEqual(code, 0, stderr)
        return (self.tmp / "made.bundle").read_bytes()

    def craft_bundle(self, repo: Path, tree: str, module, extra=()) -> tuple:
        """(bundle bytes, commit id): the commit the manifest's constants make for `tree`, written into the test's
        repository, and a pack of exactly that commit's objects plus `extra` ids, under the exact header."""
        ex = module.read_example(json.loads((repo / s.TEMPLATE_REL / "manifest.json").read_text()))
        body = module.commit_body(tree, ex)
        commit = git(self, repo, "hash-object", "-t", "commit", "-w", "--stdin", stdin=body).decode().strip()
        ids = [line.split(" ")[0] for line in git(self, repo, "rev-list", "--objects", commit).decode().splitlines()]
        pack = git(self, repo, "pack-objects", "--stdout", "-q", stdin=("\n".join([*ids, *extra]) + "\n").encode())
        return b"# v2 git bundle\n" + commit.encode() + b" refs/heads/main\n\n" + pack, commit


class RouteTest(Base):
    def test_a_workspace_gets_the_example_from_the_committed_tree_never_the_checkout(self):
        src, tree, pin = small_source(self, self.tmp)
        (src / PLACE / "a.md").write_text("an uncommitted edit\n")
        (src / PLACE / "untracked.md").write_text("never committed\n")
        target = self.out / "ws"
        code, events, stderr = s.run(src, str(target), "--example", "small_ex")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.steps(events), EXAMPLE_STEPS)
        self.assertEqual(events[-1]["example"], {"name": "small_ex", "commit": pin, "from": "repository"})
        place = target / PLACE
        files = {p.relative_to(place).as_posix(): p.read_bytes() for p in place.rglob("*") if p.is_file() and ".git" not in p.parts}
        self.assertEqual(files, SMALL)
        for rel in SMALL:
            self.assertFalse(os.stat(place / rel).st_mode & 0o111, rel)
        git_dir = sorted(p.relative_to(place / ".git").as_posix() for p in (place / ".git").rglob("*"))
        pack = [n for n in git_dir if n.startswith("objects/pack/")]
        self.assertEqual([n for n in git_dir if n not in pack],
                         ["HEAD", "config", "index", "objects", "objects/info", "objects/pack", "refs", "refs/heads",
                          "refs/heads/main", "refs/tags"])
        self.assertEqual(sorted(n.rsplit(".", 1)[1] for n in pack) in (["idx", "pack"], ["idx", "pack", "rev"]), True, pack)
        self.assertEqual((place / ".git/refs/heads/main").read_text(), pin + "\n")
        self.assertEqual((target / IDEA).read_bytes(), (src / IDEA).read_bytes())
        m = s.manifest()
        for dest, edition in m["example"]["stubs"].items():
            self.assertEqual((target / dest).read_bytes(), (s.TEMPLATE / edition).read_bytes(), dest)
        self.assertEqual(sorted(n for n in os.listdir(target) if n.startswith(".example-")), [])
        log = git(self, place, "log", "--format=%H %T %an <%ae> %ad %cn <%ce> %cd %s", "--date=raw").decode()
        ex = m["example"]
        self.assertEqual(log, f"{pin} {tree} {ex['author']} {ex['date']} {ex['author']} {ex['date']} Example project nanochat_cpu\n")

    def test_the_index_is_read_trees_and_reads_clean(self):
        """The index Python writes holds read-tree's entries (read-tree adds a cache-tree extension), and both
        git_state.py's read and a plain status see nothing changed."""
        src, tree, pin = small_source(self, self.tmp)
        target = self.out / "ws"
        self.assertEqual(s.run(src, str(target), "--example", "small_ex")[0], 0)
        place = target / PLACE
        copy = self.tmp / "copy"
        shutil.copytree(place, copy)
        (copy / ".git" / "index").unlink()
        git(self, copy, "read-tree", pin)
        ours, theirs = (place / ".git/index").read_bytes(), (copy / ".git/index").read_bytes()
        self.assertEqual(theirs[: len(ours) - 20], ours[:-20])
        self.assertEqual(git(self, place, "--no-optional-locks", "status", "--porcelain", "--untracked-files=all"), b"")
        probe = ("import json, sys; sys.path.insert(0, 'os-harness'); import git_state; "
                 "print(json.dumps(git_state.read_git(sys.argv[1])))")
        done = subprocess.run([sys.executable, "-I", "-B", "-c", probe, str(place)], cwd=target, capture_output=True,
                              text=True, timeout=60)  # the workspace's own git_state.py, as check_workspace.py runs it
        state = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertEqual((state.get("head"), state.get("branch"), state.get("changed"), state.get("untracked")), (pin, "main", [], []))

    def test_nothing_names_the_build_the_source_or_a_person(self):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        name = ".new-workspace-feedfacecafe0042"
        target = self.out / "ws"
        with mock.patch.object(module, "build_name", return_value=name):
            code, events, _ = self.main(module, src, str(target), "--example", "small_ex")
        self.assertEqual(code, 0, events)
        words = [name.encode(), str(self.out / name).encode(), str(src).encode(), str(s.ROOT).encode(),
                 b"alternates", socket.gethostname().split(".")[0].encode()]
        try:
            words.append(os.getlogin().encode())
        except OSError:
            pass
        for path in (target / PLACE / ".git").rglob("*"):
            if path.is_file() and path.parent.name != "pack":  # the pack holds the pinned objects, compressed
                data = path.read_bytes()
                with self.subTest(path=str(path.relative_to(target))):
                    self.assertEqual([w for w in words if w and w in data], [])

    def test_from_a_bundle_the_same_commit_and_files(self):
        src, tree, pin = small_source(self, self.tmp / "repo")
        bundle = self.bundle_of(src)
        plain = plain_source(self.tmp / "plain", src, bundle)
        self.assertFalse(os.path.lexists(plain / ".git"))
        target = self.out / "ws"
        code, events, stderr = s.run(plain, str(target), "--example", "small_ex")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(events[-1]["example"], {"name": "small_ex", "commit": pin, "from": "bundle"})
        files = {p.relative_to(target / PLACE).as_posix(): p.read_bytes() for p in (target / PLACE).rglob("*")
                 if p.is_file() and ".git" not in p.parts}
        self.assertEqual(files, SMALL)

    def test_a_repository_wins_over_a_bundle_lying_in_it(self):
        src, tree, pin = small_source(self, self.tmp)
        place = src / json.loads((src / s.TEMPLATE_REL / "manifest.json").read_text())["example"]["bundle"]
        place.write_bytes(b"not a bundle")
        code, events, stderr = s.run(src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]["example"]["from"]), (0, "repository"), stderr)

    def test_the_bundle_building_command_checks_its_bundle_out_and_leaves_only_its_file(self):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.example_checkout
        seen = []

        def checkout(*args, **kwargs):
            seen.append(args[4])
            return real(*args, **kwargs)

        out = self.out / "small.bundle"
        with mock.patch.object(module, "example_checkout", side_effect=checkout):
            code, events, _ = self.main(module, src, "--build-example-bundle", str(out))
        self.assertEqual(code, 0, events)
        self.assertEqual(self.steps(events), BUNDLE_STEPS)
        self.assertEqual(events[-1], {"event": "done", "bundle": str(out), "commit": pin})
        self.assertEqual(len(seen), 1)
        self.assertEqual(os.listdir(self.out), ["small.bundle"])
        self.assertTrue(out.read_bytes().startswith(b"# v2 git bundle\n" + pin.encode() + b" refs/heads/main\n\nPACK"))
        self.assertEqual(os.stat(out).st_nlink, 1)

    def test_without_the_example_nothing_of_it_is_read_or_run(self):
        src = s.make_source(self.tmp)  # no repository, no idea file
        module = self.module(src)
        names = ("example_bundle", "example_checkout", "bundle_from_repository", "bundle_from_file", "check_example")
        patches = [mock.patch.object(module, n, side_effect=AssertionError(n)) for n in names]
        for patch in patches:
            patch.start()
        try:
            code, events, _ = self.main(module, src, str(self.out / "ws"))
        finally:
            for patch in patches:
                patch.stop()
        self.assertEqual(code, 0, events)
        self.assertNotIn("example", events[-1])
        self.assertEqual(self.steps(events), list(module.STEPS))


class SourceUntouchedTest(Base):
    """Nothing is written into the source's repository: no object, lock, index, ref, or time, whatever its shape."""

    def build_unchanged(self, root: Path, git_dir: Path, target: Path):
        before = snapshot(git_dir)
        code, events, stderr = s.run(root, str(target), "--example", "small_ex")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(events[-1]["example"]["from"], "repository")
        after = snapshot(git_dir)
        self.assertEqual(sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k)), [])

    def test_a_plain_repository(self):
        src, tree, pin = small_source(self, self.tmp, whole=True)
        self.build_unchanged(src, src / ".git", self.out / "ws")

    def test_a_linked_worktree(self):
        src, tree, pin = small_source(self, self.tmp, whole=True)
        git(self, src, "worktree", "add", "-q", str(self.tmp / "wt"), "HEAD")
        self.assertTrue((self.tmp / "wt" / ".git").is_file())
        set_example(self.tmp / "wt", tree)
        self.build_unchanged(self.tmp / "wt", src / ".git", self.out / "ws")

    def test_a_shallow_clone(self):
        src, tree, pin = small_source(self, self.tmp, whole=True)
        git(self, src, *IDENTITY, "commit", "-q", "--allow-empty", "-m", "second")
        git(self, self.tmp, "clone", "-q", "--depth", "1", "--no-local", f"file://{src}", str(self.tmp / "shallow"))
        self.assertTrue((self.tmp / "shallow" / ".git" / "shallow").is_file())
        set_example(self.tmp / "shallow", tree)
        self.build_unchanged(self.tmp / "shallow", self.tmp / "shallow" / ".git", self.out / "ws")

    def test_a_packed_repository_that_already_holds_the_commit(self):
        """Where `git commit-tree` would touch the source's pack (it freshens an object an alternate holds)."""
        src, tree, pin = small_source(self, self.tmp, whole=True)
        made = self.tmp / "made.bundle"
        self.assertEqual(s.run(src, "--build-example-bundle", str(made))[0], 0)
        git(self, src, "bundle", "unbundle", str(made))
        self.assertEqual(git(self, src, "cat-file", "-t", pin), b"commit\n")
        self.build_unchanged(src, src / ".git", self.out / "ws")


class TreeRuleTest(Base):
    CASES = {  # name: ((mode, bytes or an id, path put into the index), the entry refused)
        "a link": (("120000", b"a.md", "link.md"), "link.md"),
        "an executable": (("100755", b"#!/bin/sh\n", "run.sh"), "run.sh"),
        "a gitlink": (("160000", "1" * 40, "sub/module"), "sub/module"),
        "a .env": (("100644", b"KEY=x\n", "sub/.env"), "sub/.env"),
        "a case duplicate": (("100644", b"other\n", "A.md"), "a.md"),  # the second of A.md and a.md in Git's order
        "a name outside the manifest set": (("100644", b"x\n", "sub/a name.md"), "sub/a name.md"),
    }

    def test_a_tree_not_in_gits_own_form_from_a_bundle(self):
        """A tree whose entries are out of Git's order (made with hash-object --literally): its id is not the one
        Git's form gives, so it is refused as it is parsed."""
        src, tree, _ = small_source(self, self.tmp)
        module = self.module(src)
        blob = git(self, src, "hash-object", "-w", "--stdin", stdin=b"hello\n").decode().strip()
        body = b"100644 b.md\0" + bytes.fromhex(blob) + b"100644 a.md\0" + bytes.fromhex(blob)
        unsorted = git(self, src, "hash-object", "--literally", "-t", "tree", "-w", "--stdin", stdin=body).decode().strip()
        bundle, commit = self.craft_bundle(src, unsorted, module)
        set_example(src, unsorted, commit=commit)
        plain = plain_source(self.tmp / "plain", src, bundle)
        code, events, _ = s.run(plain, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-tree", "entry": "", "mode": "040000"}))
        self.assertNothingLeft(self.out / "ws")

    def test_each_entry_the_rule_refuses_from_the_repository(self):
        for name, (entry, refused) in self.CASES.items():
            with self.subTest(case=name):
                src, tree, pin = small_source(self, self.tmp / name.replace(" ", "-"), index=[entry])
                target = self.out / name.replace(" ", "-")
                code, events, _ = s.run(src, str(target), "--example", "small_ex")
                self.assertEqual((code, events[-1]["reason"], events[-1]["entry"], events[-1]["mode"]),
                                 (1, "example-tree", refused, entry[0]), events[-1])
                self.assertEqual(self.steps(events)[-1], "example-commit")
                self.assertNothingLeft(target)

    def test_each_entry_the_rule_refuses_from_a_bundle(self):
        """No ls-tree runs here: the rule is applied to Python's own parse of the objects Git lists."""
        for name, (entry, refused) in self.CASES.items():
            with self.subTest(case=name):
                base = self.tmp / name.replace(" ", "-")
                src, tree, _ = small_source(self, base, index=[entry])
                module = self.module(src)
                bundle, commit = self.craft_bundle(src, tree, module)
                set_example(src, tree, commit=commit)
                plain = plain_source(base / "plain", src, bundle)
                target = self.out / name.replace(" ", "-")
                code, events, _ = s.run(plain, str(target), "--example", "small_ex")
                self.assertEqual((code, events[-1]["reason"], events[-1]["entry"], events[-1]["mode"]),
                                 (1, "example-tree", refused, entry[0]), events[-1])
                self.assertEqual(self.steps(events)[-1], "example-checkout")
                self.assertNothingLeft(target)


class RefusalTest(Base):
    def test_a_head_without_the_example(self):
        src, tree, pin = small_source(self, self.tmp)
        s.edit_manifest(src, lambda data: data["example"].update({"source": "projects-folder/absent"}))
        code, events, _ = s.run(src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-source", "rule": "not-in-head"}))
        self.assertNothingLeft(self.out / "ws")

    def test_a_stale_pin_names_the_id_it_got(self):
        src, tree, pin = small_source(self, self.tmp)
        s.edit_manifest(src, lambda data: data["example"].update({"commit": "0" * 40}))
        code, events, _ = s.run(src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-commit", "expected": "0" * 40, "got": pin}))
        self.assertNothingLeft(self.out / "ws")

    def test_a_listing_over_its_cap_ends_the_run(self):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        with mock.patch.object(module, "LISTING_CAP", 40):
            code, events, _ = self.main(module, src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]["reason"], self.steps(events)[-1]), (1, "git-failed", "example-commit"))
        self.assertNothingLeft(self.out / "ws")

    def test_an_object_folder_an_alternates_file_cannot_hold(self):
        module = s.load_module(s.TEMPLATE / "new_workspace.py", "new_workspace_alternates")
        self.assertEqual(module.alternates_line(b"/x/objects\n"), b"/x/objects\n")
        for answer in (b"x/objects\n", b"/x\nobjects\n", b"/x\robjects\n", b'"/x/objects"\n', b"#/x\n", b"", b"/x\xff\n"):
            with self.subTest(answer=answer):
                with self.assertRaises(module.Refused) as caught:
                    module.alternates_line(answer)
                self.assertEqual((caught.exception.reason, caught.exception.detail), ("example-source", {"rule": "objects"}))
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.run_git

        def relative(pg, git_, repo, args, sink, step):
            real(pg, git_, repo, args, sink, step)
            if args[0] == "rev-parse":
                sink.data[:] = b"relative/objects\n"

        with mock.patch.object(module, "run_git", side_effect=relative):
            code, events, _ = self.main(module, src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-source", "rule": "objects"}))
        self.assertNothingLeft(self.out / "ws")

    def test_no_repository_and_no_bundle_is_refused_and_never_falls_back_to_the_files(self):
        src, tree, pin = small_source(self, self.tmp / "repo")
        plain = plain_source(self.tmp / "plain", src)
        for rel, data in SMALL.items():  # the example's files on disk, which are never used
            (plain / PLACE / rel).parent.mkdir(parents=True, exist_ok=True)
            (plain / PLACE / rel).write_bytes(data)
        code, events, _ = s.run(plain, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-source", "rule": "none"}))
        self.assertNothingLeft(self.out / "ws")
        code, events, _ = s.run(plain, "--build-example-bundle", str(self.out / "b.bundle"))
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-source", "rule": "no-repository"}))
        self.assertEqual(os.listdir(self.out), [])

    def test_a_bundle_that_is_not_exactly_the_pinned_one(self):
        src, tree, pin = small_source(self, self.tmp / "repo")
        good = self.bundle_of(src)
        head = b"# v2 git bundle\n" + pin.encode() + b" refs/heads/main\n\n"
        pack = good[len(head):]
        other = "1" * 40
        cases = {
            "a second ref": (b"# v2 git bundle\n" + pin.encode() + b" refs/heads/main\n" + pin.encode() + b" refs/tags/t\n\n" + pack,
                             {"reason": "example-bundle", "rule": "header"}),
            "a prerequisite": (b"# v2 git bundle\n-" + other.encode() + b" x\n" + pin.encode() + b" refs/heads/main\n\n" + pack,
                               {"reason": "example-bundle", "rule": "header"}),
            "version 3": (b"# v3 git bundle\n@object-format=sha1\n" + pin.encode() + b" refs/heads/main\n\n" + pack,
                          {"reason": "example-bundle", "rule": "header"}),
            "another commit": (b"# v2 git bundle\n" + other.encode() + b" refs/heads/main\n\n" + pack,
                               {"reason": "example-commit", "expected": pin, "got": other}),
            "not a bundle": (b"PACK" + pack, {"reason": "example-bundle", "rule": "header"}),
        }
        for name, (data, expected) in cases.items():
            with self.subTest(case=name):
                plain = plain_source(self.tmp / name.replace(" ", "-"), src, data)
                target = self.out / name.replace(" ", "-")
                code, events, _ = s.run(plain, str(target), "--example", "small_ex")
                self.assertEqual((code, events[-1]), (1, {"event": "failed", **expected}))
                self.assertNothingLeft(target)

    def test_a_bundle_that_is_a_link_or_too_large(self):
        src, tree, pin = small_source(self, self.tmp / "repo")
        bundle = self.bundle_of(src)
        plain = plain_source(self.tmp / "link", src)
        place = plain / s.TEMPLATE_REL / "nanochat_cpu.bundle"
        (self.tmp / "elsewhere.bundle").write_bytes(bundle)
        os.symlink(self.tmp / "elsewhere.bundle", place)
        code, events, _ = s.run(plain, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-bundle", "rule": "not-a-file"}))
        plain = plain_source(self.tmp / "large", src, bundle)
        module = self.module(plain)
        with mock.patch.object(module, "BUNDLE_CAP", 100):
            code, events, _ = self.main(module, plain, str(self.out / "ws2"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-bundle", "rule": "size"}))
        self.assertEqual(self.leftovers(), [])

    def test_a_bundle_carrying_an_object_the_commit_does_not_reach(self):
        src, tree, _ = small_source(self, self.tmp / "repo")
        module = self.module(src)
        stray = git(self, src, "hash-object", "-w", "--stdin", stdin=b"a stray blob\n").decode().strip()
        bundle, commit = self.craft_bundle(src, tree, module, extra=[stray])
        set_example(src, tree, commit=commit)
        plain = plain_source(self.tmp / "plain", src, bundle)
        module = self.module(plain)
        code, events, stderr = self.main(module, plain, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-not-clean"}))
        self.assertIn("listed that the commit does not reach", stderr)
        self.assertNothingLeft(self.out / "ws")

    def test_an_object_whose_bytes_do_not_hash_to_its_id(self):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.run_git

        def corrupt(pg, git_, repo, args, sink, step):
            real(pg, git_, repo, args, sink, step)
            if args[0] == "cat-file":
                at = bytes(sink.data).index(b"hello\n")
                sink.data[at] = ord("j")

        with mock.patch.object(module, "run_git", side_effect=corrupt):
            code, events, stderr = self.main(module, src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-not-clean"}))
        self.assertIn("does not hash to its id", stderr)
        self.assertNothingLeft(self.out / "ws")

    def test_a_bundled_commit_made_with_other_constants(self):
        """The bundle's commit is the pin, but the manifest's message changed since: the id that message makes."""
        src, tree, pin = small_source(self, self.tmp / "repo")
        bundle = self.bundle_of(src)
        plain = plain_source(self.tmp / "plain", src, bundle)
        s.edit_manifest(plain, lambda data: data["example"].update({"message": "Another message\n"}))
        module = self.module(plain)
        ex = module.read_example(json.loads((plain / s.TEMPLATE_REL / "manifest.json").read_text()))
        code, events, _ = s.run(plain, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-commit", "expected": pin,
                                                  "got": module.example_commit_id(tree, ex)}))

    def test_unbundle_printing_anything_but_the_one_ref(self):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.run_git

        def more(pg, git_, repo, args, sink, step):
            real(pg, git_, repo, args, sink, step)
            if args[:2] == ["bundle", "unbundle"]:
                sink(b"1111111111111111111111111111111111111111 refs/heads/other\n")

        with mock.patch.object(module, "run_git", side_effect=more):
            code, events, stderr = self.main(module, src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-not-clean"}))
        self.assertIn("bundle unbundle printed", stderr)
        self.assertNothingLeft(self.out / "ws")

    def test_a_config_changed_between_the_init_check_and_its_read_is_refused(self):
        """The config kept for the final byte-for-byte check is checked clean again after it is read: a section
        planted before that read would otherwise be the bytes held to."""
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.init_repo

        def init_then_plant(pg, git_, folder):
            real(pg, git_, folder)
            if folder.name == "small_ex":
                with open(folder / ".git" / "config", "a") as handle:
                    handle.write('[remote "origin"]\n\turl = /elsewhere\n')

        with mock.patch.object(module, "init_repo", side_effect=init_then_plant):
            code, events, stderr = self.main(module, src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-not-clean"}), stderr)
        self.assertEqual(self.steps(events)[-1], "example-checkout")
        self.assertNothingLeft(self.out / "ws")

    def test_another_example_name(self):
        src, tree, pin = small_source(self, self.tmp)
        for args in ((str(self.out / "ws"), "--example", "nanochat_cpu"), ("--build-example-bundle", str(self.out / "b"), "--example", "x")):
            with self.subTest(args=args):
                code, events, _ = s.run(src, *args)
                self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "unknown-example"}))
        self.assertEqual(os.listdir(self.out), [])


class AllowlistTest(Base):
    """What is planted in the example after its checkout, before the rename, is refused there (example-not-clean),
    and nothing is left."""

    def plant_and_build(self, plant):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.render

        def render_then_plant(plan, viz, folder):
            real(plan, viz, folder)
            plant(folder / PLACE)

        target = self.out / "ws"
        with mock.patch.object(module, "render", side_effect=render_then_plant):
            code, events, stderr = self.main(module, src, str(target), "--example", "small_ex")
        return code, events, stderr, target

    def test_each_thing_the_git_allowlist_names_not(self):
        def write(rel, data=b"x\n"):
            def plant(place):
                path = place / ".git" / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            return plant

        def append(rel, data):
            def plant(place):
                path = place / ".git" / rel
                os.chmod(path, 0o644)
                with open(path, "ab") as handle:
                    handle.write(data)
            return plant

        def pack(place):
            path = next((place / ".git/objects/pack").glob("*.pack"))
            os.chmod(path, 0o644)
            data = bytearray(path.read_bytes())
            data[-1] ^= 1
            path.write_bytes(bytes(data))

        def link_head(place):
            (place / ".git/HEAD").unlink()
            os.symlink(self.tmp / "elsewhere", place / ".git/HEAD")

        cases = {"logs/HEAD": write("logs/HEAD"), "a remote": append("config", b'[remote "origin"]\n\turl = /x\n'),
                 "packed-refs": write("packed-refs"), "FETCH_HEAD": write("FETCH_HEAD"), "ORIG_HEAD": write("ORIG_HEAD"),
                 "description": write("description"), "alternates": write("objects/info/alternates", b"/x\n"),
                 "a loose object": write("objects/ab/" + "c" * 38), "a hook": write("hooks/post-checkout"),
                 "a tag": write("refs/tags/t"), "another branch": write("refs/heads/other"), "the index": append("index", b"x"),
                 "the ref": append("refs/heads/main", b"x"), "the pack": pack, "a link at HEAD": link_head,
                 "info/exclude": write("info/exclude")}
        for name, plant in cases.items():
            with self.subTest(case=name):
                code, events, stderr, target = self.plant_and_build(plant)
                self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-not-clean"}), stderr)
                self.assertEqual(self.steps(events)[-1], "move-into-place")
                self.assertNothingLeft(target)
                shutil.rmtree(self.tmp / "source")

    def test_each_change_to_the_files(self):
        def change_byte(place):
            (place / "a.md").write_bytes(b"jello\n")

        def extra(place):
            (place / "extra.md").write_text("x")

        def executable(place):
            os.chmod(place / "a.md", 0o755)

        def empty(place):
            (place / "empty").mkdir()

        def link(place):
            (place / "a.md").unlink()
            os.symlink(place / "sub" / "b.txt", place / "a.md")

        def nested_git(place):
            (place / "sub" / ".git").mkdir()
            (place / "sub" / ".git" / "HEAD").write_text("x")

        for name, plant in {"a byte": change_byte, "an extra file": extra, "an executable bit": executable,
                            "an empty folder": empty, "a link": link, "a .git below the top": nested_git}.items():
            with self.subTest(case=name):
                code, events, stderr, target = self.plant_and_build(plant)
                self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-not-clean"}), stderr)
                self.assertIn("files:", stderr)
                self.assertNothingLeft(target)
                shutil.rmtree(self.tmp / "source")


class PlantedConfigTest(Base):
    """README.md's Limits: Git parses a config in the build folder. What a writer able to change it could plant
    right before each Git run that reads it there, tried here: none starts a program; the example is refused."""

    def everything(self, marks: Path, hooks: Path) -> str:
        def prog(name):
            return f"touch {marks / name}"

        text = (f'[filter "x"]\n\tsmudge = {prog("smudge")}; cat\n\tclean = {prog("clean")}; cat\n\tprocess = {prog("process")}\n'
                f'[core]\n\talternateRefsCommand = {prog("alternateRefsCommand")}\n\tpager = {prog("pager")}\n'
                f'\tfsmonitor = {prog("fsmonitor")}\n\thooksPath = {hooks}\n\tsshCommand = {prog("ssh")}\n\teditor = {prog("editor")}\n'
                f'[pager]\n\tcat-file = {prog("pager-cat-file")}\n\tbundle = {prog("pager-bundle")}\n'
                f'[uploadpack]\n\tpackObjectsHook = {prog("packObjectsHook")}\n[gpg]\n\tprogram = {prog("gpg")}\n'
                f'[credential]\n\thelper = !{prog("credential")}\n[gc]\n\tauto = 1\n\tautoDetach = false\n[maintenance]\n\tauto = true\n')
        return text + "".join(f'[hook "c-{e}"]\n\tcommand = {prog("cfg-" + e)}\n\tevent = {e}\n' for e in EVENTS)

    def plant(self, git_dir: Path, marks: Path, hooks: Path):
        text = self.everything(marks, hooks)
        included = git_dir.parent / "included.config"
        included.write_text(text)
        with open(git_dir / "config", "a") as handle:
            handle.write(text + f"[include]\n\tpath = {included}\n")
        (git_dir / "info").mkdir(exist_ok=True)
        (git_dir / "info" / "attributes").write_text("* filter=x diff=x\n")
        (git_dir / "hooks").mkdir(exist_ok=True)
        for event in EVENTS:
            for folder in (git_dir / "hooks", hooks):
                (folder / event).write_text(f"#!/bin/sh\ntouch {marks / ('dir-' + event)}\n")
                os.chmod(folder / event, 0o755)

    def test_planted_before_bundle_create_unbundle_and_cat_file(self):
        marks, hooks = self.tmp / "marks", self.tmp / "hooks"
        marks.mkdir()
        hooks.mkdir()
        for where in (("bundle",), ("bundle", "cat-file")):
            with self.subTest(before=where):
                src, tree, pin = small_source(self, self.tmp / "-".join(where))
                module = self.module(src)
                real = module.run_git
                planted = []

                def plant_first(pg, git_, repo, args, sink, step):
                    if args[0] in where and repo != src:
                        self.plant(repo / ".git", marks, hooks)
                        planted.append(args[:2])
                    return real(pg, git_, repo, args, sink, step)

                target = self.out / "-".join(where)
                with mock.patch.object(module, "run_git", side_effect=plant_first):
                    code, events, stderr = self.main(module, src, str(target), "--example", "small_ex")
                self.assertEqual(os.listdir(marks), [], f"a planted setting started a program: {stderr[-400:]}")
                self.assertTrue(planted)
                self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-not-clean"}), stderr)
                self.assertNothingLeft(target)

    def test_the_planted_settings_are_live_where_git_uses_them(self):
        """The positive control, with the same Git and the same plant: a command that uses them starts them. A
        checkout runs the filter, an index write runs the hooks folder's hook (without the guards' hooksPath), and,
        from Git 2.54 (Apple Git 2.54.0 and Git 2.55.0 seen), the configured hook even with the guards. That index
        write is why Python writes the example's index; unbundle and cat-file start none of them."""
        pg, command = found_git(self)
        version = subprocess.run([*command, "--version"], env=pg.git_env(), capture_output=True, text=True).stdout
        src, tree, pin = small_source(self, self.tmp / "src")
        bundle = self.tmp / "made.bundle"
        bundle.write_bytes(self.bundle_of(src))
        marks, hooks, repo = self.tmp / "marks", self.tmp / "hooks", self.tmp / "repo"
        for folder in (marks, hooks, repo):
            folder.mkdir()
        subprocess.run(pg.init_command(command, repo), cwd=repo, env=pg.git_env(), capture_output=True, check=True)

        def run(args, guarded=True):
            prefix = pg.guard_args(repo / ".git", repo) if guarded else [f"--git-dir={repo / '.git'}", f"--work-tree={repo}"]
            for mark in os.listdir(marks):
                os.unlink(marks / mark)
            subprocess.run([*command, *prefix, *args], cwd=repo, env=pg.git_env(), capture_output=True, timeout=60)
            return set(os.listdir(marks))

        self.assertEqual(run(["bundle", "unbundle", str(bundle)]), set())
        (repo / ".git" / "refs" / "heads" / "main").write_text(pin + "\n")
        self.plant(repo / ".git", marks, hooks)
        self.assertEqual(run(["bundle", "unbundle", str(bundle)]), set(), "unbundle started a planted program")
        self.assertEqual(run(["cat-file", "--batch-all-objects", "--batch"]), set(), "cat-file started a planted program")
        started = run(["read-tree", pin])
        major, minor = (int(n) for n in version.split()[2].split(".")[:2])
        if (major, minor) >= (2, 54):
            self.assertIn("cfg-post-index-change", started, f"{version.strip()}: the configured hook is not live")
        self.assertIn("dir-post-index-change", run(["read-tree", pin], guarded=False), "the hooks folder is not live")
        (repo / ".git" / "index").unlink()
        self.assertTrue({"process", "smudge"} & run(["read-tree", "-m", "-u", "HEAD"]), "the filter is not live")

    def test_planted_in_the_commit_repository_alone_changes_nothing(self):
        marks, hooks = self.tmp / "marks", self.tmp / "hooks"
        marks.mkdir()
        hooks.mkdir()
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.run_git

        def plant_first(pg, git_, repo, args, sink, step):
            if args[:2] == ["bundle", "create"]:
                self.plant(repo / ".git", marks, hooks)
            return real(pg, git_, repo, args, sink, step)

        with mock.patch.object(module, "run_git", side_effect=plant_first):
            code, events, stderr = self.main(module, src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual(os.listdir(marks), [])
        self.assertEqual((code, events[-1]["example"]["commit"]), (0, pin), stderr)

    def test_a_folder_link_at_the_pack_folder_moves_unbundles_write_then_is_refused(self):
        """Conceded (README.md, Limits): a folder on the way is not guarded, so unbundle writes the pack where the
        link points; the allowlist then refuses the example and nothing lands at the target."""
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.run_git
        elsewhere = self.tmp / "elsewhere"

        def link_first(pg, git_, repo, args, sink, step):
            if args[:2] == ["bundle", "unbundle"]:
                elsewhere.mkdir()
                os.rmdir(repo / ".git" / "objects" / "pack")
                os.symlink(elsewhere, repo / ".git" / "objects" / "pack")
            return real(pg, git_, repo, args, sink, step)

        with mock.patch.object(module, "run_git", side_effect=link_first):
            code, events, stderr = self.main(module, src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-not-clean"}), stderr)
        self.assertNothingLeft(self.out / "ws")
        self.assertTrue(any(name.endswith(".pack") for name in os.listdir(elsewhere)), "the write it moves (conceded)")


class StopTest(Base):
    def stopped_at(self, src: Path, args, subcommand: str):
        module = self.module(src)
        real = module.run_git

        def stop_first(pg, git_, repo, argv, sink, step):
            if argv[0] == subcommand:
                os.kill(os.getpid(), signal.SIGTERM)  # deferred across the run, delivered once it returns
            return real(pg, git_, repo, argv, sink, step)

        with mock.patch.object(module, "run_git", side_effect=stop_first):
            return self.main(module, src, *args)

    def test_a_stop_during_the_examples_git_leaves_nothing(self):
        src, tree, pin = small_source(self, self.tmp)
        for subcommand in ("ls-tree", "bundle", "cat-file"):
            with self.subTest(during=subcommand):
                code, events, _ = self.stopped_at(src, [str(self.out / "ws"), "--example", "small_ex"], subcommand)
                self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "interrupted"}))
                self.assertNothingLeft(self.out / "ws")

    def test_a_stop_during_the_bundle_building_command_leaves_nothing(self):
        src, tree, pin = small_source(self, self.tmp)
        code, events, _ = self.stopped_at(src, ["--build-example-bundle", str(self.out / "b.bundle")], "cat-file")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "interrupted"}))
        self.assertEqual(os.listdir(self.out), [])


class BundleCommandTest(Base):
    def test_where_the_file_goes(self):
        src, tree, pin = small_source(self, self.tmp)
        (self.out / "exists.bundle").write_text("theirs")
        os.symlink(self.tmp / "nowhere", self.out / "dangling.bundle")
        repo_files = self.tmp / "repo" / ".git"  # a folder named .git, in the test's folder
        repo_files.mkdir(parents=True)
        cases = {"exists.bundle": "out-exists", "dangling.bundle": "out-exists"}
        for name, reason in cases.items():
            with self.subTest(case=name):
                code, events, _ = s.run(src, "--build-example-bundle", str(self.out / name))
                self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": reason}))
                self.assertEqual(self.steps(events)[-1], "check-target")
        self.assertEqual((self.out / "exists.bundle").read_text(), "theirs")
        self.assertFalse(os.path.exists(self.tmp / "nowhere"))
        code, events, _ = s.run(src, "--build-example-bundle", str(self.out / "absent" / "b.bundle"))
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "no-parent"}))
        code, events, _ = s.run(src, "--build-example-bundle", str(repo_files / "b.bundle"))
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "out-in-git"}))
        self.assertEqual(os.listdir(repo_files), [])
        self.assertEqual(sorted(os.listdir(self.out)), ["dangling.bundle", "exists.bundle"])

    def test_a_file_system_refusing_the_hard_link_is_cannot_write(self):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        with mock.patch.object(os, "link", side_effect=OSError(errno.EPERM, "Operation not permitted")):
            code, events, _ = self.main(module, src, "--build-example-bundle", str(self.out / "b.bundle"))
        self.assertEqual((code, events[-1]["reason"], events[-1]["errno"]), (1, "cannot-write", "EPERM"))
        self.assertEqual(os.listdir(self.out), [])

    def test_a_file_appearing_at_the_name_during_the_build_is_left_as_it_is(self):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.example_checkout
        out = self.out / "b.bundle"

        def checkout_then_fill(*args, **kwargs):
            state = real(*args, **kwargs)
            out.write_text("theirs")
            return state

        with mock.patch.object(module, "example_checkout", side_effect=checkout_then_fill):
            code, events, _ = self.main(module, src, "--build-example-bundle", str(out))
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "out-exists"}))
        self.assertEqual(out.read_text(), "theirs")
        self.assertEqual(os.listdir(self.out), ["b.bundle"])


class EditionTest(unittest.TestCase):
    """The stub editions: the registration adopt writes (proved by RealExampleTest and check_workspace.py), and
    the idea's bullet, each the base stub plus its lines only."""

    def setUp(self):
        self.m = s.manifest()

    def test_each_edition_is_its_stub_plus_lines(self):
        for dest, edition in self.m["example"]["stubs"].items():
            with self.subTest(stub=dest):
                base = (s.TEMPLATE / self.m["stubs"]["files"][dest]).read_text(encoding="utf-8").splitlines()
                ours = (s.TEMPLATE / edition).read_text(encoding="utf-8").splitlines()
                added = list(ours)
                for line in base:
                    added.remove(line)
                self.assertTrue(added and all(line.strip() == "" or self.m["example"]["name"] in line or "nanochat" in line for line in added), added)

    def test_no_edition_has_the_content_of_a_file_tracked_outside_this_folder(self):
        listing = s.tracked()
        theirs = {oid: rel for rel, (_mode, oid) in listing.items() if not rel.startswith(s.TEMPLATE_REL + "/")}
        for dest, edition in self.m["example"]["stubs"].items():
            with self.subTest(stub=dest):
                self.assertNotIn(s.blob_id((s.TEMPLATE / edition).read_bytes()), theirs)

    def test_edition_links_resolve_in_a_workspace_with_the_example(self):
        ex = self.m["example"]
        paths = s.workspace_paths(self.m) | set(ex["copies"]) | {ex["path"]} | {"ideas"}
        for dest, edition in ex["stubs"].items():
            if dest.endswith(".md"):
                with self.subTest(stub=dest):
                    text = (s.TEMPLATE / edition).read_text(encoding="utf-8")
                    missing = [t for t in s.dangling(dest, text, paths) if not t.startswith(ex["path"] + "/")]
                    self.assertEqual(missing, [])


class RealExampleTest(Base):
    """This checkout's example, from its committed tree: the pin, the bundle, and adopt's bytes."""

    def setUp(self):
        super().setUp()
        if not os.path.lexists(s.ROOT / ".git"):
            self.skipTest("the source is not a Git checkout")
        if not (s.ROOT / s.IDEA).is_file():
            self.skipTest(f"the source has no {s.IDEA} (the import kit's default export has none)")
        found_git(self)
        self.ex = s.manifest()["example"]

    def build(self, target: Path, src: Path = s.ROOT):
        target.parent.mkdir(parents=True, exist_ok=True)
        code, events, stderr = s.run(src, str(target), "--example", self.ex["name"])
        if events and events[-1].get("reason") == "example-commit":
            self.fail(f"set example.commit in {s.TEMPLATE_REL}/manifest.json to {events[-1]['got']} (it pins {self.ex['commit']})")
        self.assertEqual(code, 0, stderr)
        return events[-1]

    def test_two_builds_in_two_folders_give_the_pinned_commit_of_the_sources_tree(self):
        for name in ("one", "two"):
            done = self.build(self.tmp / name / "ws")
            self.assertEqual(done["example"], {"name": self.ex["name"], "commit": self.ex["commit"], "from": "repository"})
        pg = s.project_git()
        command, _ = pg.locate(s.ROOT)
        source_tree = subprocess.run([*command, *pg.guard_args(s.ROOT / ".git", s.ROOT), "rev-parse", f"HEAD:{self.ex['source']}"],
                                     cwd=s.ROOT, env=pg.git_env(), capture_output=True, timeout=30).stdout.decode().strip()
        place = self.tmp / "one" / "ws" / self.ex["path"]
        commit_tree = git(self, place, "rev-parse", "HEAD^{tree}").decode().strip()
        self.assertEqual(commit_tree, source_tree)

    def test_the_bundle_alone_gives_the_same_commit(self):
        out = self.tmp / "nanochat_cpu.bundle"
        code, events, stderr = s.run(s.ROOT, "--build-example-bundle", str(out))
        self.assertEqual((code, events[-1].get("commit")), (0, self.ex["commit"]), stderr)
        plain = s.make_source(self.tmp / "plain", extra=(s.IDEA,))
        shutil.copy2(out, plain / self.ex["bundle"])
        done = self.build(self.tmp / "ws", plain)
        self.assertEqual(done["example"], {"name": self.ex["name"], "commit": self.ex["commit"], "from": "bundle"})

    def test_adopt_writes_exactly_the_editions(self):
        """The real `research-project-manager adopt`, from the workspace's own copy of it, run in a copy of a built
        workspace with the base stubs back in place: what it writes is each edition, byte for byte. Its edits read
        no date and no machine (manage_research_project.py: command_adopt, sync_rows, add_index_bullet,
        add_ignore_line); its line ends are the platform's text mode, so this holds where that is \\n."""
        self.build(self.tmp / "ws")
        copy = self.tmp / "copy"
        shutil.copytree(self.tmp / "ws", copy, symlinks=True)
        m = s.manifest()
        adopted = [d for d in self.ex["stubs"] if d != "ideas/index.md"]
        for dest in adopted:
            (copy / dest).unlink()
            shutil.copyfile(s.TEMPLATE / m["stubs"]["files"][dest], copy / dest)
        home = self.tmp / "home"
        home.mkdir()
        env = {k: v for k, v in os.environ.items() if k not in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "OS_HARNESS_SESSIONS")}
        env.update(HOME=str(home), USERPROFILE=str(home))
        manager = copy / "research-skills-hub/open-paper-skills/research-project-manager/scripts/manage_research_project.py"
        runner = ("import os, runpy, sys; script = sys.argv[1]; sys.argv = sys.argv[1:]; "
                  "sys.path.insert(0, os.path.dirname(os.path.abspath(script))); runpy.run_path(script, run_name='__main__')")
        done = subprocess.run([sys.executable, "-I", "-B", "-c", runner, str(manager), "--repo", str(copy), "adopt", self.ex["name"]],
                              cwd=copy, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        for dest in adopted:
            with self.subTest(stub=dest):
                self.assertEqual((copy / dest).read_bytes(), (s.TEMPLATE / self.ex["stubs"][dest]).read_bytes())


if __name__ == "__main__":
    unittest.main()
