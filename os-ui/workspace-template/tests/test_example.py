"""The example project (README.md, "The example"): one commit, pinned, made from the source's committed tree (its id
by `git rev-parse`, its files by one `git archive`) or read from a bundle at the manifest's place; the bundle Python
writes and alone reads; the example's
.git of loose objects and its allowlist; the bundle-building command; and each guard, by a test that fails when that
guard alone is removed.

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
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
import zlib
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
IDEA_SOURCE = f"{s.TEMPLATE_REL}/examples/small-idea.md"  # its source, as the real example's idea has one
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
        data["example"].update({"name": "small_ex", "source": PLACE, "path": PLACE,
                                "copies": {IDEA: IDEA_SOURCE[len(s.TEMPLATE_REL) + 1:]}, **extra})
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
    (src / IDEA_SOURCE).parent.mkdir(exist_ok=True)
    (src / IDEA_SOURCE).write_text("# A small idea\n")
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
    (src / IDEA_SOURCE).parent.mkdir(exist_ok=True)
    shutil.copy2(like / IDEA_SOURCE, src / IDEA_SOURCE)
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


def oid(kind: bytes, body: bytes) -> str:
    return hashlib.sha1(kind + b" %d\0" % len(body) + body).hexdigest()


def tree_body(items) -> bytes:
    """A tree object's bytes from (mode, name, id) in the order given (so a test can break Git's order)."""
    return b"".join(mode + b" " + name + b"\0" + bytes.fromhex(i) for mode, name, i in items)


def pack_object(number: int, size: int, stream: bytes) -> bytes:
    byte, rest, head = (number << 4) | (size & 0x0F), size >> 4, bytearray()
    while rest:
        head.append(byte | 0x80)
        byte, rest = rest & 0x7F, rest >> 7
    head.append(byte)
    return bytes(head) + stream


def raw_pack(objects, count=None, version=2, tail=b"") -> bytes:
    """A pack of (type number, declared size, zlib stream) items as given, then `tail`, then the SHA-1."""
    pack = b"PACK" + struct.pack(">II", version, len(objects) if count is None else count)
    pack += b"".join(pack_object(*item) for item in objects) + tail
    return pack + hashlib.sha1(pack).digest()


def tar_of(members) -> bytes:
    """A tar built here: (name, kind, data) with kind "file", "exec", "dir", "link", "hard", or "fifo"."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, kind, data in members:
            info = tarfile.TarInfo(name)
            info.mode = 0o775 if kind in ("exec", "dir") else 0o664
            info.type = {"file": tarfile.REGTYPE, "exec": tarfile.REGTYPE, "dir": tarfile.DIRTYPE, "link": tarfile.SYMTYPE,
                         "hard": tarfile.LNKTYPE, "fifo": tarfile.FIFOTYPE}[kind]
            if kind in ("link", "hard"):
                info.linkname = "a.md"
            info.size = len(data) if kind in ("file", "exec") else 0
            tar.addfile(info, io.BytesIO(data) if kind in ("file", "exec") else None)
    return out.getvalue()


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
        return sorted(n for n in os.listdir(folder or self.out) if n.startswith(".new-workspace-"))

    def assertNothingLeft(self, target: Path):
        self.assertFalse(os.path.lexists(target), "the target was written")
        self.assertEqual(self.leftovers(target.parent), [])

    def bundle_of(self, src: Path) -> bytes:
        made = self.tmp / f"made-{len(os.listdir(self.tmp))}.bundle"
        code, events, stderr = s.run(src, "--build-example-bundle", str(made))
        self.assertEqual(code, 0, stderr)
        return made.read_bytes()

    def example(self, src: Path, module):
        return module.read_example(json.loads((src / s.TEMPLATE_REL / "manifest.json").read_text()))

    def crafted(self, module, ex, top_items, extra=()):
        """(commit id, objects): `top_items` (mode, name, value) where a value is bytes (a blob), a list (a tree, its
        items in the order given), or a str (a raw id: a gitlink); the commit the constants make for that tree."""
        objects = {}

        def tree_of(items):
            entries = []
            for mode, name, value in items:
                if isinstance(value, bytes):
                    objects[oid(b"blob", value)] = (b"blob", value)
                    entries.append((mode, name, oid(b"blob", value)))
                elif isinstance(value, list):
                    entries.append((mode, name, tree_of(value)))
                else:
                    entries.append((mode, name, value))
            body = tree_body(entries)
            objects[oid(b"tree", body)] = (b"tree", body)
            return oid(b"tree", body)

        tree = tree_of(top_items)
        body = module.commit_body(tree, ex)
        commit = oid(b"commit", body)
        objects[commit] = (b"commit", body)
        for kind, data in extra:
            objects[oid(kind, data)] = (kind, data)
        return commit, objects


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
        listing = sorted(p.relative_to(place / ".git").as_posix() for p in (place / ".git").rglob("*"))
        loose = [n for n in listing if n.startswith("objects/") and n.count("/") == 2]
        self.assertEqual([n for n in listing if n not in loose and not (n.startswith("objects/") and len(n) == 10)],
                         ["HEAD", "config", "index", "objects", "objects/info", "objects/pack", "refs", "refs/heads",
                          "refs/heads/main", "refs/tags"])
        self.assertEqual(len(loose), 6, loose)  # the commit, two trees, three blobs (the empty one among them)
        self.assertEqual((place / ".git/refs/heads/main").read_text(), pin + "\n")
        self.assertEqual((target / IDEA).read_bytes(), (src / IDEA_SOURCE).read_bytes())
        m = s.manifest()
        for dest, edition in m["example"]["stubs"].items():
            self.assertEqual((target / dest).read_bytes(), (s.TEMPLATE / edition).read_bytes(), dest)
        log = git(self, place, "log", "--format=%H %T %an <%ae> %ad %cn <%ce> %cd %s", "--date=raw").decode()
        ex = m["example"]
        self.assertEqual(log, f"{pin} {tree} {ex['author']} {ex['date']} {ex['author']} {ex['date']} Example project nanochat_cpu\n")

    def recorded(self, src: Path, *args: str):
        """(events, [(argv, cwd)] of every Git run, by project_git's runner)."""
        module = self.module(src)
        real = module.load_git
        calls = []

        def recording(plan):
            pg = real(plan)
            run = pg._run

            def record(command, cwd, *rest, **kwargs):
                calls.append((list(command), Path(cwd)))
                return run(command, cwd, *rest, **kwargs)

            pg._run = record
            return pg

        with mock.patch.object(module, "load_git", side_effect=recording), \
                mock.patch.object(module, "build_name", return_value=".new-workspace-feedfacecafe0077"):
            code, events, stderr = self.main(module, src, *args)
        self.assertEqual(code, 0, stderr)
        return events, calls

    def test_git_runs_exactly_these_commands(self):
        """With the example, Git runs --version in the build folder and two read-only commands in the source (the
        committed tree's id, then the archive), and nothing else: no Git runs init (both empty repositories are
        Python's); without a repository, --version only; the bundle-building command, --version and the two reads."""
        pg = s.project_git()
        src, tree, pin = small_source(self, self.tmp / "repo")
        build = self.out / ".new-workspace-feedfacecafe0077"
        _, calls = self.recorded(src, str(self.out / "ws"), "--example", "small_ex")
        git_ = calls[0][0][:1]
        rev_parse = [*git_, *pg.guard_args(src / ".git", src), "rev-parse", "--verify", "--end-of-options", f"HEAD:{PLACE}"]
        archive = [*git_, *pg.guard_args(src / ".git", src), "archive", "--format=tar", f"HEAD:{PLACE}"]
        self.assertEqual(calls, [([*git_, "--version"], build), (rev_parse, src), (archive, src)])
        _, calls = self.recorded(src, "--build-example-bundle", str(self.out / "b.bundle"))
        self.assertEqual(calls, [([*git_, "--version"], src), (rev_parse, src), (archive, src)])
        plain = plain_source(self.tmp / "plain", src, (self.out / "b.bundle").read_bytes())
        _, calls = self.recorded(plain, str(self.out / "ws2"), "--example", "small_ex")
        self.assertEqual(calls, [([*git_, "--version"], build)])
        self.assertFalse(any("init" in argv for argv, _ in calls), calls)

    def test_the_index_is_read_trees_and_reads_clean(self):
        """The index Python writes holds read-tree's entries (read-tree adds a cache-tree extension), and both
        git_state.py's read and a status with no optional locks see nothing changed."""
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

    def test_a_real_git_accepts_the_bundle_and_the_example(self):
        src, tree, pin = small_source(self, self.tmp / "repo")
        out = self.out / "small.bundle"
        self.assertEqual(s.run(src, "--build-example-bundle", str(out))[0], 0)
        verify = self.tmp / "verify"
        verify.mkdir()
        git(self, verify, "init", "-q", "--template=", "-b", "main")
        self.assertIn(f"{pin} refs/heads/main".encode(), git(self, verify, "bundle", "verify", str(out)))
        git(self, self.tmp, "clone", "-q", "--template=", "-b", "main", str(out), str(self.tmp / "clone"))
        self.assertEqual(git(self, self.tmp / "clone", "rev-parse", "HEAD^{tree}").decode().strip(), tree)
        git(self, self.tmp / "clone", "fsck", "--strict", "--full", "--no-progress")
        target = self.out / "ws"
        self.assertEqual(s.run(src, str(target), "--example", "small_ex")[0], 0)
        git(self, target / PLACE, "fsck", "--strict", "--full", "--no-progress")
        self.assertEqual(git(self, target / PLACE, "rev-parse", "HEAD^{tree}").decode().strip(), tree)

    def test_nothing_names_the_build_the_source_or_a_person(self):
        """Every file of the example's .git, each loose object inflated: no build name or path, no source path, no
        alternates, no host or login name."""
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
        checked = 0
        for path in (target / PLACE / ".git").rglob("*"):
            if path.is_file():
                data = path.read_bytes()
                if path.parent.parent.name == "objects":
                    data = zlib.decompress(data)
                checked += 1
                with self.subTest(path=str(path.relative_to(target))):
                    self.assertEqual([w for w in words if w and w in data], [])
        self.assertEqual(checked, 4 + 6)

    def test_from_a_bundle_the_same_commit_and_files(self):
        src, tree, pin = small_source(self, self.tmp / "repo")
        plain = plain_source(self.tmp / "plain", src, self.bundle_of(src))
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

    def converted(self, src: Path, tree: str, *args: str):
        """A build (or the bundle command, with `args`) from `src` refused as example-converted: the committed tree
        named, and the archive's files making another; nothing written."""
        target = self.out / f"ws-{len(os.listdir(self.out))}"
        code, events, stderr = s.run(src, *(args or (str(target), "--example", "small_ex")))
        self.assertEqual((code, events[-1]["reason"], events[-1].get("committed")), (1, "example-converted", tree), stderr)
        self.assertNotEqual(events[-1]["archived"], tree)
        self.assertNothingLeft(target)
        return events[-1]

    def test_an_attribute_that_changes_the_archive_is_refused_before_the_pin(self):
        """`git archive` applies export-ignore, eol, and ident (export-subst too, though not for a tree argument):
        the files it gives are not the committed tree, which `rev-parse` names. That is refused before the pin is
        compared, even with the pin set to the converted files' commit, so no one is told to re-pin to them."""
        cases = {
            "export-ignore": {"a.md": b"a\n", "b.md": b"b\n", ".gitattributes": b"b.md export-ignore\n"},
            "eol=crlf": {"a.md": b"one\ntwo\n", ".gitattributes": b"*.md text eol=crlf\n"},
            "ident": {"a.md": b"$Id$\n", ".gitattributes": b"a.md ident\n"},
        }
        for name, files in cases.items():
            with self.subTest(case=name):
                src, tree, pin = small_source(self, self.tmp / name, files=files)
                refused = self.converted(src, tree)
                module = self.module(src)
                set_example(src, tree, commit=module.example_commit_id(refused["archived"], self.example(src, module)))
                self.converted(src, tree)
                self.converted(src, tree, "--build-example-bundle", str(self.out / f"{name}.bundle"))
                self.assertFalse(os.path.lexists(self.out / f"{name}.bundle"))

    def test_the_sources_tar_umask_cannot_hide_an_executable(self):
        """With tar.umask=0777 in the source's config every archive member's mode reads 0, so the tar reader sees no
        executable bit; the committed tree's id, not the tar's modes, is what refuses it."""
        src, tree, pin = small_source(self, self.tmp, index=[("100755", b"#!/bin/sh\n", "run.sh")])
        git(self, src, "config", "tar.umask", "0777")  # the test's own repository
        self.converted(src, tree)

    def test_without_the_example_nothing_of_it_is_read_or_run(self):
        src = s.make_source(self.tmp)  # no repository, no idea file
        module = self.module(src)
        names = ("example_bundle", "example_checkout", "bundle_from_repository", "bundle_from_file", "read_bundle",
                 "check_example")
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
    """Nothing is written into the source's repository: no object, lock, index, ref, or time, whatever its shape;
    and every shape gives the same commit."""

    def build_unchanged(self, root: Path, git_dir: Path, target: Path, pin: str):
        before = snapshot(git_dir)
        code, events, stderr = s.run(root, str(target), "--example", "small_ex")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(events[-1]["example"], {"name": "small_ex", "commit": pin, "from": "repository"})
        after = snapshot(git_dir)
        self.assertEqual(sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k)), [])

    def test_a_plain_repository(self):
        src, tree, pin = small_source(self, self.tmp, whole=True)
        self.build_unchanged(src, src / ".git", self.out / "ws", pin)

    def test_a_linked_worktree(self):
        src, tree, pin = small_source(self, self.tmp, whole=True)
        git(self, src, "worktree", "add", "-q", str(self.tmp / "wt"), "HEAD")
        self.assertTrue((self.tmp / "wt" / ".git").is_file())
        self.assertEqual(set_example(self.tmp / "wt", tree), pin)
        self.build_unchanged(self.tmp / "wt", src / ".git", self.out / "ws", pin)

    def test_a_shallow_clone(self):
        src, tree, pin = small_source(self, self.tmp, whole=True)
        git(self, src, *IDENTITY, "commit", "-q", "--allow-empty", "-m", "second")
        git(self, self.tmp, "clone", "-q", "--depth", "1", "--no-local", f"file://{src}", str(self.tmp / "shallow"))
        self.assertTrue((self.tmp / "shallow" / ".git" / "shallow").is_file())
        self.assertEqual(set_example(self.tmp / "shallow", tree), pin)
        self.build_unchanged(self.tmp / "shallow", self.tmp / "shallow" / ".git", self.out / "ws", pin)


class ArchiveRuleTest(Base):
    """The tree rule on the files `git archive` gives, from the repository, and the archive's own members."""

    CASES = {  # name: ((mode, bytes or an id, path put into the index), the entry refused, the mode named)
        "a link": (("120000", b"a.md", "link.md"), "link.md", "120000"),
        "an executable": (("100755", b"#!/bin/sh\n", "run.sh"), "run.sh", "100755"),
        "a .env": (("100644", b"KEY=x\n", "sub/.env"), "sub/.env", "100644"),
        "a case duplicate": (("100644", b"other\n", "A.md"), "a.md", "100644"),
        "a name outside the manifest set": (("100644", b"x\n", "sub/a name.md"), "sub/a name.md", "100644"),
    }

    def test_each_entry_the_rule_refuses(self):
        for name, (entry, refused, mode) in self.CASES.items():
            with self.subTest(case=name):
                src, tree, pin = small_source(self, self.tmp / name.replace(" ", "-"), index=[entry])
                target = self.out / name.replace(" ", "-")
                code, events, _ = s.run(src, str(target), "--example", "small_ex")
                self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-tree", "entry": refused, "mode": mode}))
                self.assertEqual(self.steps(events)[-1], "example-commit")
                self.assertNothingLeft(target)

    def test_the_sources_attributes_file_is_not_read(self):
        """core.attributesFile, set in the source's own config to a file that export-ignores a.md, is not read by
        the archive: project_git's -c core.attributesFile=/dev/null overrides it. Without that flag the archive drops
        a.md, the files make another tree, and the build is example-converted."""
        src, tree, pin = small_source(self, self.tmp)
        attributes = self.tmp / "attributes"
        attributes.write_text("a.md export-ignore\n")
        git(self, src, "config", "core.attributesFile", str(attributes))  # the test's own repository
        code, events, stderr = s.run(src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]["event"]), (0, "done"), stderr)
        self.assertEqual((self.out / "ws" / PLACE / "a.md").read_bytes(), SMALL["a.md"])

    def test_a_gitlink_is_refused_as_converted(self):
        """`git archive` gives a gitlink as an empty folder, which a tree does not hold: the files make another tree."""
        src, tree, pin = small_source(self, self.tmp, index=[("160000", "1" * 40, "sub/module")])
        code, events, _ = s.run(src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]["reason"], events[-1]["committed"]), (1, "example-converted", tree))
        self.assertNothingLeft(self.out / "ws")

    def test_a_path_deeper_than_the_cap(self):
        """An archive member, or a tree entry read from a bundle, deeper than TREE_DEPTH_CAP names is refused
        (example-tree) before a walk could recurse that far."""
        module = s.load_module(s.TEMPLATE / "new_workspace.py", "new_workspace_depth")
        deep = "/".join(["d"] * module.TREE_DEPTH_CAP) + "/a.md"
        with self.assertRaises(module.Refused) as caught:
            module.files_from_tar(tar_of([(deep, "file", b"a\n")]))
        self.assertEqual((caught.exception.reason, caught.exception.detail), ("example-tree", {"entry": deep, "mode": "100644"}))
        self.assertEqual(module.files_from_tar(tar_of([(deep[2:], "file", b"a\n")])), {deep[2:]: b"a\n"})

    def test_archive_members_the_reader_refuses(self):
        module = s.load_module(s.TEMPLATE / "new_workspace.py", "new_workspace_tar")
        good = [("a.md", "file", b"a\n")]
        self.assertEqual(module.files_from_tar(tar_of(good + [("sub", "dir", b"")])), {"a.md": b"a\n"})
        cases = {
            "a link": ([*good, ("l.md", "link", b"")], ("l.md", "120000")),
            "a hard link": ([*good, ("h.md", "hard", b"")], ("h.md", "120000")),
            "a FIFO": ([*good, ("f", "fifo", b"")], ("f", "tar-6")),
            "an executable": ([("run.sh", "exec", b"#!\n")], ("run.sh", "100755")),
            "a name twice": ([*good, ("a.md", "file", b"b\n")], ("a.md", "100644")),
            "a name with dotdot": ([("../a.md", "file", b"a\n")], ("../a.md", "100644")),
            "an absolute name": ([("/a.md", "file", b"a\n")], ("/a.md", "100644")),
            "a .git folder": ([(".git/config", "file", b"x\n")], (".git/config", "100644")),
        }
        for name, (members, (entry, mode)) in cases.items():
            with self.subTest(case=name):
                with self.assertRaises(module.Refused) as caught:
                    module.files_from_tar(tar_of(members))
                self.assertEqual((caught.exception.reason, caught.exception.detail), ("example-tree", {"entry": entry, "mode": mode}))
        with self.assertRaises(module.Refused) as caught:
            module.files_from_tar(b"not a tar" * 100)
        self.assertEqual(caught.exception.detail, {"entry": "", "mode": "tar"})
        with mock.patch.object(module, "OBJECT_COUNT_CAP", 2), self.assertRaises(module.Refused) as caught:
            module.files_from_tar(tar_of([("a", "file", b""), ("b", "file", b""), ("c", "file", b"")]))
        self.assertEqual(caught.exception.detail, {"entry": "c", "mode": ""})

    def test_a_path_both_a_file_and_a_folder(self):
        module = s.load_module(s.TEMPLATE / "new_workspace.py", "new_workspace_objects_for")
        ex = module.read_example(s.manifest())
        for files in ({"a": b"x", "a/b": b"y"}, {"a/b": b"y", "a": b"x"}):
            with self.subTest(files=list(files)):
                with self.assertRaises(module.Refused) as caught:
                    module.objects_for(files, ex)
                self.assertEqual(caught.exception.reason, "example-tree")

    def test_an_archive_over_its_cap_ends_the_run(self):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        with mock.patch.object(module, "TAR_CAP", 1000):
            code, events, _ = self.main(module, src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]["reason"], self.steps(events)[-1]), (1, "git-failed", "example-commit"))
        self.assertNothingLeft(self.out / "ws")

    def test_a_head_without_the_example_fails_the_first_read(self):
        src, tree, pin = small_source(self, self.tmp)
        s.edit_manifest(src, lambda data: data["example"].update({"source": "projects-folder/absent"}))
        code, events, _ = s.run(src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-failed"}))
        self.assertNothingLeft(self.out / "ws")

    def test_a_sha256_source_fails_the_first_read(self):
        """rev-parse answers a SHA-256 repository with a 64-hex id, which is not one SHA-1 id: git-failed, logged."""
        src = s.make_source(self.tmp)
        (src / IDEA_SOURCE).parent.mkdir(exist_ok=True)
        (src / IDEA_SOURCE).write_text("# A small idea\n")
        (src / PLACE).mkdir(parents=True)
        (src / PLACE / "a.md").write_text("hello\n")
        git(self, src, "init", "-q", "--template=", "--object-format=sha256", "-b", "main")
        git(self, src, "add", PLACE)
        git(self, src, *IDENTITY, "commit", "-q", "-m", "small example")
        set_example(src, "0" * 40)
        code, events, stderr = s.run(src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-failed"}))
        self.assertIn("not one SHA-1 id", stderr)
        self.assertNothingLeft(self.out / "ws")

    def test_a_stale_pin_names_the_id_it_got(self):
        src, tree, pin = small_source(self, self.tmp)
        s.edit_manifest(src, lambda data: data["example"].update({"commit": "0" * 40}))
        code, events, _ = s.run(src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-commit", "expected": "0" * 40, "got": pin}))
        self.assertNothingLeft(self.out / "ws")


class ReaderTest(Base):
    """The bundle reader: exactly what write_bundle writes, and the objects the pinned commit reaches."""

    def setUp(self):
        super().setUp()
        self.nw = s.load_module(s.TEMPLATE / "new_workspace.py", f"new_workspace_reader_{id(self)}")
        self.ex = self.example(s.TEMPLATE.parent.parent, self.nw)

    def good(self):
        commit, objects = self.crafted(self.nw, self.ex, [(b"100644", b"a.md", b"a\n"), (b"40000", b"sub", [(b"100644", b"b.md", b"b\n")])])
        return commit, objects

    def with_pin(self, commit):
        ex = self.nw.Example(**{**self.ex.__dict__, "commit": commit})
        return ex

    def refused(self, data, ex, reason, **detail):
        with self.assertRaises(self.nw.Refused) as caught, mock.patch.object(sys, "stderr", io.StringIO()):
            self.nw.example_files(self.nw.read_bundle(data, ex), ex)
        self.assertEqual((caught.exception.reason, caught.exception.detail), (reason, detail))

    def test_what_write_bundle_writes_reads_back_whole(self):
        commit, objects = self.good()
        ex = self.with_pin(commit)
        data = self.nw.write_bundle(commit, objects)
        self.assertEqual(self.nw.read_bundle(data, ex), objects)
        self.assertEqual(sorted(self.nw.example_files(objects, ex)), [("a.md", b"a\n"), ("sub/b.md", b"b\n")])

    def test_headers(self):
        commit, objects = self.good()
        ex = self.with_pin(commit)
        pack = self.nw.write_bundle(commit, objects)[len(self.nw.bundle_header(commit)):]
        other = "1" * 40
        cases = {
            "a second ref": (b"# v2 git bundle\n" + commit.encode() + b" refs/heads/main\n" + commit.encode() + b" refs/tags/t\n\n" + pack,
                             ("example-bundle", {"rule": "header"})),
            "a prerequisite": (b"# v2 git bundle\n-" + other.encode() + b" x\n" + commit.encode() + b" refs/heads/main\n\n" + pack,
                               ("example-bundle", {"rule": "header"})),
            "version 3": (b"# v3 git bundle\n@object-format=sha1\n" + commit.encode() + b" refs/heads/main\n\n" + pack,
                          ("example-bundle", {"rule": "header"})),
            "another commit": (b"# v2 git bundle\n" + other.encode() + b" refs/heads/main\n\n" + pack,
                               ("example-commit", {"expected": commit, "got": other})),
            "not a bundle": (pack, ("example-bundle", {"rule": "header"})),
        }
        for name, (data, (reason, detail)) in cases.items():
            with self.subTest(case=name):
                self.refused(data, ex, reason, **detail)

    def test_packs_it_would_not_write(self):
        commit, objects = self.good()
        ex = self.with_pin(commit)
        head = self.nw.bundle_header(commit)
        kinds = {b"commit": 1, b"tree": 2, b"blob": 3}
        items = [(kinds[k], len(b), zlib.compress(b)) for k, b in objects.values()]
        good = raw_pack(items)
        self.assertEqual(self.nw.read_bundle(head + good, ex), objects)
        blob = b"a\n"
        cases = {
            "version 3": raw_pack(items, version=3),
            "a wrong trailer": good[:-1] + bytes([good[-1] ^ 1]),
            "bytes after the last object": raw_pack(items, tail=b"\0"),
            "one object fewer than its count": raw_pack(items, count=len(items) + 1),
            "an offset delta": raw_pack([*items, (6, 3, zlib.compress(b"abc"))]),
            "a reference delta": raw_pack([*items, (7, 3, zlib.compress(b"abc"))]),
            "a tag": raw_pack([*items, (4, 3, zlib.compress(b"abc"))]),
            "no type": raw_pack([*items, (0, 3, zlib.compress(b"abc"))]),
            "a stream past its declared size": raw_pack([*items, (3, 1, zlib.compress(b"abc"))]),
            "a stream short of its declared size": raw_pack([*items, (3, 9, zlib.compress(b"abc"))]),
            "a stream that does not inflate": raw_pack([*items, (3, 3, b"\x78\x9c\xff\xff\xff\xff\xff\xff")]),
            "a stream cut short": raw_pack([*items, (3, 3, zlib.compress(b"abc")[:-4])]),
            "an object twice": raw_pack([*items, (3, len(blob), zlib.compress(blob))]),
            "a size header too long": (lambda body: body + hashlib.sha1(body).digest())(
                b"PACK" + struct.pack(">II", 2, 1) + b"\xb3" + b"\xff" * 8 + b"\x01" + zlib.compress(b"a")),
            "too short to be a pack": b"PACK\0\0\0\2",
        }
        for name, pack in cases.items():
            with self.subTest(case=name):
                self.refused(head + pack, ex, "example-bundle", rule="pack")
        with self.subTest(case="a size header with a needless zero group"):
            # The pack's form of "no leading zero": the blob a.md's header, type 3 and size 2, in two bytes, not one.
            entries = [pack_object(*item) for item in items]
            at = next(i for i, (k, b) in enumerate(objects.values()) if (k, b) == (b"blob", blob))
            self.assertEqual(entries[at][:1], b"\x32")
            entries[at] = b"\xb2\x00" + entries[at][1:]
            padded = b"PACK" + struct.pack(">II", 2, len(entries)) + b"".join(entries)
            self.refused(head + padded + hashlib.sha1(padded).digest(), ex, "example-bundle", rule="pack")
        with mock.patch.object(self.nw, "OBJECT_COUNT_CAP", 2):
            self.refused(head + good, ex, "example-bundle", rule="pack")
        with mock.patch.object(self.nw, "OBJECTS_CAP", 10):
            self.refused(head + good, ex, "example-bundle", rule="pack")

    def test_an_inflate_is_never_asked_for_more_than_one_byte_past_the_declared_size(self):
        """A stream that inflates far past its declared size is stopped at one byte past it: every inflate the
        reader asks for is bounded (zlib reads a bound of 0 as none)."""
        commit, objects = self.good()
        ex = self.with_pin(commit)
        kinds = {b"commit": 1, b"tree": 2, b"blob": 3}
        items = [(kinds[k], len(b), zlib.compress(b)) for k, b in objects.values()]
        bomb = raw_pack([*items, (3, 1, zlib.compress(b"\0" * (4 << 20)))])
        real = zlib.decompressobj
        asked = []

        class Recording:
            def __init__(self):
                self.inner = real()

            def decompress(self, data, max_length=0):
                asked.append(max_length)
                return self.inner.decompress(data, max_length)

            def __getattr__(self, name):
                return getattr(self.inner, name)

        with mock.patch.object(zlib, "decompressobj", Recording):
            self.refused(self.nw.bundle_header(commit) + bomb, ex, "example-bundle", rule="pack")
        self.assertTrue(asked and min(asked) >= 1, f"an unbounded inflate was asked for: {sorted(set(asked))[:5]}")

    def test_objects_other_than_the_commits(self):
        commit, objects = self.good()
        ex = self.with_pin(commit)
        stray = dict(objects)
        stray[oid(b"blob", b"stray\n")] = (b"blob", b"stray\n")
        self.refused(self.nw.write_bundle(commit, stray), ex, "example-bundle", rule="objects")
        kinds = {b"commit": 1, b"tree": 2, b"blob": 3}
        sub = next(i for i, (k, b) in objects.items() if k == b"tree" and b.startswith(b"100644 b.md"))
        for missing, drop in (("a blob", oid(b"blob", b"b\n")), ("a tree", sub), ("the commit", commit)):
            with self.subTest(missing=missing):
                items = [(kinds[k], len(b), zlib.compress(b)) for i, (k, b) in objects.items() if i != drop]
                self.refused(self.nw.bundle_header(commit) + raw_pack(items), ex, "example-bundle", rule="objects")

    def test_a_commit_made_with_other_constants(self):
        commit, objects = self.good()
        tree = objects[commit][1][5:45].decode()
        other = self.nw.Example(**{**self.ex.__dict__, "commit": commit, "message": "Another message\n"})
        self.refused(self.nw.write_bundle(commit, objects), other, "example-commit", expected=commit,
                     got=self.nw.example_commit_id(tree, other))

    @staticmethod
    def nested(folders: int):
        """Top items: a.md below `folders` folders named d."""
        items = [(b"100644", b"a.md", b"a\n")]
        for _ in range(folders):
            items = [(b"40000", b"d", items)]
        return items

    def test_trees_the_rule_refuses(self):
        cases = {  # name: (top items, the entry refused, its mode)
            "a link": ([(b"120000", b"l.md", b"a.md")], "l.md", "120000"),
            "an executable": ([(b"100755", b"run.sh", b"#!\n")], "run.sh", "100755"),
            "a gitlink": ([(b"160000", b"m", "1" * 40)], "m", "160000"),
            "a zero-padded mode": ([(b"0100644", b"a.md", b"a\n")], "a.md", "0100644"),
            "a .env": ([(b"40000", b"sub", [(b"100644", b".env", b"k\n")])], "sub/.env", "100644"),
            "a case duplicate": ([(b"100644", b"A.md", b"a\n"), (b"100644", b"a.md", b"b\n")], "a.md", "100644"),
            "a name outside the set": ([(b"100644", b"a name.md", b"a\n")], "a name.md", "100644"),
            "a slash inside a name": ([(b"100644", b"sub/x.md", b"a\n")], "sub/x.md", "100644"),
            "a .git folder": ([(b"40000", b".git", [(b"100644", b"config", b"x\n")])], ".git", "040000"),
            "out of Git's order": ([(b"100644", b"b.md", b"b\n"), (b"100644", b"a.md", b"a\n")], "", "040000"),
            "deeper than the cap": (self.nested(self.nw.TREE_DEPTH_CAP), "d/" * self.nw.TREE_DEPTH_CAP + "a.md", "100644"),
        }
        for name, (items, entry, mode) in cases.items():
            with self.subTest(case=name):
                commit, objects = self.crafted(self.nw, self.ex, items)
                self.refused(self.nw.write_bundle(commit, objects), self.with_pin(commit), "example-tree", entry=entry, mode=mode)
        commit, objects = self.crafted(self.nw, self.ex, self.nested(self.nw.TREE_DEPTH_CAP - 1))
        self.assertEqual(self.nw.read_bundle(self.nw.write_bundle(commit, objects), self.with_pin(commit)), objects)

    def test_through_the_build_from_a_bundle(self):
        """The same reader, reached by a build from a source with no repository: nothing is written."""
        src, tree, _ = small_source(self, self.tmp / "repo")
        commit, objects = self.crafted(self.nw, self.example(src, self.nw), [(b"120000", b"l.md", b"a.md")])
        set_example(src, tree, commit=commit)
        plain = plain_source(self.tmp / "plain", src, self.nw.write_bundle(commit, objects))
        code, events, _ = s.run(plain, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-tree", "entry": "l.md", "mode": "120000"}))
        self.assertEqual(self.steps(events)[-1], "example-checkout")
        self.assertNothingLeft(self.out / "ws")

    def test_a_bundle_that_is_a_link_too_large_or_absent(self):
        src, tree, pin = small_source(self, self.tmp / "repo")
        bundle = self.bundle_of(src)
        plain = plain_source(self.tmp / "link", src)
        (self.tmp / "elsewhere.bundle").write_bytes(bundle)
        os.symlink(self.tmp / "elsewhere.bundle", plain / s.TEMPLATE_REL / "nanochat_cpu.bundle")
        code, events, _ = s.run(plain, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-bundle", "rule": "not-a-file"}))
        plain = plain_source(self.tmp / "large", src, bundle)
        module = self.module(plain)
        with mock.patch.object(module, "BUNDLE_CAP", 100):
            code, events, _ = self.main(module, plain, str(self.out / "ws2"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-bundle", "rule": "size"}))
        plain = plain_source(self.tmp / "absent", src)
        for rel, data in SMALL.items():  # the example's files on disk, which are never used
            (plain / PLACE / rel).parent.mkdir(parents=True, exist_ok=True)
            (plain / PLACE / rel).write_bytes(data)
        code, events, _ = s.run(plain, str(self.out / "ws3"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-source", "rule": "none"}))
        code, events, _ = s.run(plain, "--build-example-bundle", str(self.out / "b.bundle"))
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-source", "rule": "no-repository"}))
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(sorted(os.listdir(self.out)), [])


class AllowlistTest(Base):
    """What is planted in the example after its checkout, before the rename, is refused there (example-not-clean),
    and nothing is left."""

    def plant_and_build(self, plant):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.render

        def render_then_plant(plan, viz, folder):
            real(plan, viz, folder)
            plant(folder / PLACE, module)

        target = self.out / "ws"
        with mock.patch.object(module, "render", side_effect=render_then_plant):
            code, events, stderr = self.main(module, src, str(target), "--example", "small_ex")
        return code, events, stderr, target

    def check_cases(self, cases):
        for name, (plant, finding) in cases.items():
            with self.subTest(case=name):
                code, events, stderr, target = self.plant_and_build(plant)
                self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-not-clean"}), stderr)
                self.assertEqual(self.steps(events)[-1], "move-into-place")
                self.assertIn(finding, stderr)
                self.assertNothingLeft(target)
                shutil.rmtree(self.tmp / "source")
                shutil.rmtree(self.tmp / "aside", ignore_errors=True)

    @staticmethod
    def an_object(place: Path) -> Path:
        return sorted(p for p in (place / ".git" / "objects").glob("??/*"))[0]

    def test_each_thing_the_git_allowlist_names_not(self):
        def write(rel, data=b"x\n"):
            def plant(place, module):
                path = place / ".git" / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            return plant

        def append(rel, data):
            def plant(place, module):
                with open(place / ".git" / rel, "ab") as handle:
                    handle.write(data)
            return plant

        def changed_object(place, module):
            path = self.an_object(place)
            path.write_bytes(zlib.compress(b"blob 6\0jello\n"))

        def extra_object(place, module):
            body = b"blob 6\0stray\n"
            name = hashlib.sha1(body).hexdigest()
            (place / ".git" / "objects" / name[:2]).mkdir(exist_ok=True)
            (place / ".git" / "objects" / name[:2] / name[2:]).write_bytes(zlib.compress(body))

        def object_as_link(place, module):
            path = self.an_object(place)
            data = path.read_bytes()
            (self.tmp / "aside").mkdir()
            (self.tmp / "aside" / "o").write_bytes(data)
            path.unlink()
            os.symlink(self.tmp / "aside" / "o", path)

        def object_second_name(place, module):
            (self.tmp / "aside").mkdir()
            os.link(self.an_object(place), self.tmp / "aside" / "o")

        def object_as_folder(place, module):
            path = self.an_object(place)
            path.unlink()
            path.mkdir()

        def missing_tags(place, module):
            (place / ".git" / "refs" / "tags").rmdir()

        def link_head(place, module):
            (place / ".git/HEAD").unlink()
            os.symlink(self.tmp / "elsewhere", place / ".git/HEAD")

        def over_the_cap(place, module):
            module.OBJECTS_CAP = 10

        def bytes_after_the_stream(place, module):
            path = self.an_object(place)
            path.write_bytes(path.read_bytes() + b"junk")

        def header(spell):
            """An object rewritten with the same type and body under another header: its name, the hash of the
            canonical header, still matches; only the header rule refuses it."""
            def plant(place, module):
                path = self.an_object(place)
                kind, _, body = zlib.decompress(path.read_bytes()).partition(b" ")
                size, _, body = body.partition(b"\0")
                path.write_bytes(zlib.compress(kind + b" " + spell(int(size)) + b"\0" + body))
            return plant

        cases = {"logs/HEAD": (write("logs/HEAD"), "logs"), "a remote": (append("config", b'[remote "origin"]\n\turl = /x\n'), "config"),
                 "packed-refs": (write("packed-refs"), "packed-refs"), "FETCH_HEAD": (write("FETCH_HEAD"), "FETCH_HEAD"),
                 "ORIG_HEAD": (write("ORIG_HEAD"), "ORIG_HEAD"), "description": (write("description"), "description"),
                 "alternates": (write("objects/info/alternates", b"/x\n"), "alternates"),
                 "objects/info/packs": (write("objects/info/packs", b"P x\n"), "packs"),
                 "a pack": (write("objects/pack/pack-" + "a" * 40 + ".pack"), "pack-"),
                 "a hook": (write("hooks/post-checkout"), "hooks"), "a tag": (write("refs/tags/t"), "refs/tags/t"),
                 "another branch": (write("refs/heads/other"), "other"), "the index": (append("index", b"x"), "index"),
                 "the ref": (append("refs/heads/main", b"x"), "refs/heads/main"), "a link at HEAD": (link_head, "HEAD"),
                 "info/exclude": (write("info/exclude"), "info"), "an object changed": (changed_object, "does not hash to its name"),
                 "an object more": (extra_object, "the objects are not"), "an object as a link": (object_as_link, "(link)"),
                 "an object with a second name": (object_second_name, "2 names"), "an object as a folder": (object_as_folder, "(dir)"),
                 "refs/tags missing": (missing_tags, "refs/tags missing"), "an object over the cap": (over_the_cap, ""),
                 "bytes after an object's stream": (bytes_after_the_stream, "not one whole zlib stream"),
                 "a header length with a leading zero": (header(lambda n: b"0%d" % n), "no leading zero"),
                 "a header length one more than the body": (header(lambda n: b"%d" % (n + 1)), "no leading zero"),
                 "a header length with a sign": (header(lambda n: b"+%d" % n), "no leading zero")}
        self.check_cases(cases)

    def test_the_check_without_the_builds_state(self):
        """git_dir_problem with no state, as check_workspace.py runs it on a finished workspace: it finds the reachable
        objects by reading them and refuses one more, and an index other than the one the files give."""
        src, tree, pin = small_source(self, self.tmp)
        target = self.out / "ws"
        self.assertEqual(s.run(src, str(target), "--example", "small_ex")[0], 0)
        module = self.module(src)
        ex = self.example(src, module)
        place = target / PLACE
        self.assertEqual(module.git_dir_problem(place, ex), "")
        body = b"blob 6\0stray\n"
        name = hashlib.sha1(body).hexdigest()
        (place / ".git" / "objects" / name[:2]).mkdir(exist_ok=True)
        (place / ".git" / "objects" / name[:2] / name[2:]).write_bytes(zlib.compress(body))
        self.assertIn("the objects", module.git_dir_problem(place, ex))
        (place / ".git" / "objects" / name[:2] / name[2:]).unlink()
        with open(place / ".git" / "index", "ab") as handle:
            handle.write(b"x")
        self.assertIn("the index", module.git_dir_problem(place, ex))

    def test_a_file_swapped_between_its_look_and_its_read(self):
        """The properties are checked on the fstat of the descriptor the bytes are read from, not on the look before
        it: a file swapped in between (by os.replace, from a file made beforehand) that fails one is refused, though
        the look saw a good file. Nothing rests on the look's identity: on Linux a new file can take the old one's
        inode number."""
        def executable(path: Path, aside: Path) -> Path:
            (aside / "made").write_bytes(path.read_bytes())  # the same bytes, with the execute bit
            os.chmod(aside / "made", 0o755)
            return aside / "made"

        def two_names(path: Path, aside: Path) -> Path:
            (aside / "made").write_bytes(path.read_bytes())  # the same bytes, with a second name
            os.link(aside / "made", aside / "second")
            return aside / "made"

        def fifo(path: Path, aside: Path) -> Path:
            os.mkfifo(aside / "made")  # opened without blocking, it is never waited on
            return aside / "made"

        def a_md(folder) -> bool:
            return folder.path.name == "small_ex"

        def an_object(folder) -> bool:
            return folder.path.parent.name == "objects"

        cases = {"a work-tree file made executable": (a_md, "a.md", executable, "executable, or more than one name"),
                 "a work-tree file with two names": (a_md, "a.md", two_names, "executable, or more than one name"),
                 "a work-tree file made a FIFO": (a_md, "a.md", fifo, "a.md: not a regular file"),
                 "an object with two names": (an_object, None, two_names, "2 names")}
        for number, (case, (where, only, make, finding)) in enumerate(cases.items()):
            with self.subTest(case=case):
                base = self.tmp / f"case-{number}"
                src, tree, pin = small_source(self, base)
                (base / "aside").mkdir()
                module = self.module(src)
                real = module._Folder.lstat
                swapped = []

                def look_then_swap(folder, name):
                    info = real(folder, name)
                    if not swapped and where(folder) and name == (only or name) and stat.S_ISREG(info.st_mode):
                        os.replace(make(folder.path / name, base / "aside"), folder.path / name)
                        swapped.append(name)
                    return info

                target = self.out / f"ws-{number}"
                with mock.patch.object(module._Folder, "lstat", look_then_swap):
                    code, events, stderr = self.main(module, src, str(target), "--example", "small_ex")
                self.assertTrue(swapped, "nothing was swapped")
                self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-not-clean"}), stderr)
                self.assertIn(finding, stderr)
                self.assertNothingLeft(target)

    def test_each_change_to_the_files(self):
        def change_byte(place, module):
            (place / "a.md").write_bytes(b"jello\n")

        def extra(place, module):
            (place / "extra.md").write_text("x")

        def executable(place, module):
            os.chmod(place / "a.md", 0o755)

        def empty(place, module):
            (place / "empty").mkdir()

        def link(place, module):
            (place / "a.md").unlink()
            os.symlink(place / "sub" / "b.txt", place / "a.md")

        def nested_git(place, module):
            (place / "sub" / ".GIT").mkdir()
            (place / "sub" / ".GIT" / "HEAD").write_text("x")

        def second_name(place, module):
            (self.tmp / "aside").mkdir()
            os.link(place / "a.md", self.tmp / "aside" / "a.md")

        def too_deep(place, module):
            deep = place.joinpath(*["d"] * module.TREE_DEPTH_CAP)
            deep.mkdir(parents=True)
            (deep / "a.md").write_text("a\n")

        self.check_cases({"a path deeper than the cap": (too_deep, "deeper than 256 names"),
                          "a byte": (change_byte, "the commit for the tree on disk"),
                          "an extra file": (extra, "the commit for the tree on disk"),
                          "an executable bit": (executable, "executable"), "an empty folder": (empty, "an empty folder"),
                          "a link": (link, "a link"), "a .GIT below the top": (nested_git, "a .git below the top"),
                          "a file with a second name": (second_name, "more than one name")})


class InitPlantTest(Base):
    """The plant that was a known limit (README.md, Limits, what the review found): a process that can write the target's
    parent puts a .git in the build folder, or in the example's folder, before either repository is made. With a .git
    holding only a config (no HEAD), `git init` made HEAD through a ref transaction, and from Git 2.54 a
    `reference-transaction` hook that config named ran as the user. No Git runs init now: Python's write meets the
    planted .git and the build is git-not-clean, whatever the Git; that nothing runs (`git --version` included) is
    what this test shows for the Git it runs with, and prints. Each shape is planted with every hook event, the
    hooks folder, core.hooksPath, core.fsmonitor, include.path, and an alias. Only the config-only shape (its three
    cases) is one a real `git init` ran a hook for; the other eight (a full repository and a .git file naming one,
    at each site; a plant in the build folder's parent, where the build goes on) were not seen to fire against a
    real init either, so they hold the refusal, or `--version` starting nothing, not the absence of that hook."""

    @staticmethod
    def plant(git_dir: Path, base: Path, full: bool) -> None:
        """Each command and hook marks that it ran by a shell redirection, so no program on PATH is needed."""
        marks = base / "marks"
        (git_dir / "hooks").mkdir(parents=True)
        text = (f"[core]\n\trepositoryformatversion = 0\n\tfsmonitor = : > {marks}/fsmonitor\n\thooksPath = {base}/hooks\n"
                f"[include]\n\tpath = {base}/included\n[alias]\n\tversion = !: > {marks}/alias-version\n")
        text += "".join(f'[hook "c-{e}"]\n\tcommand = : > {marks}/cfg-{e}\n\tevent = {e}\n' for e in EVENTS)
        (git_dir / "config").write_text(text)
        (base / "included").write_text(f'[hook "inc"]\n\tcommand = : > {marks}/inc\n\tevent = reference-transaction\n')
        if full:
            (git_dir / "HEAD").write_text("ref: refs/heads/main\n")
            for sub in ("objects/info", "objects/pack", "refs/heads", "refs/tags"):
                (git_dir / sub).mkdir(parents=True)
        for event in EVENTS:
            for where in (git_dir / "hooks", base / "hooks"):
                (where / event).write_text(f"#!/bin/sh\n: > {marks}/dir-{event}\n")
                os.chmod(where / event, 0o755)

    def test_a_git_planted_before_either_repository_starts_nothing(self):
        pg, command = found_git(self)
        version = subprocess.run([*command, "--version"], env=pg.git_env(), capture_output=True, text=True).stdout.strip()
        sites = {"the workspace's, with the example": ("git_init", ("--example", "small_ex")),
                 "the workspace's, without the example": ("git_init", ()),
                 "the example's": ("init_repo", ("--example", "small_ex"))}
        shapes = ("config only", "a full repository", "a .git file naming one", "in the build folder's parent")
        number, seen = 0, {}
        for site, (init, args) in sites.items():
            for shape in shapes:
                if shape == "in the build folder's parent" and init == "init_repo":
                    continue                                 # no Git runs in the example's folder or its parent at all
                number += 1
                with self.subTest(site=site, shape=shape):
                    base = self.tmp / f"case-{number}"
                    src, tree, pin = small_source(self, base)
                    module = self.module(src)
                    real = getattr(module, init)
                    (base / "marks").mkdir()
                    (base / "hooks").mkdir()
                    out = base / "out"
                    out.mkdir()

                    def plant_then_init(pg_, git_, folder, shape=shape, base=base):
                        if init == "git_init" or folder.name == "small_ex":
                            if shape == "config only":
                                self.plant(folder / ".git", base, full=False)
                            elif shape == "a full repository":
                                self.plant(folder / ".git", base, full=True)
                            elif shape == "a .git file naming one":
                                self.plant(base / "elsewhere" / ".git", base, full=True)
                                (folder / ".git").write_text(f"gitdir: {base / 'elsewhere' / '.git'}\n")
                            else:
                                self.plant(folder.parent / ".git", base, full=True)
                        return real(pg_, git_, folder)

                    with mock.patch.object(module, init, side_effect=plant_then_init):
                        code, events, stderr = self.main(module, src, str(out / "ws"), *args)
                    if shape == "in the build folder's parent":
                        self.assertEqual((code, events[-1]["event"]), (0, "done"), stderr)
                    else:
                        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-not-clean"}), stderr)
                        self.assertIn("empty repository: .git exists", stderr)
                        self.assertFalse(os.path.lexists(out / "ws"), "the target was written")
                        self.assertEqual(self.leftovers(out), [])
                    seen[f"{site} / {shape}"] = sorted(os.listdir(base / "marks"))
                    self.assertEqual(seen[f"{site} / {shape}"], [], f"{version}: a planted hook, alias, or command ran")
        sys.stderr.write(f"\n[plants on {version}: what ran, by site and shape: {seen}]\n")


class InitConfigTest(Base):
    def test_a_config_changed_between_the_init_check_and_its_read_is_refused(self):
        """The config kept for the final byte-for-byte check is checked clean again after it is read: a section
        planted before that read would otherwise be the bytes held to."""
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.init_repo

        def init_then_plant(pg_, git_, folder):
            real(pg_, git_, folder)
            if folder.name == "small_ex":
                with open(folder / ".git" / "config", "a") as handle:
                    handle.write('[remote "origin"]\n\turl = /elsewhere\n')

        with mock.patch.object(module, "init_repo", side_effect=init_then_plant):
            code, events, stderr = self.main(module, src, str(self.out / "ws"), "--example", "small_ex")
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-not-clean"}), stderr)
        self.assertEqual(self.steps(events)[-1], "example-checkout")
        self.assertNothingLeft(self.out / "ws")


class StopTest(Base):
    """A stop sent while Git runs: a Git placed first on PATH sleeps before it runs `archive`, each stop signal is
    sent to the command while it sleeps, and the command waits for that run to return (the wrapper marks it
    done), then reports interrupted, leaving nothing, and no Git running."""

    def sleeping_git(self) -> Path:
        pg, command = found_git(self)
        folder = self.tmp / "sleepy"
        folder.mkdir()
        (folder / "git").write_text("#!/bin/sh\n"
                                    "case \" $* \" in *\" archive \"*)\n"
                                    "  echo $$ > \"$SLEEPY_MARK\"; sleep 1\n"
                                    f"  {command[0]} \"$@\"; status=$?; echo done > \"$SLEEPY_MARK.done\"; exit $status;;\n"
                                    "esac\n"
                                    f"exec {command[0]} \"$@\"\n")
        os.chmod(folder / "git", 0o755)
        return folder

    def test_each_stop_during_the_archive_leaves_nothing(self):
        src, tree, pin = small_source(self, self.tmp)
        folder = self.sleeping_git()
        for args in ((str(self.out / "ws"), "--example", "small_ex"), ("--build-example-bundle", str(self.out / "b.bundle"))):
            for sig in s.load_module(src / s.SCRIPT_REL, "new_workspace_signals").STOP_SIGNALS:
                with self.subTest(command=args[0][-2:], signal=signal.Signals(sig).name):
                    mark = self.tmp / "mark"
                    mark.unlink(missing_ok=True)
                    Path(f"{mark}.done").unlink(missing_ok=True)
                    env = s.env_with(folder, SLEEPY_MARK=str(mark))
                    proc = subprocess.Popen([sys.executable, "-I", "-B", str(src / s.SCRIPT_REL), *args, "--json"], env=env,
                                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    deadline = time.monotonic() + 30
                    while not (mark.exists() and mark.read_text().strip()) and time.monotonic() < deadline:
                        time.sleep(0.02)
                    git_pid = int(mark.read_text())
                    proc.send_signal(sig)
                    stdout, _ = proc.communicate(timeout=60)
                    events = [json.loads(line) for line in stdout.splitlines()]
                    self.assertEqual((proc.returncode, events[-1]), (1, {"event": "failed", "reason": "interrupted"}))
                    self.assertTrue(Path(f"{mark}.done").exists(), "the stop did not wait for the Git run")
                    self.assertEqual(os.listdir(self.out), [])
                    with self.assertRaises(ProcessLookupError):
                        os.kill(git_pid, 0)


class BundleCommandTest(Base):
    def test_where_the_file_goes(self):
        src, tree, pin = small_source(self, self.tmp)
        (self.out / "exists.bundle").write_text("theirs")
        os.symlink(self.tmp / "nowhere", self.out / "dangling.bundle")
        repo_files = self.tmp / "repo" / ".git"  # a folder named .git, in the test's folder
        repo_files.mkdir(parents=True)
        cases = {str(self.out / "exists.bundle"): "out-exists", str(self.out / "dangling.bundle"): "out-exists",
                 str(self.out / "absent" / "b.bundle"): "no-parent", str(repo_files / "b.bundle"): "out-in-git",
                 str(self.out / "x") + "/": "out-not-a-file"}
        for out, reason in cases.items():
            with self.subTest(out=out[len(str(self.tmp)):]):
                code, events, _ = s.run(src, "--build-example-bundle", out)
                self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": reason}))
                self.assertEqual(self.steps(events)[-1], "check-target")
        self.assertEqual((self.out / "exists.bundle").read_text(), "theirs")
        self.assertFalse(os.path.exists(self.tmp / "nowhere"))
        self.assertEqual(os.listdir(repo_files), [])
        self.assertEqual(sorted(os.listdir(self.out)), ["dangling.bundle", "exists.bundle"])

    def test_an_old_git_is_refused(self):
        src, tree, pin = small_source(self, self.tmp)
        code, events, _ = s.run(src, "--build-example-bundle", str(self.out / "b.bundle"),
                                env=s.env_with(s.fake_git(self.tmp / "fake-bin"), FAKE_GIT_MODE="old"))
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "git-too-old", "floor": "2.45"}))
        self.assertEqual(self.steps(events)[-1], "find-git")
        self.assertEqual(os.listdir(self.out), [])

    def test_only_the_file_is_written_from_the_bytes_in_memory(self):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.open_out
        seen = []

        def opening(target):
            seen.append(sorted(os.listdir(self.out)))
            return real(target)

        out = self.out / "small.bundle"
        with mock.patch.object(module, "open_out", side_effect=opening):
            code, events, _ = self.main(module, src, "--build-example-bundle", str(out))
        self.assertEqual(code, 0, events)
        self.assertEqual(self.steps(events), BUNDLE_STEPS)
        self.assertEqual(events[-1], {"event": "done", "bundle": str(out), "commit": pin})
        self.assertEqual((seen, os.listdir(self.out)), ([[]], ["small.bundle"]))
        self.assertEqual(os.stat(out).st_nlink, 1)
        ex = self.example(src, module)
        self.assertEqual(module.read_bundle(out.read_bytes(), ex).keys(), module.read_bundle(self.bundle_of(src), ex).keys())

    def test_a_file_appearing_at_the_name_is_left_as_it_is(self):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.open_out
        out = self.out / "b.bundle"

        def fill_then_open(target):
            out.write_text("theirs")
            return real(target)

        with mock.patch.object(module, "open_out", side_effect=fill_then_open):
            code, events, _ = self.main(module, src, "--build-example-bundle", str(out))
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "out-exists"}))
        self.assertEqual((out.read_text(), os.listdir(self.out)), ("theirs", ["b.bundle"]))
        os.unlink(out)
        os.symlink(self.tmp / "nowhere", out)
        with mock.patch.object(module, "check_out", return_value=out):
            code, events, _ = self.main(module, src, "--build-example-bundle", str(out))
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "out-exists"}))
        self.assertFalse(os.path.exists(self.tmp / "nowhere"), "written through a link at the file's name")

    def test_a_failure_or_a_stop_while_written_removes_the_file(self):
        src, tree, pin = small_source(self, self.tmp)
        out = self.out / "b.bundle"
        for name, effect, expected in (("a write error", OSError(errno.EIO, "I/O error"), {"reason": "cannot-write"}),
                                       ("a stop", None, {"reason": "interrupted"})):
            with self.subTest(case=name):
                module = self.module(src)
                real = os.write

                def failing(fd, data, effect=effect, module=module):
                    if effect is None:
                        raise module.Interrupted()
                    raise effect

                with mock.patch.object(os, "write", side_effect=failing):
                    code, events, _ = self.main(module, src, "--build-example-bundle", str(out))
                self.assertEqual((code, {k: events[-1][k] for k in expected}), (1, expected))
                self.assertNotIn("left", events[-1])
                self.assertEqual(os.listdir(self.out), [])

    def test_its_own_bundle_is_read_back_before_the_file_is_made(self):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.write_bundle

        def one_object_short(commit, objects):
            blob = next(i for i, (kind, _) in objects.items() if kind == b"blob")
            return real(commit, {i: v for i, v in objects.items() if i != blob})

        with mock.patch.object(module, "write_bundle", side_effect=one_object_short):
            code, events, _ = self.main(module, src, "--build-example-bundle", str(self.out / "b.bundle"))
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "example-bundle", "rule": "objects"}))
        self.assertEqual(self.steps(events)[-1], "example-checkout")
        self.assertEqual(os.listdir(self.out), [])

    def test_a_stop_right_after_the_file_is_created_removes_it(self):
        """The create and the binding of what it made are held together: a stop that arrives in between is taken
        once both are known, so the file goes."""
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        real = module.open_out

        def open_then_stop(target):
            made = real(target)
            os.kill(os.getpid(), signal.SIGTERM)
            return made

        with mock.patch.object(module, "open_out", side_effect=open_then_stop):
            code, events, _ = self.main(module, src, "--build-example-bundle", str(self.out / "b.bundle"))
        self.assertEqual((code, events[-1]), (1, {"event": "failed", "reason": "interrupted"}))
        self.assertEqual(os.listdir(self.out), [])

    def test_a_file_replaced_before_its_removal_is_named_left(self):
        src, tree, pin = small_source(self, self.tmp)
        module = self.module(src)
        out = self.out / "b.bundle"

        def replace_then_fail(fd, data):
            os.unlink(out)
            out.write_text("theirs")
            raise OSError(errno.EIO, "I/O error")

        with mock.patch.object(os, "write", side_effect=replace_then_fail):
            code, events, stderr = self.main(module, src, "--build-example-bundle", str(out))
        self.assertEqual((code, events[-1]["reason"], events[-1]["left"]), (1, "cannot-write", str(out)))
        self.assertEqual(out.read_text(), "theirs")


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
        if not (s.ROOT / s.IDEA_SOURCE).is_file():
            self.skipTest(f"the source has no {s.IDEA_SOURCE}")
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
        plain = s.make_source(self.tmp / "plain", extra=(s.IDEA_SOURCE,))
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
