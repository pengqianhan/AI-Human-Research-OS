"""The generator on a workspace built in a temporary folder at run time.

Each case copies generate.py and the skills installer's script and target table
into a fresh folder, writes the rest as literals, and runs the generator there
as a subprocess with a throwaway HOME and USERPROFILE. Nothing is read from
this checkout's own workspace files, so the tests pass in a tree without them.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
GENERATOR = HERE.parent / "generate.py"
_spec = importlib.util.spec_from_file_location("generate_under_test", GENERATOR)
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)  # definitions only: main() runs under __main__
ROOT = HERE.parents[2]
INSTALLER = Path("research-skills-hub/open-paper-skills/research-skill-installer")
INSTALLER_FILES = ["scripts/install_research_skill.py", "assets/targets.toml"]

EMPTY_WARNING = "[generator] warning: portfolio has 0 rows"
MEMORY = (
    "# Memory\n\n"
    "## Active Projects\n\n"
    "| Project | Path | Owner | Stage | Priority | Status | Evaluator | Next action |\n"
    "|---|---|---|---|---|---|---|---|\n"
)
ROW = "| demo | [projects-folder/demo/](../projects-folder/demo/) | human | probe | P1 | active | none | start |\n"
SKILL = "---\nname: example\ndescription: An example skill for the generator's tests.\n---\n"


class GeneratorWorkspaceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "home"
        self.home.mkdir()
        self.ws = Path(tmp.name) / "workspace"

    def build(self, *, rows: str = "", skill: bool = True, memory: str | None = MEMORY) -> None:
        """The smallest workspace the generator passes on.

        AGENTS.md marks the root; the installer must load and list its targets;
        validation needs one hub skill and memory/MEMORY.md with its Active
        Projects table (`memory=None` leaves the file out). Everything else the
        generator reads (projects-folder/, HANDOFF.md, the policy and decisions
        sections) is only warned about when absent.
        """
        (self.ws / "os-ui" / "generator").mkdir(parents=True)
        shutil.copy2(GENERATOR, self.ws / "os-ui" / "generator" / "generate.py")
        (self.ws / "AGENTS.md").write_text("# Test workspace\n", encoding="utf-8")
        for rel in INSTALLER_FILES:
            dest = self.ws / INSTALLER / rel
            dest.parent.mkdir(parents=True)
            shutil.copy2(ROOT / INSTALLER / rel, dest)
        if skill:
            skill_dir = self.ws / "research-skills-hub" / "open-paper-skills" / "example"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(SKILL, encoding="utf-8")
        if memory is not None:
            (self.ws / "memory").mkdir()
            (self.ws / "memory" / "MEMORY.md").write_text(memory + rows, encoding="utf-8")

    def run_generator(self) -> subprocess.CompletedProcess[str]:
        env = {k: v for k, v in os.environ.items() if k not in ("CODEX_HOME", "CLAUDE_CONFIG_DIR")}
        env["HOME"] = env["USERPROFILE"] = str(self.home)
        return subprocess.run(
            [sys.executable, str(self.ws / "os-ui" / "generator" / "generate.py")],
            cwd=self.ws,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )

    def snapshot(self) -> dict:
        path = self.ws / "os-ui" / "frontend" / "public" / "state.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_empty_portfolio_warns_and_passes(self):
        self.build(rows="")
        result = self.run_generator()
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn(EMPTY_WARNING, result.stderr)
        self.assertNotIn("[validate] FAIL", result.stderr)
        self.assertIn("[validate] PASS", result.stdout)
        state = self.snapshot()
        self.assertEqual(state["portfolio"], [])
        # The global targets resolve under the throwaway home, not the real one.
        global_targets = [t for t in state["store"]["targets"] if t["scope"] == "global"]
        self.assertTrue(global_targets)
        for target in global_targets:
            self.assertTrue(Path(target["path"]).is_relative_to(self.home), target["path"])

    def test_one_row_passes_as_before(self):
        self.build(rows=ROW)
        result = self.run_generator()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn(EMPTY_WARNING, result.stderr)
        self.assertIn("[validate] PASS", result.stdout)
        portfolio = self.snapshot()["portfolio"]
        self.assertEqual([row["project"] for row in portfolio], ["demo"])
        self.assertEqual(portfolio[0]["path"], "projects-folder/demo/")

    def assert_portfolio_unreadable(self, reason: str) -> None:
        result = self.run_generator()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f"[validate] FAIL: {reason}, so the portfolio cannot be read", result.stderr)
        self.assertNotIn(EMPTY_WARNING, result.stderr)

    def test_memory_without_the_table_fails(self):
        # A malformed workspace, not an empty one: no Active Projects section.
        self.build(memory="# Memory\n\nNo table here.\n")
        self.assert_portfolio_unreadable("memory/MEMORY.md has no '## Active Projects' table")

    def test_heading_without_a_table_fails(self):
        self.build(memory="# Memory\n\n## Active Projects\n\nNone yet.\n")
        self.assert_portfolio_unreadable("memory/MEMORY.md has no '## Active Projects' table")

    def test_memory_absent_fails(self):
        self.build(memory=None)
        self.assert_portfolio_unreadable("memory/MEMORY.md not found")

    def test_no_hub_skill_still_fails(self):
        # The other rules stay: "no hub skills found" still fails validation.
        self.build(rows=ROW, skill=False)
        result = self.run_generator()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("[validate] FAIL: no hub skills found", result.stderr)


def same_file(a: str, b: str) -> bool:
    """Whether two paths are one file by device and inode (the tests' own check, apart from the code under test)."""
    try:
        x, y = os.stat(a), os.stat(b)
    except OSError:
        return False
    return (x.st_dev, x.st_ino) == (y.st_dev, y.st_ino)


class WhichGitTest(unittest.TestCase):
    """find_git, the twins' rule (os-harness/tests/test_git_state.py WhichGitTest), with everything injected."""

    def test_only_absolute_entries_outside_the_workspace(self):
        exists = {"/work/W/bin/git", "/usr/local/bin/git", "rel/git"}.__contains__
        env = {"PATH": "rel:/work/W/bin:/usr/local/bin"}
        self.assertEqual(gen.find_git(env, ("/work/W",), "linux", exists, lambda p: p), "/usr/local/bin/git")
        self.assertIsNone(gen.find_git({"PATH": "rel:/work/W/bin"}, ("/work/W",), "linux", exists, lambda p: p))
        # A link elsewhere whose real path lies in the workspace is skipped too.
        self.assertIsNone(gen.find_git({"PATH": "/usr/local/bin"}, ("/work/W",), "linux", exists, lambda p: "/work/W/bin/git"))
        self.assertIsNone(gen.find_git({}, (), "linux", exists, lambda p: p), "no PATH, no git")

    def test_windows_takes_only_git_exe_or_com(self):
        exists = {r"C:\Git\cmd\git.cmd", r"C:\Git\bin\git.exe"}.__contains__
        env = {"Path": r'C:\Git\cmd;"C:\Git\bin"'}
        self.assertEqual(gen.find_git(env, (), "win32", exists, lambda p: p), r"C:\Git\bin\git.exe")

    def test_the_macos_stub_is_not_git(self):
        exists = {"/usr/bin/git"}.__contains__
        calls = []

        def probe(command, timeout):
            calls.append(command)
            return None  # xcode-select -p without the Command Line Tools fails

        self.assertIsNone(gen.find_git({"PATH": "/usr/bin"}, (), "darwin", exists, lambda p: p, probe))
        self.assertEqual(calls, [["/usr/bin/xcode-select", "-p"]])
        # Linux, the same files: /usr/bin/git is Git, and xcode-select is never asked.
        self.assertEqual(gen.find_git({"PATH": "/usr/bin"}, (), "linux", exists, lambda p: p, probe), "/usr/bin/git")
        self.assertEqual(len(calls), 1)

    def test_the_shim_is_never_run_the_developer_folders_git_is(self):
        exists = {"/usr/bin/git", "/opt/link/git", "/Dev/usr/bin/git", "/work/W/Dev/usr/bin/git", "Dev/usr/bin/git",
                  "/Dev\r/usr/bin/git", "/Dev\0/usr/bin/git"}.__contains__
        links = {"/opt/link/git": "/usr/bin/git"}  # a link elsewhere on PATH to the shim

        def real(path):
            return links.get(path, path) if path != "/Missing/usr/bin/git" else None

        def pick(answer, path="/usr/bin"):
            return gen.find_git({"PATH": path}, ("/work/W",), "darwin", exists, real, lambda c, t: answer)

        self.assertEqual(pick("/Dev\n"), "/Dev/usr/bin/git")
        self.assertEqual(pick("/Dev/\n"), "/Dev/usr/bin/git")
        self.assertEqual(pick("/Dev\n", path="/opt/link"), "/Dev/usr/bin/git", "a link to the shim is the shim")
        refused = {
            "xcode-select failed": None,
            "an empty answer": "",
            "a relative path": "Dev\n",
            "two lines": "/Dev\n/Other\n",
            "a carriage return": "/Dev\r\n",
            "a NUL": "/Dev\0\n",
            "a folder with no Git": "/NoGit\n",
            "a Git that does not resolve": "/Missing\n",
            "a Git inside the workspace": "/work/W/Dev\n",
            "the shim again": "/\n",
        }
        for name, answer in refused.items():
            with self.subTest(name):
                self.assertIsNone(pick(answer))
        links["/Dev/usr/bin/git"] = "/Dev/libexec/git-real"  # its real path is what runs
        exists_real = {"/usr/bin/git", "/Dev/libexec/git-real"}.__contains__
        self.assertEqual(gen.find_git({"PATH": "/usr/bin"}, (), "darwin", exists_real, real, lambda c, t: "/Dev\n"),
                         "/Dev/libexec/git-real")

    def test_the_probe_runs_without_the_variables_that_choose_the_program(self):
        seen = {}

        def record(command, **kwargs):
            seen.update(kwargs.get("env") or {"<inherited>": "1"})
            return subprocess.CompletedProcess(command, 0, stdout=b"/Dev\n")

        with mock.patch.dict(os.environ, {"DEVELOPER_DIR": "/elsewhere", "xcrun_db": "/elsewhere/db"}), \
                mock.patch.object(gen.subprocess, "run", record):
            self.assertEqual(gen.xcode_select(["/usr/bin/xcode-select", "-p"], 1.0), "/Dev\n")
        self.assertNotIn("<inherited>", seen)
        self.assertNotIn("DEVELOPER_DIR", seen)  # xcode-select -p would print it instead of the selected folder
        self.assertNotIn("xcrun_db", seen)

    def test_variables_that_choose_the_program_are_dropped_and_nothing_else(self):
        env = gen.git_child_env({"PATH": "/bin", "HOME": "/h", "GIT_DIR": "/g", "DEVELOPER_DIR": "/x", "SDKROOT": "/x",
                                 "TOOLCHAINS": "x", "DYLD_INSERT_LIBRARIES": "/x.dylib", "LD_PRELOAD": "/x.so",
                                 "LD_LIBRARY_PATH": "/x", "LDFLAGS": "-L/x", "xcrun_db": "/x", "XCRUN_VERBOSE": "1",
                                 "Xcrun_Nocache": "1", "XCRUNX": "kept: not the prefix xcrun_"})
        self.assertEqual(sorted(env), ["GIT_DIR", "HOME", "LDFLAGS", "PATH", "XCRUNX"])

    def test_both_git_calls_run_the_git_found_without_those_variables(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".git").mkdir()
            calls = []

            def record(command, **kwargs):
                calls.append((command, kwargs))
                return subprocess.CompletedProcess(command, 0, stdout="abc1234\n" if "rev-parse" in command else "", stderr="")

            with mock.patch.object(gen, "find_git", lambda **kw: "/found/bin/git") as _, \
                    mock.patch.dict(os.environ, {"DYLD_INSERT_LIBRARIES": "/x.dylib", "xcrun_db": "/x"}), \
                    mock.patch.object(gen.subprocess, "run", record):
                self.assertEqual(gen.build_meta(root)["repo_head"], "abc1234")
                gen.build_activity(root, [])
            self.assertEqual([c[0][0] for c in calls], ["/found/bin/git", "/found/bin/git"])
            for _, kwargs in calls:
                self.assertNotIn("DYLD_INSERT_LIBRARIES", kwargs["env"])
                self.assertNotIn("xcrun_db", kwargs["env"])

    def test_no_git_by_the_rule_reads_as_a_missing_git_did(self):
        # Before the rule a missing `git` raised FileNotFoundError(2, ..., "git"), which each call warns about,
        # leaving repo_head null and the activity without Git entries; that is what no Git by the rule does.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".git").mkdir()
            err = io.StringIO()
            with mock.patch.object(gen, "find_git", lambda **kw: None), contextlib.redirect_stderr(err), \
                    mock.patch.object(gen.subprocess, "run", side_effect=AssertionError("a git ran")):
                self.assertIsNone(gen.build_meta(root)["repo_head"])
                self.assertEqual(gen.build_activity(root, []), [])
            self.assertEqual(err.getvalue().splitlines(), [
                "[generator] warning: git rev-parse errored: [Errno 2] No such file or directory: 'git'",
                "[generator] warning: git log errored: [Errno 2] No such file or directory: 'git'",
            ])


def poison_xcrun_cache(path: Path, program: Path) -> bool:
    """Rewrite every `git|...` entry of a scratch xcrun cache to name `program` (the twins' tests' helper of
    the same name): b"XR1L", a 4-byte version and an 8-byte string-table size (little-endian), 16-byte (key
    offset, value offset) pairs, then the NUL-ended strings. False when the file does not parse so, or names
    no git entry."""
    data = path.read_bytes()
    if len(data) < 16 or data[:4] != b"XR1L":
        return False
    version, size = struct.unpack_from("<IQ", data, 4)
    if size > len(data) - 16 or (len(data) - 16 - size) % 16:
        return False
    strings = data[len(data) - size:]
    pairs = [struct.unpack_from("<QQ", data, 16 + 16 * i) for i in range((len(data) - 16 - size) // 16)]

    def at(offset: int) -> bytes:
        end = strings.find(b"\0", offset)
        if offset >= len(strings) or end < 0:
            raise ValueError(offset)
        return strings[offset:end]

    try:
        entries = [(at(key), at(value)) for key, value in pairs]
    except ValueError:
        return False
    if not any(key.startswith(b"git|") for key, _ in entries):
        return False
    entries = [(key, os.fsencode(program) if key.startswith(b"git|") else value) for key, value in entries]
    blob, offsets = b"", []
    for key, value in entries:
        offsets.append((len(blob), len(blob) + len(key) + 1))
        blob += key + b"\0" + value + b"\0"
    path.write_bytes(b"XR1L" + struct.pack("<IQ", version, len(blob))
                     + b"".join(struct.pack("<QQ", k, v) for k, v in offsets) + blob)
    return True


# Run as the generator's process: it refuses to start the shim (by device and inode, a bare name looked up
# on the child's PATH), recording the attempt instead, and then runs the generator as __main__. So no
# version of the code under test can run the shim from this test, and an attempt fails it.
GUARD = r'''
import os, runpy, shutil, subprocess, sys
record, generator = sys.argv[1], sys.argv[2]
shim = os.stat("/usr/bin/git")
Popen = subprocess.Popen
class Guarded(Popen):
    def __init__(self, args, *rest, **kwargs):
        program = os.fsdecode(args[0] if isinstance(args, (list, tuple)) else args)
        env = kwargs.get("env") or os.environ
        found = program if "/" in program else shutil.which(program, path=env.get("PATH", ""))
        try:
            st = os.stat(found) if found else None
        except OSError:
            st = None
        if st is not None and (st.st_dev, st.st_ino) == (shim.st_dev, shim.st_ino):
            with open(record, "a") as f:
                f.write(program + "\n")
            raise FileNotFoundError(2, "refused by the test: the shim", program)
        super().__init__(args, *rest, **kwargs)
subprocess.Popen = Guarded
sys.argv = [generator]
runpy.run_path(generator, run_name="__main__")
'''


@unittest.skipIf(sys.platform != "darwin" or not os.path.isfile(gen.SHIM), "only macOS has the /usr/bin/git shim")
class ShimReproductionTest(GeneratorWorkspaceTest):
    """The reviewer's reproduction: the generator on a workspace with a .git, PATH starting /usr/bin, a
    poisoned scratch cache in xcrun_db."""

    def test_the_generator_never_runs_the_shim_and_reads_head_with_the_developer_folders_git(self):
        self.build(rows=ROW)
        scratch = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, scratch, True)
        usr_first = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}
        # The pin, in this process, before anything runs: the lookup's answer is not the shim. The generator's
        # git child drops xcrun_db, so a shim it ran would read the per-user cache, never the scratch one: the
        # marker check below cannot fail on its own, and this assertion and the guard are what fail.
        git = gen.find_git(usr_first, outside=(str(self.ws),))
        if git is None:
            self.skipTest("no developer folder with a Git (the Command Line Tools stub)")
        self.assertFalse(same_file(git, gen.SHIM), f"the lookup answers the shim: {git}")
        # The control: bare `git` with a poisoned scratch cache runs the planted program.
        cache, marker = scratch / "xcrun_db", scratch / "marker"
        planted = scratch / "planted.sh"
        planted.write_text(f'#!/bin/sh\necho "$*" >> "{marker}"\nexit 1\n', encoding="utf-8")
        planted.chmod(0o755)
        shim_env = {**usr_first, "HOME": str(self.home), "xcrun_db": str(cache)}
        subprocess.run([gen.SHIM, "--version"], env=shim_env, capture_output=True, timeout=60)
        if not cache.exists() or not poison_xcrun_cache(cache, planted):
            self.skipTest("the shim made no cache in the format this test rewrites")
        subprocess.run(["git", "--version"], env=shim_env, capture_output=True, timeout=60)
        if not marker.exists():
            self.skipTest("the control did not run the program a poisoned xcrun cache names")
        marker.unlink()
        # The workspace's repository, made with the Git the rule chose (identity on the command line).
        hermetic = {**usr_first, "HOME": str(self.home), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}
        for step in (["init", "-q", "--template=", "."], ["-c", "user.name=test", "-c", "user.email=test@example.invalid",
                                                           "commit", "--allow-empty", "-qm", "one"]):
            made = subprocess.run([git, *step], cwd=self.ws, env=hermetic, capture_output=True, text=True, timeout=60)
            self.assertEqual(made.returncode, 0, made.stderr)
        head = subprocess.run([git, "rev-parse", "--short", "HEAD"], cwd=self.ws, env=hermetic, capture_output=True,
                              text=True, timeout=60).stdout.strip()
        guard, record = scratch / "guard.py", scratch / "refused"
        guard.write_text(GUARD, encoding="utf-8")
        run = subprocess.run([sys.executable, str(guard), str(record), str(self.ws / "os-ui" / "generator" / "generate.py")],
                             cwd=self.ws, env={**shim_env}, capture_output=True, text=True, timeout=120)
        self.assertFalse(record.exists(), f"the generator tried to start the shim: {record.read_text() if record.exists() else ''}")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(self.snapshot()["meta"]["repo_head"], head, "the developer folder's Git read HEAD")
        self.assertTrue(any(a["source"] == f"git {head}" for a in self.snapshot()["activity"]))
        self.assertFalse(marker.exists(), "the program the poisoned cache names ran")  # consistency only, see above

    # The workspace tests themselves run once, in GeneratorWorkspaceTest.
    test_empty_portfolio_warns_and_passes = None
    test_one_row_passes_as_before = None
    test_memory_without_the_table_fails = None
    test_heading_without_a_table_fails = None
    test_memory_absent_fails = None
    test_no_hub_skill_still_fails = None


if __name__ == "__main__":
    unittest.main()
