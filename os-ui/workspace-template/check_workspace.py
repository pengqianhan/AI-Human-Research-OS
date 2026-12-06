#!/usr/bin/env python3
"""Build a new workspace into a folder and check that it works: the template's check, as CI runs it.

    uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/check_workspace.py <folder> [--example nanochat_cpu]

<folder> must be absent or empty, and a folder only the person (or CI) writes. Given that, the check writes
only inside it: the workspace at <folder>/workspace, built by this source's new_workspace.py, started isolated
and without bytecode (python -I -B) as documented, and a throwaway HOME at <folder>/home. Every Python it
starts carries -I -B (a script through a small runner that puts the script's own folder on sys.path, as a
plain start would) and runs as this Python, in the workspace, with that HOME (and USERPROFILE), with CODEX_HOME,
CLAUDE_CONFIG_DIR, and OS_HARNESS_SESSIONS unset, and with bytecode off. None of them uses the network.

The check is not built against another process writing <folder> while it runs: it reads the workspace by
path, following links, and runs Git (the bundle's clone, fsck, count-objects, rev-parse), the real adopt, and the
refresh check's refresh, in <folder>/refresh-copy, there, so such a process can make Git run its program, or move the clone's writes elsewhere, while the check
still passes (README.md, Limits). A `passed` is evidence only for a folder of the person's own.

Deadlines, two cases. A program the check itself times out (subprocess.run's deadline: 180 s for a Python,
project_git's 10 s for a Git command) fails the check that started it, with the command and the deadline named;
no check after it runs, and the run ends `check: FAILED`; that program is killed, but a child of it may outlive
it. A Git that project_git's rule cannot give (none found, too old, or its own --version run past the rule's
deadline) fails each check that asks for it, with the rule's reason in the line, and the run goes on to the
checks that need no Git.

The checks, each printed as OK, FAIL, REPORT (never fails), or SKIP with its reason:
  build          new_workspace.py --json exits 0; its steps are the documented ones in order; one done, no failed
  markers        the client's three markers (AGENTS.md, os-harness/harness.py, os-ui/generator/generate.py)
  tree           right after the build, before any program runs on it: the workspace's files, links, and
                 folders are exactly the manifest's (with the links' copies where a link was copied) plus
                 .git's clean-init files and folders, so anything the manifest does not name fails; each copy
                 and each stub has its source's bytes and executable bit, each link its target, and viz.html
                 the bytes generate_visualization writes for the template's wiki stubs
  git-clean      the finished .git is what project_git's clean-init check accepts
  own-content    no file of the workspace other than a copy, holding more than whitespace, has the content of a file
                 the source tracks outside this template folder (a file of whitespace only carries no one's content,
                 so it cannot be the owner's content coming along); skipped for one reason only, a source that is not a Git
                 checkout (NotACheckout); no Git by project_git's rule, or `git ls-files` failing, fails it
  stub-links     the stubs, AGENTS.md included, have no relative link the workspace lacks
  copy-links     the copies' relative links the workspace lacks (REPORT)
  git-state      the workspace's own os-harness/git_state.py reads it as a repository on main, no commit yet
  generator      os-ui/generator/generate.py exits 0
  validate       research-project-manager validate exits 0
  paper-wiki     the paper-wiki validation passes, as verify.sh runs it
  skills         the installer's read-only status shows the five skills installed in both agents' folders
  read-only      harness sessions, installer list, project manager status, paper-search sources: each exits 0
  refresh        on a copy of the workspace at <folder>/refresh-copy, with a copy changed, a copy deleted, a stub
                 edited, and an unnamed file added: new_workspace.py --refresh reports and restores exactly the two
                 copies and leaves every other entry (each .git included) as it was; a second refresh writes nothing
With --example the workspace is built with the example, and the checks change or are added so:
  build          the example's steps; the commit its files give, computed here from the bytes on disk, is the
                 manifest's pin and the one the done event names
  bundle         --build-example-bundle <folder>/bundle/<name>.bundle exits 0; the commit its bytes give, read
                 here, is the workspace's; a guarded clone of it in this folder passes `git fsck --strict --full`
                 and is at that commit and tree (`git bundle verify` reads the header only)
  tree           the stub editions in place of their stubs, the idea's copy, and the example's files, each with
                 the bytes of the blob its commit lists (from the source's HEAD where the source is a checkout,
                 else from the example's own repository); the example's .git is example-git's
  example-git    the example's .git is exactly what new_workspace.py's allowlist names, every object file read,
                 inflated, and hashed again, the objects exactly those the pinned commit reaches, found from them,
                 its files the pinned commit's; and a guarded Git: `fsck --strict --full` exits 0, its object count
                 is the files', and HEAD^{tree} is the source's HEAD:<source> where the source is a checkout
  own-content    one named exception: exactly the example's files and its idea's copy
  stub-links     the editions and the idea's copy too
  git-state      also: git_state.py reads the example as on main at the pin, nothing changed or untracked
  ignored        the workspace's repository sees the example's folder as ignored
  generator      also: its state.json holds the example as a registered project
  validate       also: no finding for the example
  adopt          in a copy of the workspace with the base stubs back in place of the editions, the real
                 `research-project-manager adopt <name>` writes exactly the editions' bytes
Exit 0 when nothing failed, 1 otherwise, 2 on a usage error. Standard library only, Python 3.12.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True  # first thing, as new_workspace.py does

import argparse  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import types  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Dict, List, Optional, Tuple  # noqa: E402
from urllib.parse import unquote  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent
ROOT = TEMPLATE.parent.parent  # the source root, by the same rule as new_workspace.py
TEMPLATE_REL = "os-ui/workspace-template"
FIVE = ("paper-search", "paper-wiki-manager", "project-dispatch", "research-project-manager", "research-skill-installer")
MARKERS = ("AGENTS.md", "os-harness/harness.py", "os-ui/generator/generate.py")
HUB = "research-skills-hub/open-paper-skills"
TIMEOUT = 180  # seconds for any one program


def load(path: Path, name: str) -> types.ModuleType:
    """A module from its source bytes, compiled and executed: never an import loader, so no bytecode is read
    or written."""
    module = types.ModuleType(name)
    module.__file__ = str(path)
    code = compile(path.read_bytes(), str(path), "exec", dont_inherit=True)
    sys.modules[name] = module  # a dataclass looks its module up while its class is made
    try:
        exec(code, module.__dict__)
    finally:
        sys.modules.pop(name, None)
    return module


# --- Relative links in Markdown (the import kit's dangling_links logic is the model) ----------

LINK_MD = re.compile(r"\]\((<[^>]+>|[^)\s]+)")
LINK_REF = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(\S+)", re.M)
LINK_HTML = re.compile(r'(?:href|src|srcset)="([^"]+)"')


def relative_links(text: str) -> List[str]:
    """Relative link targets outside fenced blocks and inline code, without anchors or queries."""
    found: List[str] = []
    fenced = False
    for line in text.split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        parts = line.split("`")
        for k in range(0, len(parts), 2):
            for pattern in (LINK_MD, LINK_REF, LINK_HTML):
                found.extend(pattern.findall(parts[k]))
    out = []
    for raw in found:
        bare = raw[1:-1] if raw.startswith("<") else raw
        if re.match(r"^[a-z][a-z0-9+.-]*:", bare, re.I) or not re.match(r"^[\w.~%-]", bare) or re.search(r"['\"]", bare):
            continue  # an address, an anchor, an absolute path, or text that only looks like a link
        path = bare.split("#", 1)[0].split("?", 1)[0]
        if path:
            out.append(unquote(path))
    return out


def dangling(rel: str, text: str, holds) -> List[str]:
    """The relative links of the Markdown file at workspace path `rel` whose target `holds` says is absent."""
    base = os.path.dirname(rel)
    out = []
    for target in relative_links(text):
        norm = os.path.normpath(os.path.join(base, target)).replace(os.sep, "/")
        if norm == ".":
            continue
        if norm == ".." or norm.startswith("../") or not holds(norm.rstrip("/")):
            out.append(norm)
    return out


# --- The check -----------------------------------------------------------------------------


class Report:
    def __init__(self):
        self.failed = 0
        self.at = "build"  # the check now running: the one a program past its deadline fails

    def line(self, status: str, name: str, detail: str = "") -> None:
        if status == "FAIL":
            self.failed += 1
        print(f"{status:<6} {name}" + (f": {detail}" if detail else ""), flush=True)

    def check(self, name: str, problems: List[str], ok_detail: str = "") -> None:
        if problems:
            self.line("FAIL", name, "; ".join(problems[:20]) + (f" (+{len(problems) - 20} more)" if len(problems) > 20 else ""))
        else:
            self.line("OK", name, ok_detail)


def child_env(home: Path) -> Dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "OS_HARNESS_SESSIONS")}
    env.update(HOME=str(home), USERPROFILE=str(home), PYTHONDONTWRITEBYTECODE="1")
    return env


# Runs a script under -I as a plain start would: its own folder first on sys.path, then the script as __main__.
SCRIPT_RUNNER = ("import os, runpy, sys; script = sys.argv[1]; sys.argv = sys.argv[1:]; "
                 "sys.path.insert(0, os.path.dirname(os.path.abspath(script))); runpy.run_path(script, run_name='__main__')")


def run(args: List[str], cwd: Path, env: Dict[str, str], direct: bool = False) -> subprocess.CompletedProcess:
    """A Python child with -I -B: `args` after `-c <code>` when it starts with "-c", else a script through
    SCRIPT_RUNNER; `direct` starts a script as itself (the builder, which needs no folder on sys.path)."""
    if args[0] == "-c" or direct:
        command = [sys.executable, "-I", "-B", *args]
    else:
        command = [sys.executable, "-I", "-B", "-c", SCRIPT_RUNNER, *args]
    return subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=TIMEOUT)


def shown(command) -> str:
    """A command line for a report line: the runner's code named, not printed, and a long line cut in its
    middle, so its program and its subcommand both show."""
    text = " ".join("<runner>" if word == SCRIPT_RUNNER else str(word) for word in command)
    return text if len(text) <= 300 else f"{text[:120]} ... {text[-170:]}"


def tail(done: subprocess.CompletedProcess) -> str:
    text = " ".join((done.stdout + done.stderr).split())
    return f"exit {done.returncode}: {text[-600:]}"


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class NotACheckout(Exception):
    """The one reason own-content is skipped: the source is not a Git checkout. It is no LookupError, so no
    handler of a Git that cannot be had or read catches it, and no other reason becomes a skip."""


def tracked_outside_template() -> Dict[str, str]:
    """Blob id -> path of each file the source's Git tracks outside this template folder, read-only, by
    research-project-manager's rule for which Git. NotACheckout where the source is not a Git checkout;
    LookupError, with the reason, where the rule gives no Git or `git ls-files` fails."""
    if not os.path.lexists(ROOT / ".git"):
        raise NotACheckout("the source is not a Git checkout")
    pg = load(ROOT / HUB / "research-project-manager/scripts/project_git.py", "project_git_for_check")
    command, reason = pg.locate(ROOT)
    if command is None:
        raise LookupError(f"no Git by project_git's rule ({reason})")
    argv = [*command, *pg.guard_args(ROOT / ".git", ROOT), "ls-files", "-z", "--stage", "--", "."]
    done = subprocess.run(argv, cwd=ROOT, env=pg.git_env(), stdin=subprocess.DEVNULL, capture_output=True, timeout=pg.DEADLINE)
    if done.returncode != 0:
        raise LookupError(f"git ls-files failed: {done.stderr.decode(errors='replace')[:300]}")
    ids: Dict[str, str] = {}
    for record in done.stdout.split(b"\0"):
        if record:
            meta, path = record.split(b"\t", 1)
            rel = path.decode("utf-8")
            if not rel.startswith(TEMPLATE_REL + "/"):
                ids.setdefault(meta.decode().split()[1], rel)
    return ids


def guarded_git(pg, repo: Path, args: List[str]) -> subprocess.CompletedProcess:
    """One read-only Git run on `repo` by project_git's rule for which Git, its environment, and its guard arguments."""
    command, reason = pg.locate(repo)
    if command is None:
        raise LookupError(f"no Git by project_git's rule ({reason})")
    return subprocess.run([*command, *pg.guard_args(repo / ".git", repo), *args], cwd=repo, env=pg.git_env(),
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=pg.DEADLINE)


def bundle_judge(pg, bundle: Path, dest: Path, commit: str, tree: Optional[str]) -> List[str]:
    """A guarded Git reads the bundle's pack: a clone of it into `dest`, in the check's own folder (only the file
    transport allowed, no hook, no template, objects checked as they arrive, nothing checked out), then
    `fsck --strict --full` there; its HEAD must be `commit` and its HEAD^{tree} `tree` (when this check's own
    reading gave one). The problems, if any. (`git bundle verify` reads the header only: it accepts a bundle
    whose pack is damaged.)"""
    command, reason = pg.locate(dest.parent)
    if command is None:
        return [f"no Git by project_git's rule ({reason})"]
    cloned = subprocess.run([*command, "-c", "protocol.allow=never", "-c", "protocol.file.allow=always", "-c",
                             f"core.hooksPath={pg.DEV_NULL}", "-c", "core.fsmonitor=false", "-c",
                             f"core.attributesFile={pg.DEV_NULL}", "-c", "transfer.fsckObjects=true", "clone", "--quiet",
                             "--template=", "--no-checkout", "--branch", "main", str(bundle), str(dest)],
                            cwd=dest.parent, env=pg.git_env(), stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=pg.DEADLINE)
    if cloned.returncode != 0:
        return [f"git clone of the bundle exit {cloned.returncode}: {cloned.stderr.decode(errors='replace')[-300:]}"]
    problems = []
    fsck = guarded_git(pg, dest, ["fsck", "--strict", "--full", "--no-progress"])
    if fsck.returncode != 0:
        problems.append(f"git fsck --strict --full on the bundle's clone exit {fsck.returncode}")
    heads = guarded_git(pg, dest, ["rev-parse", "HEAD", "HEAD^{tree}"]).stdout.decode().split()
    if heads[:1] != [commit] or (tree is not None and heads[1:] != [tree]):
        problems.append(f"the bundle's clone is at commit and tree {heads}, not {commit} and {tree}")
    return problems


def example_listing(pg, ws: Path, ex) -> Dict[str, Tuple[str, str]]:
    """path below the example -> (mode, blob id) of every file of its commit: from the source's HEAD where the source
    is a Git checkout (the commit's tree is that tree), else from the example's own repository at the pin."""
    if os.path.lexists(ROOT / ".git"):
        done = guarded_git(pg, ROOT, ["ls-tree", "-r", "-z", "HEAD", "--", ex.source])
        prefix = ex.source + "/"
    else:
        done = guarded_git(pg, ws.joinpath(*ex.path.split("/")), ["ls-tree", "-r", "-z", ex.commit])
        prefix = ""
    if done.returncode != 0:
        raise LookupError(f"git ls-tree failed: {done.stderr.decode(errors='replace')[:300]}")
    listing = {}
    for record in done.stdout.split(b"\0"):
        if record:
            meta, path = record.split(b"\t", 1)
            mode, _kind, oid = meta.decode().split()
            rel = path.decode("utf-8")
            if rel.startswith(prefix):
                listing[rel[len(prefix):]] = (mode, oid)
    return listing


def workspace_entries(ws: Path) -> Dict[str, str]:
    """Every file and link in the workspace by relative path ("file" or "link"), .git included; no link is
    followed, and folders are not listed."""
    found: Dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(ws, followlinks=False):
        for name in list(dirnames):
            if os.path.islink(os.path.join(dirpath, name)):
                dirnames.remove(name)
                filenames.append(name)
        for name in filenames:
            path = Path(dirpath) / name
            found[path.relative_to(ws).as_posix()] = "link" if path.is_symlink() else "file"
    return found


def workspace_folders(ws: Path) -> set:
    """Every folder in the workspace by relative path, .git's included; a link to a folder is not one."""
    found = set()
    for dirpath, dirnames, _ in os.walk(ws, followlinks=False):
        for name in list(dirnames):
            if os.path.islink(os.path.join(dirpath, name)):
                dirnames.remove(name)
            else:
                found.add((Path(dirpath) / name).relative_to(ws).as_posix())
    return found


def snapshot(root: Path) -> Dict[str, tuple]:
    """Every entry under `root`, links not followed: its kind, mode, inode, and modification time, and a file's
    digest or a link's target."""
    found: Dict[str, tuple] = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            info = os.lstat(path)
            extra = (hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() and not path.is_symlink()
                     else os.readlink(path) if path.is_symlink() else "")
            found[path.relative_to(root).as_posix()] = (info.st_mode, info.st_ino, info.st_mtime_ns, extra)
    return found


def workspace_files(ws: Path) -> Dict[str, Path]:
    """Every file in the workspace by relative path, .git included; links are neither followed nor listed."""
    found: Dict[str, Path] = {}
    for dirpath, dirnames, filenames in os.walk(ws, followlinks=False):
        dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
        for name in filenames:
            path = Path(dirpath) / name
            if not path.is_symlink():
                found[path.relative_to(ws).as_posix()] = path
    return found


def main(argv: Optional[List[str]] = None) -> int:
    report = Report()
    try:
        return checks(argv, report)
    except subprocess.TimeoutExpired as exc:  # the program alone is killed: a child of it may outlive it
        report.line("FAIL", report.at, f"{shown(exc.cmd)} passed its {exc.timeout:g} s deadline; no check after it ran")
        print(f"check: FAILED ({report.failed})", flush=True)
        return 1


def checks(argv: Optional[List[str]], report: Report) -> int:
    parser = argparse.ArgumentParser(description="Build a new workspace into a folder and check that it works.")
    parser.add_argument("folder", help="absent or empty, and written only by you (or CI): given that, the check writes "
                                       "only inside it (README.md, Check a workspace)")
    parser.add_argument("--example", metavar="NAME")
    args = parser.parse_args(argv)
    folder = Path(os.path.abspath(args.folder))
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        parser.error(f"{folder} is not an empty folder")
    folder.mkdir(parents=True, exist_ok=True)
    ws, home = folder / "workspace", folder / "home"
    home.mkdir()
    env = child_env(home)
    nw = load(TEMPLATE / "new_workspace.py", "new_workspace_for_check")
    manifest = json.loads((TEMPLATE / "manifest.json").read_text(encoding="utf-8"))
    copies = set(manifest["copies"]["files"])
    stubs = {dest: f"{TEMPLATE_REL}/{src}" for dest, src in manifest["stubs"]["files"].items()}
    ex = None
    if args.example is not None:
        ex = nw.read_example(manifest)
        copies |= set(ex.copies)
        stubs.update({dest: f"{TEMPLATE_REL}/{src}" for dest, src in ex.editions.items()})
    pg = load(ROOT / HUB / "research-project-manager/scripts/project_git.py", "project_git_for_check_reads")

    # build: the result contract
    extra = ["--example", args.example] if ex is not None else []
    done = run([str(TEMPLATE / "new_workspace.py"), str(ws), *extra, "--json"], folder, env, direct=True)
    try:
        events = [json.loads(line) for line in done.stdout.splitlines()]
    except ValueError:
        events = []
    steps = [e.get("step") for e in events if e.get("event") == "step"]
    ends = [e for e in events if e.get("event") in ("done", "failed")]
    documented = list(nw.EXAMPLE_STEPS if ex is not None else nw.STEPS)
    problems = []
    if done.returncode != 0:
        problems.append(tail(done))
    if not events or len(events) != len(done.stdout.splitlines()):
        problems.append("a line of output is not one JSON object")
    if steps != documented:
        problems.append(f"steps {steps}, documented {documented}")
    if [e["event"] for e in ends] != ["done"] or (events and events[-1] is not ends[-1]):
        problems.append(f"result events {[e.get('event') for e in ends]}, not exactly one done, last")
    computed = None
    if ex is not None and not problems:  # the commit, computed here from the example's files as they are on disk
        place = ws.joinpath(*ex.path.split("/"))
        computed, why = nw.work_tree_commit(place, ex)
        said = (ends[-1].get("example") or {}).get("commit")
        if why or computed != ex.commit or said != computed:
            problems.append(f"the example's files give commit {computed} ({why or 'read'}), the event says {said}, the manifest pins {ex.commit}")
    report.check("build", problems, str(ws) + (f"; the example's files give commit {computed[:12]}" if computed else ""))
    if problems:
        return 1

    if ex is not None:  # the bundle-building command, into this folder: its bytes give the same commit
        report.at = "bundle"
        out = folder / "bundle" / f"{ex.name}.bundle"
        out.parent.mkdir()
        made = run([str(TEMPLATE / "new_workspace.py"), "--build-example-bundle", str(out), "--json"], folder, env, direct=True)
        problems = [] if made.returncode == 0 else [tail(made)]
        tree = from_bundle = None
        try:
            data = out.read_bytes()
            files = dict(nw.example_files(nw.read_bundle(data, ex), ex))
            tree, from_bundle, _ = nw.objects_for(files, ex)
        except (OSError, nw.Refused) as exc:
            problems.append(f"the bundle: {getattr(exc, 'reason', exc)} {getattr(exc, 'detail', '')}")
        if from_bundle is not None and from_bundle != computed:
            problems.append(f"the bundle's files give commit {from_bundle}, the workspace's {computed}")
        if out.is_file():  # Git as a second judge, reading the pack itself, whatever the first found
            try:
                problems += bundle_judge(pg, out, folder / "bundle-clone", computed, tree)
            except LookupError as why:  # no Git by the rule for its fsck or rev-parse, after the clone: a failure
                problems.append(str(why))
        report.check("bundle", problems, f"{out.stat().st_size if out.is_file() else 0} bytes; its files give commit "
                     f"{(from_bundle or '')[:12]}; a guarded clone of it passes git fsck --strict --full")

    report.check("markers", [m for m in MARKERS if not (ws / m).is_file()])

    # tree: before any program writes into the workspace
    report.at = "tree"
    copied_links = set(ends[-1].get("copied", []))
    want: Dict[str, str] = {rel: "file" for rel in [*copies, *stubs, *manifest["generated"]["files"]]}
    want.update({".git/HEAD": "file", ".git/config": "file"})
    for link, target in manifest["links"]["files"].items():
        if link in copied_links:
            base = os.path.normpath(os.path.join(os.path.dirname(link), target)).replace(os.sep, "/")
            want.update({link + rel[len(base):]: "file" for rel in copies if rel.startswith(base + "/")})
        else:
            want[link] = "link"
    listing: Dict[str, Tuple[str, str]] = {}
    problems = []
    if ex is not None:
        try:
            listing = example_listing(pg, ws, ex)
        except LookupError as why:
            problems.append(f"the example's files cannot be listed: {why}")
        want.update({f"{ex.path}/{rel}": "file" for rel in listing})
    in_example_git = (lambda rel: ex is not None and (rel + "/").startswith(f"{ex.path}/.git/"))
    got = {rel: kind for rel, kind in workspace_entries(ws).items() if not in_example_git(rel)}
    want_folders = {"/".join(rel.split("/")[:i]) for rel in want for i in range(1, rel.count("/") + 1)}
    want_folders |= {".git", ".git/objects", ".git/objects/info", ".git/objects/pack", ".git/refs", ".git/refs/heads",
                     ".git/refs/tags"}
    got_folders = {rel for rel in workspace_folders(ws) if not in_example_git(rel)}
    problems += ([f"unnamed {rel}" for rel in sorted(set(got) - set(want))]
                 + [f"missing {rel}" for rel in sorted(set(want) - set(got))]
                 + [f"{rel} is a {got[rel]}, not a {want[rel]}" for rel in sorted(set(got) & set(want)) if got[rel] != want[rel]]
                 + [f"unnamed folder {rel}" for rel in sorted(got_folders - want_folders)]
                 + [f"missing folder {rel}" for rel in sorted(want_folders - got_folders)])
    sources = {rel: rel for rel in copies} | stubs
    if ex is not None:  # the example's copies have their sources in the template folder, not at their own paths
        sources.update({dest: f"{TEMPLATE_REL}/{src}" for dest, src in ex.copies.items()})
    for link, target in manifest["links"]["files"].items():
        if link in copied_links:
            base = os.path.normpath(os.path.join(os.path.dirname(link), target)).replace(os.sep, "/")
            sources.update({link + rel[len(base):]: rel for rel in copies if rel.startswith(base + "/")})
        elif got.get(link) == "link" and os.readlink(ws / link) != target:
            problems.append(f"{link} links to {os.readlink(ws / link)}, not {target}")
    for rel, src in sorted(sources.items()):
        if got.get(rel) == "file" and (ws / rel).read_bytes() != (ROOT / src).read_bytes():
            problems.append(f"{rel} differs from its source {src}")
        if got.get(rel) == "file" and bool((ws / rel).stat().st_mode & 0o100) != bool((ROOT / src).stat().st_mode & 0o100):
            problems.append(f"{rel}'s executable bit differs from its source {src}'s")
    for rel, (mode, oid) in sorted(listing.items()):
        path = ws / ex.path / rel
        if got.get(f"{ex.path}/{rel}") == "file":
            if mode != "100644" or blob_id(path.read_bytes()) != oid:
                problems.append(f"{ex.path}/{rel} is not the blob {oid} of mode 100644 its commit lists ({mode})")
            if path.stat().st_mode & 0o100:
                problems.append(f"{ex.path}/{rel} is executable")
    viz = load(ROOT / HUB / "paper-wiki-manager/scripts/generate_viz.py", "generate_viz_for_check")
    reference = folder / "viz-reference.html"
    viz.generate_visualization(TEMPLATE / "stubs" / "paper-wiki", reference, bundle_name=nw.BUNDLE_NAME)
    if got.get("paper-wiki/viz.html") == "file" and (ws / "paper-wiki/viz.html").read_bytes() != reference.read_bytes():
        problems.append("paper-wiki/viz.html differs from a fresh render of the template's wiki stubs")
    report.check("tree", problems, f"{len(got)} files and links as the manifest names them, with their sources' bytes")

    # git-clean: what a clean guarded init writes, and nothing else
    pg_check = load(ROOT / HUB / "research-project-manager/scripts/project_git.py", "project_git_for_clean_check")
    problem = pg_check.clean_init_problem_at(ws / ".git")
    report.check("git-clean", [problem] if problem else [], "the .git of a clean init, no commit")

    # example-git: the example's .git by the allowlist, every object read and hashed again and the reachable set
    # found from them, with no state of the build's; its files by the pinned commit; then a real Git as a judge
    if ex is not None:
        report.at = "example-git"
        place = ws.joinpath(*ex.path.split("/"))
        config = (place / ".git" / "config").read_bytes() if (place / ".git" / "config").is_file() else b""
        problems = [f"config: {pg_check._config_problem(config)}"] if pg_check._config_problem(config) else []
        problem = nw.git_dir_problem(place, ex) or nw.work_tree_problem(place, ex)
        problems += [problem] if problem else []
        loose = [p for p in (place / ".git" / "objects").glob("??/*") if p.is_file()]
        try:
            fsck = guarded_git(pg, place, ["fsck", "--strict", "--full", "--no-progress"])
            if fsck.returncode != 0:
                problems.append(f"git fsck --strict --full exit {fsck.returncode}: {fsck.stderr.decode(errors='replace')[-300:]}")
            counted = dict(line.split(": ", 1) for line in guarded_git(pg, place, ["count-objects", "-v"]).stdout.decode().splitlines())
            if counted.get("count") != str(len(loose)) or counted.get("in-pack") != "0":
                problems.append(f"git count-objects: {counted}, {len(loose)} object files")
            tree = guarded_git(pg, place, ["rev-parse", "HEAD^{tree}"]).stdout.decode().strip()
            if os.path.lexists(ROOT / ".git"):
                source = guarded_git(pg, ROOT, ["rev-parse", f"HEAD:{ex.source}"]).stdout.decode().strip()
                if tree != source:
                    problems.append(f"the example's tree is {tree}, the source's HEAD:{ex.source} is {source}")
        except (LookupError, ValueError) as why:
            problems.append(str(why))
        report.check("example-git", problems, f"one commit, {ex.commit[:12]}, {len(loose)} objects, its {len(listing)} files, "
                     "and nothing else; git fsck --strict --full passes")

    # own-content: before any program writes into the workspace
    report.at = "own-content"
    exception = {f"{ex.path}/{rel}" for rel in listing} if ex is not None else set()
    try:
        theirs = tracked_outside_template()
    except NotACheckout as why:  # the one reason this check is skipped
        report.line("SKIP", "own-content", str(why))
    except LookupError as why:  # no Git by the rule (its reason named) or ls-files failing: a failure, never a skip
        report.check("own-content", [str(why)])
    else:
        clashes = []
        for rel, path in sorted(workspace_files(ws).items()):
            data = path.read_bytes()
            if rel not in copies and rel not in exception and data.strip() and blob_id(data) in theirs:
                clashes.append(f"{rel} has the content of {theirs[blob_id(data)]}")
        named = f"; named exception: the example's {len(exception)} files and its idea's copy" if ex is not None else ""
        report.check("own-content", clashes, f"{len(workspace_files(ws)) - len(copies)} files other than copies checked{named}")

    # stub-links and copy-links
    def holds(rel: str) -> bool:
        return os.path.lexists(ws / rel) and (ws / rel).exists()  # through the skill links too

    stub_problems, copy_counts = [], {}
    for rel in sorted([*stubs, *(ex.copies if ex is not None else [])]):
        if rel.endswith(".md"):
            stub_problems += [f"{rel} -> {t}" for t in dangling(rel, (ws / rel).read_text(encoding="utf-8"), holds)]
    for rel in sorted(copies - set(ex.copies if ex is not None else [])):
        if rel.endswith(".md"):
            missing = dangling(rel, (ws / rel).read_text(encoding="utf-8"), holds)
            if missing:
                copy_counts[rel] = missing
    report.check("stub-links", stub_problems)
    report.line("REPORT", "copy-links", ", ".join(f"{rel} ({len(t)})" for rel, t in copy_counts.items()) or "none")

    # git-state: the harness's own read, no agent and no turn
    report.at = "git-state"
    probe = ("import json, os, sys; sys.path.insert(0, 'os-harness'); import git_state; "
             "print(json.dumps([git_state.read_git(os.path.abspath(f)) for f in sys.argv[1:]]))")
    folders = ["."] + ([ex.path] if ex is not None else [])
    state_run = run(["-c", probe, *folders], ws, env)
    try:
        values = json.loads(state_run.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        values = [{}] * len(folders)
    problems = [] if state_run.returncode == 0 else [tail(state_run)]
    value = values[0]
    if value.get("reason") or value.get("head", "absent") is not None or value.get("branch") != "main":
        problems.append(f"read_git gave {json.dumps({k: value.get(k) for k in ('reason', 'head', 'branch')})}")
    if ex is not None:
        value = values[1] if len(values) > 1 else {}
        if (value.get("head"), value.get("branch"), value.get("changed"), value.get("untracked")) != (ex.commit, "main", [], []):
            problems.append(f"the example: read_git gave {json.dumps(value)[:300]}")
    report.check("git-state", problems, "a repository on main, no commit yet" +
                 (f"; the example on main at {ex.commit[:12]}, nothing changed" if ex is not None else ""))

    if ex is not None:  # ignored: the workspace's repository does not see the example's own repository
        report.at = "ignored"
        try:  # check-ignore refuses --literal-pathspecs, one of the guard arguments; ls-files lists an ignored folder
            seen = guarded_git(pg, ws, ["ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory", "--",
                                        ex.path])
            problems = [] if seen.returncode == 0 and seen.stdout == f"{ex.path}/\0".encode() else [
                f"git ls-files --ignored exit {seen.returncode}: {seen.stdout[:200]!r} {seen.stderr.decode(errors='replace')[:200]}"]
        except LookupError as why:
            problems = [str(why)]
        report.check("ignored", problems, f"{ex.path}/ by the workspace's .gitignore")

    # the workspace's own programs, each reading Git where they do
    for name, command in (
        ("generator", ["os-ui/generator/generate.py"]),
        ("validate", [f"{HUB}/research-project-manager/scripts/manage_research_project.py", "validate",
                      *(["--json"] if ex is not None else [])]),
        ("paper-wiki", [f"{HUB}/paper-wiki-manager/scripts/validate_paper_wiki.py", "paper-wiki"]),
    ):
        report.at = name
        done = run(command, ws, env)
        problems = [] if done.returncode == 0 else [tail(done)]
        if ex is not None and name == "generator" and not problems:
            try:
                written = json.loads((ws / "os-ui/frontend/public/state.json").read_text(encoding="utf-8"))
                listed = [p.get("name") for p in written.get("projects", [])]
                loose = [p.get("name") for p in written.get("unregistered_projects", [])]
            except (OSError, ValueError) as exc:
                listed, loose = [], [str(exc)]
            if ex.name not in listed or ex.name in loose:
                problems.append(f"state.json projects {listed}, unregistered {loose}")
        if ex is not None and name == "validate" and not problems:
            try:
                found = [f for f in json.loads(done.stdout).get("findings", []) if f.get("scope") == ex.name]
            except (ValueError, AttributeError):
                found = ["validate --json printed no findings list"]
            problems += [json.dumps(f)[:200] for f in found]
        report.check(name, problems)

    if ex is not None:  # adopt: the real adopt, on a copy with the base stubs back, writes the editions' bytes
        report.at = "adopt"
        copy = folder / "adopt-copy"
        shutil.copytree(ws, copy, symlinks=True)
        adopted = [dest for dest in ex.editions if dest != "ideas/index.md"]  # the idea's bullet is not adopt's
        for dest in adopted:
            (copy / dest).unlink()
            shutil.copyfile(TEMPLATE / manifest["stubs"]["files"][dest], copy / dest)
        done = run([f"{HUB}/research-project-manager/scripts/manage_research_project.py", "--repo", str(copy), "adopt", ex.name],
                   copy, env)
        problems = [] if done.returncode == 0 else [tail(done)]
        for dest in adopted:
            if (copy / dest).read_bytes() != (TEMPLATE / ex.editions[dest]).read_bytes():
                problems.append(f"adopt wrote {dest} other than its edition {ex.editions[dest]}")
        report.check("adopt", problems, f"{', '.join(adopted)}: byte for byte the editions")

    report.at = "skills"
    done = run([f"{HUB}/research-skill-installer/scripts/install_research_skill.py", "status", "--json"], ws, env)
    problems = [] if done.returncode == 0 else [tail(done)]
    try:
        rows = {row["name"]: row for row in json.loads(done.stdout)}
    except (ValueError, KeyError, TypeError):
        rows = {}
        problems.append("status --json is not a list of skills")
    for skill in FIVE:
        installs = {i.get("target"): i.get("ok") for i in rows.get(skill, {}).get("installs", [])}
        if installs.get("repo-claude") is not True or installs.get("repo-codex") is not True:
            problems.append(f"{skill}: {installs or 'not installed'}")
    report.check("skills", problems, "the five in .claude/skills and .agents/skills")

    report.at = "read-only"
    problems = []
    for command in (
        ["os-harness/harness.py", "sessions", "--json"],
        [f"{HUB}/research-skill-installer/scripts/install_research_skill.py", "list"],
        [f"{HUB}/research-project-manager/scripts/manage_research_project.py", "status", "--json"],
        [f"{HUB}/paper-search/scripts/paper_search.py", "sources", "--json"],
    ):
        done = run(command, ws, env)
        if done.returncode != 0:
            problems.append(f"{' '.join(command[:2])}: {tail(done)}")
    report.check("read-only", problems, "harness, installer, project manager, paper-search")

    # refresh: on a copy of the workspace, a changed copy and a deleted one restored, and nothing else touched
    report.at = "refresh"
    copy = folder / "refresh-copy"
    shutil.copytree(ws, copy, symlinks=True)
    named = manifest["copies"]["files"]
    changed, deleted = "os-harness/core.py", "os-harness/git_state.py"  # two copies, neither a marker
    (copy / changed).write_bytes(b"changed by the check\n")
    (copy / deleted).unlink()
    with open(copy / "AGENTS.md", "ab") as handle:  # a stub the person edited
        handle.write(b"a line of the check's own\n")
    (copy / "refresh-check.md").write_bytes(b"a file the manifest does not name\n")
    before = snapshot(copy)
    problems = []
    rounds = ((1, [("changed", changed), ("created", deleted)], ["done", 1, 1, len(named) - 2]), (2, [], ["done", 0, 0, len(named)]))
    for round_, want, ends in rounds:
        done = run([str(TEMPLATE / "new_workspace.py"), "--refresh", str(copy), "--json"], folder, env, direct=True)
        try:
            events = [json.loads(line) for line in done.stdout.splitlines()]
        except ValueError:
            events = []
        if done.returncode != 0 or not events:
            problems.append(f"refresh {round_}: {tail(done)}")
            break
        wrote = [(e.get("event"), e.get("path")) for e in events if e.get("event") in ("changed", "created")]
        counts = [events[-1].get(k) for k in ("event", "changed", "created", "unchanged")]
        if wrote != want or counts != ends:
            problems.append(f"refresh {round_} wrote {wrote} and ended {counts}")
        if round_ == 1:
            for rel in (changed, deleted):
                if (copy / rel).read_bytes() != (ROOT / rel).read_bytes() or \
                        bool((copy / rel).stat().st_mode & 0o100) != bool((ROOT / rel).stat().st_mode & 0o100):
                    problems.append(f"refresh did not restore {rel} to its source's bytes and executable bit")
            after = snapshot(copy)
            moved = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k)
                           and k not in (changed, deleted, os.path.dirname(changed)))
            problems += [f"refresh changed {rel}" for rel in moved]
        elif snapshot(copy) != after:
            problems.append("a second refresh changed the workspace")
    report.check("refresh", problems, f"in {copy.name}: {changed} and {deleted} restored, {len(named) - 2} copies unchanged "
                 "and unwritten, the stub, the added file, and every .git untouched; a second refresh writes nothing")

    print("check: " + ("passed" if not report.failed else f"FAILED ({report.failed})"), flush=True)
    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
