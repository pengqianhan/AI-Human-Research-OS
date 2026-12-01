#!/usr/bin/env python3
"""Build a new workspace into a folder and check that it works: the template's check, as CI runs it.

    uv run --no-project --python 3.12 -- python os-ui/workspace-template/check_workspace.py <folder>

<folder> must be absent or empty. The check writes only inside it: the workspace at <folder>/workspace,
built by this source's new_workspace.py, started isolated and without bytecode (python -I -B) as
documented, and a throwaway HOME at <folder>/home. Every Python it starts carries -I -B (a script through
a small runner that puts the script's own folder on sys.path, as a plain start would) and runs as this Python, in the workspace, with that HOME (and USERPROFILE), with CODEX_HOME,
CLAUDE_CONFIG_DIR, and OS_HARNESS_SESSIONS unset, and with bytecode off. None of them uses the network.

The checks, each printed as OK, FAIL, REPORT (never fails), or SKIP with its reason:
  build          new_workspace.py --json exits 0; its steps are the documented ones in order; one done, no failed
  markers        the client's three markers (AGENTS.md, os-harness/harness.py, os-ui/generator/generate.py)
  tree           right after the build, before any program runs on it: the workspace's files, links, and
                 folders are exactly the manifest's (with the links' copies where a link was copied) plus
                 .git's clean-init files and folders, so anything the manifest does not name fails; each copy
                 and each stub has its source's bytes and executable bit, each link its target, and viz.html
                 the bytes generate_visualization writes for the template's wiki stubs
  git-clean      the finished .git is what project_git's clean-init check accepts
  own-content    where the source is a Git checkout: no non-empty file of the workspace other than a copy
                 has the content of a file the source tracks outside this template folder
  stub-links     the stubs, AGENTS.md included, have no relative link the workspace lacks
  copy-links     the copies' relative links the workspace lacks (REPORT)
  git-state      the workspace's own os-harness/git_state.py reads it as a repository on main, no commit yet
  generator      os-ui/generator/generate.py exits 0
  validate       research-project-manager validate exits 0
  paper-wiki     the paper-wiki validation passes, as verify.sh runs it
  skills         the installer's read-only status shows the five skills installed in both agents' folders
  read-only      harness sessions, installer list, project manager status, paper-search sources: each exits 0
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
import subprocess  # noqa: E402
import types  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Dict, List, Optional  # noqa: E402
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


def tail(done: subprocess.CompletedProcess) -> str:
    text = " ".join((done.stdout + done.stderr).split())
    return f"exit {done.returncode}: {text[-600:]}"


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def tracked_outside_template() -> Optional[Dict[str, str]]:
    """Blob id -> path of each file the source's Git tracks outside this template folder, read-only, by
    research-project-manager's rule for which Git; None (with the reason printed by the caller) otherwise."""
    if not os.path.lexists(ROOT / ".git"):
        raise LookupError("the source is not a Git checkout")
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
    parser = argparse.ArgumentParser(description="Build a new workspace into a folder and check that it works.")
    parser.add_argument("folder", help="absent or empty; the check writes only inside it")
    args = parser.parse_args(argv)
    folder = Path(os.path.abspath(args.folder))
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        parser.error(f"{folder} is not an empty folder")
    folder.mkdir(parents=True, exist_ok=True)
    ws, home = folder / "workspace", folder / "home"
    home.mkdir()
    env = child_env(home)
    report = Report()
    nw = load(TEMPLATE / "new_workspace.py", "new_workspace_for_check")
    manifest = json.loads((TEMPLATE / "manifest.json").read_text(encoding="utf-8"))
    copies = set(manifest["copies"]["files"])

    # build: the result contract
    done = run([str(TEMPLATE / "new_workspace.py"), str(ws), "--json"], folder, env, direct=True)
    try:
        events = [json.loads(line) for line in done.stdout.splitlines()]
    except ValueError:
        events = []
    steps = [e.get("step") for e in events if e.get("event") == "step"]
    ends = [e for e in events if e.get("event") in ("done", "failed")]
    problems = []
    if done.returncode != 0:
        problems.append(tail(done))
    if not events or len(events) != len(done.stdout.splitlines()):
        problems.append("a line of output is not one JSON object")
    if steps != list(nw.STEPS):
        problems.append(f"steps {steps}, documented {list(nw.STEPS)}")
    if [e["event"] for e in ends] != ["done"] or (events and events[-1] is not ends[-1]):
        problems.append(f"result events {[e.get('event') for e in ends]}, not exactly one done, last")
    report.check("build", problems, str(ws))
    if problems:
        return 1

    report.check("markers", [m for m in MARKERS if not (ws / m).is_file()])

    # tree: before any program writes into the workspace
    copied_links = set(ends[-1].get("copied", []))
    want: Dict[str, str] = {rel: "file" for rel in [*copies, *manifest["stubs"]["files"], *manifest["generated"]["files"]]}
    want.update({".git/HEAD": "file", ".git/config": "file"})
    for link, target in manifest["links"]["files"].items():
        if link in copied_links:
            base = os.path.normpath(os.path.join(os.path.dirname(link), target)).replace(os.sep, "/")
            want.update({link + rel[len(base):]: "file" for rel in copies if rel.startswith(base + "/")})
        else:
            want[link] = "link"
    got = workspace_entries(ws)
    want_folders = {"/".join(rel.split("/")[:i]) for rel in want for i in range(1, rel.count("/") + 1)}
    want_folders |= {".git", ".git/objects", ".git/objects/info", ".git/objects/pack", ".git/refs", ".git/refs/heads",
                     ".git/refs/tags"}
    got_folders = workspace_folders(ws)
    problems = ([f"unnamed {rel}" for rel in sorted(set(got) - set(want))]
                + [f"missing {rel}" for rel in sorted(set(want) - set(got))]
                + [f"{rel} is a {got[rel]}, not a {want[rel]}" for rel in sorted(set(got) & set(want)) if got[rel] != want[rel]]
                + [f"unnamed folder {rel}" for rel in sorted(got_folders - want_folders)]
                + [f"missing folder {rel}" for rel in sorted(want_folders - got_folders)])
    sources = {rel: rel for rel in copies} | {dest: f"{TEMPLATE_REL}/{src}" for dest, src in manifest["stubs"]["files"].items()}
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

    # own-content: before any program writes into the workspace
    try:
        theirs = tracked_outside_template()
    except LookupError as why:
        report.line("SKIP", "own-content", str(why))
    else:
        clashes = []
        for rel, path in sorted(workspace_files(ws).items()):
            data = path.read_bytes()
            if rel not in copies and data and blob_id(data) in theirs:
                clashes.append(f"{rel} has the content of {theirs[blob_id(data)]}")
        report.check("own-content", clashes, f"{len(workspace_files(ws)) - len(copies)} files other than copies checked")

    # stub-links and copy-links
    def holds(rel: str) -> bool:
        return os.path.lexists(ws / rel) and (ws / rel).exists()  # through the skill links too

    stub_problems, copy_counts = [], {}
    for rel in sorted(manifest["stubs"]["files"]):
        if rel.endswith(".md"):
            stub_problems += [f"{rel} -> {t}" for t in dangling(rel, (ws / rel).read_text(encoding="utf-8"), holds)]
    for rel in sorted(copies):
        if rel.endswith(".md"):
            missing = dangling(rel, (ws / rel).read_text(encoding="utf-8"), holds)
            if missing:
                copy_counts[rel] = missing
    report.check("stub-links", stub_problems)
    report.line("REPORT", "copy-links", ", ".join(f"{rel} ({len(t)})" for rel, t in copy_counts.items()) or "none")

    # git-state: the harness's own read, no agent and no turn
    probe = ("import json, sys; sys.path.insert(0, 'os-harness'); import git_state; "
             "print(json.dumps(git_state.read_git('.')))")
    state = run(["-c", probe], ws, env)
    try:
        value = json.loads(state.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        value = {}
    problems = [] if state.returncode == 0 else [tail(state)]
    if value.get("reason") or value.get("head", "absent") is not None or value.get("branch") != "main":
        problems.append(f"read_git gave {json.dumps({k: value.get(k) for k in ('reason', 'head', 'branch')})}")
    report.check("git-state", problems, "a repository on main, no commit yet")

    # the workspace's own programs, each reading Git where they do
    for name, command in (
        ("generator", ["os-ui/generator/generate.py"]),
        ("validate", [f"{HUB}/research-project-manager/scripts/manage_research_project.py", "validate"]),
        ("paper-wiki", [f"{HUB}/paper-wiki-manager/scripts/validate_paper_wiki.py", "paper-wiki"]),
    ):
        done = run(command, ws, env)
        report.check(name, [] if done.returncode == 0 else [tail(done)])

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

    print("check: " + ("passed" if not report.failed else f"FAILED ({report.failed})"), flush=True)
    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
