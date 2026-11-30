# Workspace template

What a new workspace gets, and the command that makes one. The desktop app's
New workspace runs this command; a person can run the same command with no
app.

| File | What it is |
|---|---|
| [manifest.json](manifest.json) | Everything a new workspace gets: the copies (an explicit list of files), the files under the copied folders that are not copied and why, the stubs, the skill links, and the generated `paper-wiki/viz.html` |
| [stubs/](stubs/) | The new files a workspace starts with: `AGENTS.md`, `.gitignore` (kept as `stubs/gitignore`), and empty memory, ideas, inbox, paper wiki, and projects index |
| [new_workspace.py](new_workspace.py) | Builds a workspace from the manifest. Standard library only, Python 3.12 |
| [check_workspace.py](check_workspace.py) | Builds a workspace into a folder and checks that it works; CI runs it |
| [tests/](tests/) | Unit tests for the manifest, the stubs, the command, its Git, and the check |

## Make a workspace

From the repository root:

```bash
uv run --no-project --python 3.12 -- python os-ui/workspace-template/new_workspace.py <target> [--json]
```

- `<target>` may not exist yet. If it exists it must be an empty folder:
  hidden files count. Its parent must exist. The source itself, and any
  folder inside it, are refused.
- Everything is built in a new folder beside the target, named
  `.new-workspace-` plus random hex, and renamed onto the target at the end.
  Any failure removes that folder, so nothing is left at the target. The
  system's temporary folder is never used.
- The workspace holds exactly what the manifest names, and nothing else:
  - copies of the source's files, byte for byte, with their executable bit;
  - the stubs;
  - relative links in `.claude/skills/` and `.agents/skills/` to the five
    skills' copies;
  - `paper-wiki/viz.html`, rendered from the stub wiki by the workspace's own
    copy of `generate_viz.py`, run as the Python running the command.
- Where a link cannot be made, the skill's copies are written at the link's
  path instead, and the result names it. This happens, for example, on
  Windows without Developer Mode.
- Nothing is read from a folder walk. Untracked and ignored files in the
  source (session traces, `__pycache__/`, `.env`, a `.venv/`) never reach a
  workspace.

**Git.** The workspace is a Git repository with no commit: `git init` on
branch `main`, with an empty template. Nothing is added or committed, no
`git config` runs, and no name or email is written anywhere.

- Which Git is found, its environment, its deadline, the init's command line,
  and the check of what a clean init writes all come from
  `research-project-manager`'s `scripts/project_git.py`. The script loads
  it, unchanged, from the source's copy that the manifest names, and writes no
  bytecode beside it.
- The order:
  1. Git is found before anything is written, and finding it starts no Git
     process. With no Git by that rule the result is `no-git`, and nothing is
     written.
  2. `git --version` (the 2.45 floor) and the init then run, each with the build
     folder as its working folder. So `git-too-old`, `git-failed` and
     `git-timed-out` make one empty folder beside the target and remove it.
  3. The new `.git` is checked against what a clean init writes right after
     the init, and again just before the rename.

**The source root** is fixed by the script's own place: it is the folder
whose `os-ui/workspace-template/` holds `new_workspace.py`. In a checkout,
that is the repository root. The installer's folder keeps every path the
manifest names at the same relative path, this folder's script and manifest
included, so the same rule finds it there. A script whose folder is not
`os-ui/workspace-template/` refuses to run (`bad-source`, rule `layout`). No
option names another source.

## Result contract

The command prints one event per line, as JSON with `--json`. Without
`--json` it prints the same fields as plain tokens. It prints data, never a
sentence: the words a screen shows belong to the app.

| Event | Fields |
|---|---|
| `step` | `step`: one of `read-manifest`, `check-target`, `find-git`, `git-init`, `copy-files`, `write-stubs`, `make-links`, `render-viz`, `move-into-place`, in that order |
| `note` | `code` `inside-git-repository`, and `path`, the nearest folder above the target that holds a `.git` (found by looking, not by running Git). A note never stops the build |
| `done` | `target` (with its parent's real path), `linked` (the links made), `copied` (link paths written as copies instead), `notes` |
| `failed` | `reason`, one code from the table below, and that code's fields |

The exit status is 0 after `done` and 1 after `failed`. A usage error, such
as the `--example` option, which this stage does not accept, exits 2 with
argparse's own message.

| Reason | When | Fields |
|---|---|---|
| `bad-source` | The script is not in `os-ui/workspace-template/` (`layout`); `manifest.json` is missing, unreadable, or of another format (`manifest`); a checked source file cannot be read (`unreadable`); or the source's `project_git.py` does not load (`git-module`) | `rule`; for `unreadable`, `entry` and `os_reason`; for `git-module`, `entry` and `error` |
| `bad-manifest` | An entry the builder refuses. Nothing is written | `entry` and `rule`, one of the rules below |
| `no-parent` | The target's parent does not exist or is not a folder | |
| `target-inside-source` | The target is the source or lies inside it, compared by file identity, so a spelling in another case on a case-folding volume counts too | |
| `not-a-folder` | The target is a file or a link, or became one during the build | |
| `not-empty` | The target holds anything, hidden files counted. It is checked first, and the final rename fails if something arrived during the build | |
| `cannot-write` | The OS refused a write: making the build folder, a file, or a link's folder, or the rename | `os_reason`, the OS's message, and `errno`, its symbolic name |
| `no-git` | No Git by `project_git.py`'s rule: none in an absolute PATH entry, and on macOS none behind the `/usr/bin/git` shim (the Command Line Tools stub does not count). Nothing is written | |
| `git-too-old` | The Git found is older than the floor | `floor` |
| `git-failed` | `git --version` or the init failed. Git's stderr goes to stderr, for the log only | |
| `git-timed-out` | `git --version` or the init passed `project_git.py`'s deadline | |
| `git-not-clean` | The `.git` holds what a clean init does not write, right after the init or just before the rename. The finding goes to stderr | |
| `render-failed` | The renderer failed. Its output goes to stderr, for the log only | `path`, and `exit`, `timed_out`, or `os_reason` |
| `interrupted` | SIGINT or SIGTERM during the build. Once the rename has completed, the workspace is whole and the result is `done`; a second signal while the build folder is being removed is ignored | |
| `internal` | Any other fault. The traceback goes to stderr | `error`, the exception's type |

The `bad-manifest` rules:

- **The path itself:**
  - `not-a-path`: empty, a backslash, a NUL, or an empty or `.` component;
  - `absolute`;
  - `dotdot`: a `..` component;
  - `git-path`: a `.git` component, in any case.
- **The source file:**
  - `link`: the entry is itself a link;
  - `outside`: links followed, it lies outside the source root;
  - `missing`;
  - `not-a-file`.
- **The manifest's shape:**
  - `shape`: a section is missing or of the wrong type;
  - `no-renderer`: a generated file has no known renderer;
  - `renderer-not-copied`: its renderer is not a copy;
  - `git-module-not-copied`: `project_git.py` is not a copy;
  - `copied-and-not-copied`: a file is listed as both;
  - `not-in-this-stage`: the example is set.
- **The destinations:**
  - `duplicate`: a path written twice;
  - `file-and-folder`: a path written inside another written path, a link
    included;
  - `link-target`: a link that does not name a folder of copies inside the
    workspace.

## What is copied, and what is not

Every copy is a class B file of the import kit's
`os-build/import/manifest.json`, and every class B file that is not copied is
named under `not_copied` with its reason. The tests pin both directions while
that kit is present. Where the source is a Git checkout, the tests also pin
each copied folder: every file Git tracks there is either a copy or named
under `not_copied`. A file added to the harness, the generator, the project
template, or one of the five skills therefore fails the tests until it is
classed. The five skills are copied whole, their tests included. Two kinds of
file are left out:

- the tests of the harness and the generator, which are the product's own;
- `LICENSE`, an open question for the Human Owner.

The stubs are the source of truth for a workspace's shape. The import kit's
rehearsal stubs are a placeholder workspace with the example's row. A test
holds them to the same headings, tables, defaults, and links while the kit is
present. Each stub also differs from every file the source tracks outside
this folder.

## Check a workspace

```bash
uv run --no-project --python 3.12 -- python os-ui/workspace-template/check_workspace.py <folder>
```

- `<folder>` must be absent or empty. The check builds a workspace at
  `<folder>/workspace` with this source's `new_workspace.py`, then checks it,
  and writes only inside `<folder>`.
- Every program it starts runs as the same Python, in the workspace, with a
  throwaway `HOME` (and `USERPROFILE`) at `<folder>/home`. `CODEX_HOME`,
  `CLAUDE_CONFIG_DIR` and `OS_HARNESS_SESSIONS` are unset, and nothing uses
  the network.
- Each check prints `OK`, `FAIL`, `SKIP` with its reason, or `REPORT`, which
  never fails. The exit status is 0 when nothing failed.

The checks:

1. The build. The command exits 0, and its steps are the documented ones, in
   order. Exactly one `done` is printed, and no `failed`.
2. The client's three markers are there.
3. Nothing of the source came along. This runs where the source is a Git
   checkout. No non-empty file other than a copy may have the content of a
   file the source tracks outside this folder. This folder's stubs are the
   workspace's by design, so they are not compared with themselves.
4. The stubs, `AGENTS.md` included, have no relative link the workspace
   lacks. The copies' links that lead nowhere are reported, without failing.
5. The workspace's own `os-harness/git_state.py` reads it as a repository on
   `main` with no commit yet.
6. On the workspace, which is now a Git repository, each of these exits 0:
   - the generator;
   - `research-project-manager validate`;
   - the paper-wiki validation, as `verify.sh` runs it.
7. The installer's read-only `status` shows the five skills installed in
   `.claude/skills/` and in `.agents/skills/`.
8. A read-only command of each script the app or an agent starts exits 0:
   - the harness's `sessions`;
   - the installer's `list`;
   - the project manager's `status`;
   - paper-search's `sources`.

## Tests

```bash
uv run --no-project --python 3.12 -- python -m unittest discover -s os-ui/workspace-template/tests
```

The tests build workspaces in temporary folders, each from a plain-folder copy
of the source. Git is found by `research-project-manager`'s rule in
`scripts/project_git.py`, which never runs the macOS `/usr/bin/git` shim.

- Each build makes its workspace's repository in the test's temporary
  folder.
- The Git failures use a fake Git placed first on PATH.
- Git also lists what the source tracks, read-only.
- No test writes a name or an email into any config.
- Skips, each with its reason:
  - the tests that read the source's Git, where the source is not a Git
    checkout or no Git is found;
  - the tests against the kit, where `os-build/import/` is absent;
  - the case-folding test, on a volume that tells names apart by case.

A build needs Git, so without one the build tests fail with `no-git`.

## Limits

- The builder depends on `research-project-manager`'s `scripts/project_git.py`
  as it is, private names included, and `tests/test_git.py` pins every name it
  uses, so that a change there fails that test first.
- The init is not protected against a sandboxed agent of another workspace
  that can write the target's parent: for example, a temporary folder, or a
  folder inside another workspace's project. Such an agent can change the
  build folder, its `.git` included, during the build, and the workspace
  after it.
- The command builds no example project, and has no `--refresh`. Both come in
  later stages of PR 6.
- On Windows, a rename cannot replace a folder. An existing empty target is
  therefore removed just before the rename and made again if the rename
  fails, which is not one atomic step. Neither that nor the link fallback has
  run on Windows.
- Another process of the same user that can write the target's parent can
  change the build folder while it is built. The folder is private to its
  owner (mode 0700) until the rename.
- A process killed outright (SIGKILL, or ended by the system on Windows)
  removes nothing: its build folder stays beside the target, never at it.
