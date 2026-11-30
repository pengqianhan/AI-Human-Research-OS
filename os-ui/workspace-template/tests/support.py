"""Helpers shared by the template's tests. Standard library only.

Git is found only by research-project-manager's reviewed rule (scripts/project_git.py:
never the macOS /usr/bin/git shim, its environment, its guard arguments), loaded
from the source root without writing bytecode beside it, and run read-only.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent
ROOT = TEMPLATE.parent.parent  # the source root these tests check
TEMPLATE_REL = "os-ui/workspace-template"
SCRIPT_REL = f"{TEMPLATE_REL}/new_workspace.py"
KIT = ROOT / "os-build" / "import"
PROJECT_GIT = ROOT / "research-skills-hub/open-paper-skills/research-project-manager/scripts/project_git.py"
FIVE = ("paper-search", "paper-wiki-manager", "project-dispatch", "research-project-manager", "research-skill-installer")
IDEA = "ideas/nanochat-cpu-baseline.md"  # the example's idea file: absent from the import kit's default export


def manifest(template: Path = TEMPLATE) -> dict:
    return json.loads((template / "manifest.json").read_text(encoding="utf-8"))


def not_copied(m: dict) -> List[str]:
    return [rel for group in m["not_copied"]["groups"] for rel in group["files"]]


def load_module(path: Path, name: str):
    """Import a file by path, writing no __pycache__ beside it."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        sys.modules[name] = module
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def template_files(m: dict) -> List[str]:
    """The template's own files a source needs: the script, its manifest, every stub, and the example's stub editions."""
    return [SCRIPT_REL, f"{TEMPLATE_REL}/manifest.json", *(f"{TEMPLATE_REL}/{src}" for src in m["stubs"]["files"].values()),
            *(f"{TEMPLATE_REL}/{src}" for src in m["example"]["stubs"].values())]


def make_source(base: Path, extra: Tuple[str, ...] = ()) -> Path:
    """A plain-folder source under `base`: the manifest's copies and the template's files, copied from this
    checkout by the manifest's own list (no folder walk), plus `extra` files of this checkout."""
    m = manifest()
    src = base / "source"
    for rel in [*m["copies"]["files"], *template_files(m), *extra]:
        dest = src / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, dest)
    return src


def edit_manifest(src: Path, change) -> None:
    path = src / TEMPLATE_REL / "manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def run(src: Path, *args: str, env: Optional[Dict[str, str]] = None, timeout: float = 120) -> Tuple[int, List[dict], str]:
    """Run a source's new_workspace.py with --json: (exit code, events, stderr). Every stdout line must be JSON."""
    done = subprocess.run(
        [sys.executable, "-I", "-B", str(src / SCRIPT_REL), *args, "--json"],  # isolated, no bytecode, as documented
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, env=env,
    )
    events = [json.loads(line) for line in done.stdout.splitlines()]
    return done.returncode, events, done.stderr


def tree(root: Path) -> Dict[str, Tuple[str, object]]:
    """Every file and link under `root` by relative path: ("file", (bytes, executable)) or ("link", target).
    Links are never followed."""
    found: Dict[str, Tuple[str, object]] = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in list(dirnames):
            if os.path.islink(os.path.join(dirpath, name)):
                dirnames.remove(name)
                filenames.append(name)
        for name in filenames:
            path = Path(dirpath) / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                found[rel] = ("link", os.readlink(path))
            else:
                found[rel] = ("file", (path.read_bytes(), bool(path.stat().st_mode & 0o100)))
    return found


# --- Relative links in Markdown: check_workspace.py's, so the tests and the check agree ---

_CHECK = None


def _check():
    global _CHECK
    if _CHECK is None:
        _CHECK = load_module(TEMPLATE / "check_workspace.py", "check_workspace_for_tests")
    return _CHECK


def relative_links(text: str) -> List[str]:
    return _check().relative_links(text)


def workspace_paths(m: dict) -> set:
    """Every path a built workspace holds by the manifest, folders included, and the paths reached through
    each skill link."""
    files = set(m["copies"]["files"]) | set(m["stubs"]["files"]) | set(m["generated"]["files"])
    for link, target in m["links"]["files"].items():
        files.add(link)
        base = os.path.normpath(os.path.join(os.path.dirname(link), target)).replace(os.sep, "/")
        files |= {link + rel[len(base):] for rel in m["copies"]["files"] if rel.startswith(base + "/")}
    folders = {"/".join(p.split("/")[:i]) for p in files for i in range(1, p.count("/") + 1)}
    return files | folders


def dangling(rel: str, text: str, paths: set) -> List[str]:
    """The relative links of the Markdown file at workspace path `rel` that `paths` does not hold."""
    return _check().dangling(rel, text, lambda target: target in paths)


# --- A fake Git, for the failure cases ---------------------------------------------

FAKE_GIT = '''#!{python} -IB
import json, os, signal, sys, time
mode = os.environ.get("FAKE_GIT_MODE", "clean")
args = sys.argv[1:]
if os.environ.get("FAKE_GIT_LOG"):  # what this Git process itself sees: its folder, pid, mask, dispositions
    def name(handler):
        return handler.name if isinstance(handler, signal.Handlers) else getattr(handler, "__name__", str(handler))
    record = {{"cwd": os.getcwd(), "last": args[-1] if args else "", "pid": os.getpid(),
               "mask": sorted(int(s) for s in signal.pthread_sigmask(signal.SIG_BLOCK, [])),
               "dispositions": {{n: name(signal.getsignal(getattr(signal, n))) for n in ("SIGINT", "SIGTERM", "SIGHUP", "SIGQUIT")}}}}
    with open(os.environ["FAKE_GIT_LOG"], "a") as log:
        log.write(json.dumps(record) + "\\n")
if mode == "hang-version-at":  # the real Git, but --version sleeps when run in FAKE_GIT_AT
    if "--version" in args and os.path.realpath(os.getcwd()) == os.path.realpath(os.environ["FAKE_GIT_AT"]):
        time.sleep(60)
    os.execv(os.environ["FAKE_GIT_REAL"], [os.environ["FAKE_GIT_REAL"], *args])
if "--version" in args:
    print("git version 2.30.0" if mode == "old" else "git version 2.99.0")
    sys.exit(0)
if mode == "hang-reads" and "init" not in args:
    time.sleep(60)
if "init" not in args:
    sys.exit(2)
if mode == "fail":
    print("fatal: FAKE-GIT-FAILED", file=sys.stderr)
    sys.exit(1)
if mode == "hang":
    time.sleep(60)
if mode == "slow":
    time.sleep(float(os.environ.get("FAKE_GIT_SLEEP", "1")))
git_dir = next(a.split("=", 1)[1] for a in args if a.startswith("--git-dir="))
for sub in ("objects/info", "objects/pack", "refs/heads", "refs/tags"):
    os.makedirs(os.path.join(git_dir, sub))
with open(os.path.join(git_dir, "HEAD"), "w") as f:
    f.write("ref: refs/heads/main\\n")
with open(os.path.join(git_dir, "config"), "w") as f:
    f.write("[core]\\n\\trepositoryformatversion = 0\\n\\tfilemode = true\\n\\tbare = false\\n\\tlogallrefupdates = true\\n")
if mode == "hooks":
    os.makedirs(os.path.join(git_dir, "hooks"))
'''


def fake_git(folder: Path) -> Path:
    """A folder holding `git`, a stand-in that answers --version and writes a clean .git on init; the
    FAKE_GIT_MODE variable (which Git's environment keeps) makes it old, failing, hanging, slow (FAKE_GIT_SLEEP
    seconds), unclean, or hanging on every command but --version and init (hang-reads); hang-version-at runs the
    Git FAKE_GIT_REAL names, except that --version sleeps when its working folder is FAKE_GIT_AT; FAKE_GIT_LOG names
    a file it adds one JSON line to per run."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "git"
    path.write_text(FAKE_GIT.format(python=sys.executable))
    os.chmod(path, 0o755)
    return folder


def signal_state(module) -> tuple:
    """The signal mask and the stop handlers: what an in-process main() must leave as it found them."""
    import signal
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, []) if hasattr(signal, "pthread_sigmask") else None
    return mask, {sig: signal.getsignal(sig) for sig in module.STOP_SIGNALS}


def fake_log(path: Path) -> List[dict]:
    """The fake Git's own records, one per run."""
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def env_with(path_first: Optional[Path] = None, **extra: str) -> Dict[str, str]:
    env = dict(os.environ)
    if path_first is not None:
        env["PATH"] = str(path_first) + os.pathsep + env.get("PATH", "")
    env.update(extra)
    return env


def project_git():
    """project_git.py from this source, as new_workspace.py loads it (no bytecode written)."""
    return load_module(PROJECT_GIT, "project_git_for_template_checks")


# --- Git, read-only, by the reviewed rule ---------------------------------------

_LISTING: Optional[Dict[str, Tuple[str, str]]] = None


def tracked() -> Dict[str, Tuple[str, str]]:
    """Every path the source's Git index holds: path -> (mode, blob id). Skips the calling test, with the
    reason, where the source is not a Git checkout or no Git is found by the rule."""
    global _LISTING
    if _LISTING is not None:
        return _LISTING
    if not os.path.lexists(ROOT / ".git"):
        raise unittest.SkipTest("the source is not a Git checkout")
    if not PROJECT_GIT.is_file():
        raise unittest.SkipTest("the source has no project_git.py to find Git by")
    pg = load_module(PROJECT_GIT, "project_git_for_template_tests")
    command, reason = pg.locate(ROOT)
    if command is None:
        raise unittest.SkipTest(f"no Git by project_git's rule ({reason})")
    argv = [*command, *pg.guard_args(ROOT / ".git", ROOT), "ls-files", "-z", "--stage", "--", "."]
    done = subprocess.run(argv, cwd=ROOT, env=pg.git_env(), stdin=subprocess.DEVNULL, capture_output=True, timeout=pg.DEADLINE)
    if done.returncode != 0:
        raise AssertionError(f"git ls-files failed: {done.stderr.decode(errors='replace')[:400]}")
    listing: Dict[str, Tuple[str, str]] = {}
    for record in done.stdout.split(b"\0"):
        if record:
            meta, path = record.split(b"\t", 1)
            mode, oid, _stage = meta.decode().split()
            listing[path.decode("utf-8")] = (mode, oid)
    _LISTING = listing
    return listing


def blob_id(data: bytes) -> str:
    import hashlib

    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def kit_b_entries() -> List[dict]:
    """The class B entries of the import kit's manifest; skips where the kit is absent (it does not go to the
    product repository)."""
    path = KIT / "manifest.json"
    if not path.is_file():
        raise unittest.SkipTest("os-build/import/manifest.json is absent (the import kit stays in the workspace repository)")
    return [e for e in json.loads(path.read_text(encoding="utf-8"))["named"] if e["class"] == "B"]


def kit_matches(entry: dict, rel: str) -> bool:
    return rel == entry["path"] if "path" in entry else rel.startswith(entry["prefix"])
