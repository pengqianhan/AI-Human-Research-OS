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
| [tests/](tests/) | Unit tests for the manifest, the stubs, the command, its Git, its renderer, and the check |

## Make a workspace

From the repository root:

```bash
uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/new_workspace.py <target> [--json]
```

- **Start it isolated and without bytecode.** Use `python -I -B`.
  - `-I` keeps any `PYTHON*` variable, the user site folder and the script's
    folder away from the code the command runs in its own process.
  - `-B` writes no bytecode. `-I` ignores `PYTHONDONTWRITEBYTECODE`, so it is
    needed as well.
  - The script also turns bytecode writing off as its first statement. Python
    itself starts before that statement.
  - The start is the caller's: the command does not refuse a start without
    `-I -B`. The app must pass both too (a note for PR 8).
- `<target>` may not exist yet. If it exists it must be an empty folder:
  hidden files count. Its parent must exist. The source itself, and any
  folder inside it, are refused.
- Everything is built in a new folder beside the target, named
  `.new-workspace-` plus random hex, and renamed onto the target at the end.
  The command removes that folder, so nothing is left at the target, after:
  - any failure it sees;
  - SIGINT, SIGTERM, SIGHUP or SIGQUIT, even sent back to back, and even
    when the command was started with them blocked.

  If the removal fails, the `failed` event names the folder (`left`). The
  system's temporary folder is never used. What leaves the folder is under
  Limits.
- **What the command writes** is what the manifest names, and nothing else.
  What is in the folder after the rename is not guarded (Limits).
  - copies of the source's files, byte for byte, with their executable bit;
  - the stubs;
  - relative links in `.claude/skills/` and `.agents/skills/` to the five
    skills' copies;
  - `paper-wiki/viz.html`, rendered from the stub wiki in the command's own
    process (below).
- **The command's own code starts no program from the build folder and no
  child Python, and reads nothing from the build folder except its own
  state.** That state is the stat of the folder itself, when it is made,
  renamed or removed, and the clean-init check of its `.git`, which follows
  no link.
  - Git is the only program the command starts, and `git init` is its one
    run in the build folder. What Git itself reads there, and can be made
    to start, is in Limits. On macOS, when PATH's first
    `git` is the `/usr/bin/git` shim, `project_git.py` also runs
    `/usr/bin/xcode-select -p` to find the developer folder's Git.
  - Two files of the source run in the command's own process:
    `research-project-manager`'s `scripts/project_git.py` and
    `paper-wiki-manager`'s `scripts/generate_viz.py`.
  - Each is read once, then compiled and executed, never through an import
    loader, so no bytecode is read or written. Each one's copy in the
    workspace is written from those same bytes.
  - `viz.html` is rendered by `generate_viz.py`'s functions, chained as its
    `generate_visualization` chains them. The input is the template's own
    wiki stubs in the source, `stubs/paper-wiki/`, never the build folder.
- **How the render's input is held to the manifest.** Before the render:
  - each stub written under `paper-wiki/` must have its source at the same
    path under `stubs/`;
  - `stubs/paper-wiki/` must hold exactly those files, and each must be a
    regular file with the bytes copied into the workspace.

  So a stray file, a link or a FIFO there is refused (`render-input`). That
  includes a macOS `.DS_Store`.
- **What is protected when a file is written.** Each file is created
  exclusively, and never through a link at its own name. A folder on the
  way is not guarded. That matters only in the case under Limits.
- **What is protected when a source file is read.** It is opened without
  blocking and without following a link at its own name, then confirmed to
  be a regular file. So a FIFO swapped in after the checks is refused,
  never waited on.
- **Links.** Where the OS says that links cannot be made here, the skill's
  copies are written at the link's path instead, and the result names it.
  That means no privilege, as on Windows without Developer Mode, or a file
  system without links. Any other error making a link is `cannot-write`,
  "exists" and "no such" among them.
- **The copies are an explicit list, never a folder walk.** So an untracked
  or ignored file in a copied folder is not copied, such as a session trace,
  `__pycache__/`, `.env` or a `.venv/`. That does not cover two things:
  - the list itself is held to what Git tracks only by the tests;
  - each copy is the working tree's bytes, an uncommitted edit included
    (Limits).

**Git.** The workspace is a Git repository with no commit: `git init` on
branch `main`, with an empty template. Nothing is added or committed, no
`git config` runs, and no name or email is written anywhere.

- Which Git is found, its environment, its deadline, the init's command line,
  and the check of what a clean init writes all come from `project_git.py`,
  executed as above.
- The order:
  1. Git is found before anything is written, and finding it starts no Git
     process. With no Git by that rule the result is `no-git`, and nothing is
     written.
  2. `git --version` (the 2.45 floor) and the init then run, each with the build
     folder as its working folder. So `git-too-old`, `git-failed` and
     `git-timed-out` make one empty folder beside the target and remove it.
  3. **A stop during a Git run waits for the run.** That covers the lookup's
     `xcode-select`, `--version` and the init. The stop is recorded, the run
     returns within `project_git.py`'s deadline (10 seconds), and then the
     stop takes effect. So `interrupted` can lag a Git run by up to that
     deadline, and a stop never leaves Git running. A caller that follows a
     stop with SIGKILL must first wait that deadline and a moment more: Git
     runs in its own session, so a SIGKILL sent sooner, while Git hangs, ends
     the command and leaves both that Git and the build folder. Git
     inherits no blocked or ignored signal: the command swaps its handlers
     for the run instead of blocking signals, and it installs its own handler
     over a stop the caller had set to be ignored (as `nohup` does for
     SIGHUP), so such a stop ends the build too.
  4. The new `.git` is checked against what a clean init writes right after
     the init, and again just before the rename.

**The source root** is fixed by the script's own place: it is the folder
whose `os-ui/workspace-template/` holds `new_workspace.py`. In a checkout,
that is the repository root. The installer's folder keeps every path the
manifest names at the same relative path, this folder's script and manifest
included, so the same rule finds it there. A script whose folder is not
`os-ui/workspace-template/` refuses to run (`bad-source`, rule `layout`). No
option names another source.

## Result contract

The command prints one event per line, as data, never a sentence: the words
a screen shows belong to the app.

- With `--json`, each event is one JSON object, in ASCII, with every control
  character escaped.
- Without `--json`, each event prints the same fields as `key=value` tokens.
  Every character that is not printable is escaped, and so is the backslash.
  That covers a newline, a carriage return, a line separator and any other
  control character. So no value can start a second line.

| Event | Fields |
|---|---|
| `step` | `step`: one of `read-manifest`, `check-target`, `find-git`, `git-init`, `copy-files`, `write-stubs`, `make-links`, `render-viz`, `move-into-place`, in that order |
| `note` | `code` `inside-git-repository`, and `path`, the nearest folder above the target that holds a `.git` (found by looking, not by running Git). A note never stops the build |
| `done` | `target` (with its parent's real path), `linked` (the links made), `copied` (link paths written as copies instead), `notes` |
| `failed` | `reason`, one code from the table below, and that code's fields. Also `left`, the build folder's path, when its removal failed; a line saying so goes to stderr too |

**The exit status agrees with the last event:** 0 after `done`, 1 after
`failed`.
- Once the build has ended, the stop signals are blocked and what is pending
  is dropped. As a script, they stay blocked until the process exits. So a
  stop sent after the last event changes neither the outcome nor the exit
  status. The block is the main thread's; a second layer covers a stop that
  reaches another thread once the last event is printing. This holds where
  the platform can block signals: not on Windows, where none of it has run.
- A caller that must choose between them trusts the last event.
- A usage error, such as the `--example` option, which this stage does not
  accept, exits 2 with argparse's own message.
- A stop that arrives before the command has installed its handlers ends it
  with the signal's own status. That happens while it reads its arguments,
  before any event and before anything is written.

| Reason | When | Fields |
|---|---|---|
| `bad-source` | The script is not in `os-ui/workspace-template/` (`layout`); `manifest.json` is missing, unreadable, or of another format (`manifest`); a checked source file cannot be read (`unreadable`); the source's `project_git.py` (`git-module`) or `generate_viz.py` (`renderer-module`) fails to compile, raises anything (an exit, or a `KeyboardInterrupt` it raises itself, included) while it loads, or lacks a name the command uses; or `stubs/paper-wiki/` holds anything other than the wiki stubs the manifest names, with their copied bytes (`render-input`) | `rule`, `entry`; for `unreadable`, `os_reason`; for the two module rules, `error` (the exception's type) or `missing` (the name) |
| `bad-manifest` | An entry the builder refuses. Nothing is written | `entry` and `rule`, one of the rules below |
| `no-parent` | The target's parent does not exist or is not a folder | |
| `target-inside-source` | The target is the source or lies inside it, compared by file identity, so a spelling in another case on a case-folding volume counts too | |
| `not-a-folder` | The target is a file or a link, or became one during the build | |
| `not-empty` | The target holds anything, hidden files counted. It is checked first, and the final rename fails if something arrived during the build | |
| `cannot-write` | The OS refused a write: making the build folder, a file, a link or a link's folder, or the rename. Writing `viz.html` where something already is, a link planted there included, is one too | `os_reason`, the OS's message, and `errno`, its symbolic name |
| `no-git` | No Git by `project_git.py`'s rule: none in an absolute PATH entry, and on macOS none behind the `/usr/bin/git` shim (the Command Line Tools stub does not count). Nothing is written | |
| `git-too-old` | The Git found is older than the floor | `floor` |
| `git-failed` | `git --version` or the init failed. Git's stderr goes to stderr, for the log only | |
| `git-timed-out` | `git --version` or the init passed `project_git.py`'s deadline | |
| `git-not-clean` | The `.git` holds what a clean init does not write, right after the init or just before the rename. The finding goes to stderr | |
| `render-failed` | A `generate_viz.py` function raised anything while `viz.html` was rendered. The traceback goes to stderr, for the log only | `path`, and `error`, the exception's type |
| `interrupted` | SIGINT, SIGTERM, SIGHUP or SIGQUIT during the build. During a Git run it takes effect when the run returns, within `project_git.py`'s deadline | |
| `internal` | Any other fault. The traceback goes to stderr | `error`, the exception's type |

The `bad-manifest` rules:

- **The path itself:**
  - `not-a-path`: empty, a backslash, a NUL, or an empty or `.` component;
  - `absolute`;
  - `dotdot`: a `..` component;
  - `not-a-name`: a component with any character but ASCII letters,
    digits, `.`, `_` and `-`, one ending with `.`, or a Windows device name
    in any case and with any extension (`CON`, `PRN`, `AUX`, `NUL`,
    `COM0`-`COM9`, `LPT0`-`LPT9`, as in `con.md` or `nul`). Link targets keep to the
    same set; leading `..` steps are the only exception;
  - `git-path`: a `.git` component, in any case.
- **The source file:**
  - `link`: the entry is itself a link;
  - `outside`: links followed, it lies outside the source root;
  - `link-in-path`: a folder on the way is a link, even to elsewhere inside
    the source root, so the entry's real path is not its own spelling;
  - `missing`;
  - `not-a-file`.
- **The manifest's shape:**
  - `shape`: a section is missing or of the wrong type;
  - `no-renderer`: a generated file has no known renderer;
  - `renderer-not-copied`: its renderer is not a copy;
  - `git-module-not-copied`: `project_git.py` is not a copy;
  - `render-input`: a stub under `paper-wiki/` whose source is not its own
    path under `stubs/`;
  - `copied-and-not-copied`: a file is listed as both;
  - `not-in-this-stage`: the example is set.
- **The destinations.** Every name is plain ASCII, so destinations are
  compared lower-cased, as a case-folding file system compares such names:
  - `duplicate`: two destinations that compare equal;
  - `file-and-folder`: a destination inside another destination, a link
    included;
  - `link-target`: a link that does not name a folder of copies inside the
    workspace, in exactly that folder's spelling.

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
uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/check_workspace.py <folder>
```

- `<folder>` must be absent or empty. The check builds a workspace at
  `<folder>/workspace` with this source's `new_workspace.py`, started with
  `-I -B`, then checks it, and writes only inside `<folder>`.
- Every Python it starts carries `-I -B`, a script through a small runner
  that puts the script's own folder on `sys.path`, as a plain start would. Each
  runs as the same Python, in the workspace, with a throwaway `HOME` (and
  `USERPROFILE`) at `<folder>/home`. `CODEX_HOME`,
  `CLAUDE_CONFIG_DIR` and `OS_HARNESS_SESSIONS` are unset, and nothing uses
  the network.
- Each check prints `OK`, `FAIL`, `SKIP` with its reason, or `REPORT`, which
  never fails. The exit status is 0 when nothing failed.

The checks:

1. The build. The command exits 0, and its steps are the documented ones, in
   order. Exactly one `done` is printed, and no `failed`.
2. The client's three markers are there.
3. The tree, checked right after the build and before any program runs on
   it:
   - the workspace's files, links and folders are exactly what the manifest
     names and implies, plus `.git`'s clean-init files and folders. So a file
     or an empty folder the manifest does not name fails;
   - each copy and each stub has its source's bytes and executable bit, and
     each link its target;
   - `viz.html` has the bytes `generate_visualization` writes for the
     template's wiki stubs.

   So a copy swapped during the build fails.
4. The `.git` is what `project_git.py`'s clean-init check accepts.
5. Nothing of the source came along. This runs where the source is a Git
   checkout. No non-empty file other than a copy may have the content of a
   file the source tracks outside this folder. This folder's stubs are the
   workspace's by design, so they are not compared with themselves.
6. The stubs, `AGENTS.md` included, have no relative link the workspace
   lacks. The copies' links that lead nowhere are reported, without failing.
7. The workspace's own `os-harness/git_state.py` reads it as a repository on
   `main` with no commit yet.
8. On the workspace, which is now a Git repository, each of these exits 0:
   - the generator;
   - `research-project-manager validate`;
   - the paper-wiki validation, as `verify.sh` runs it.
9. The installer's read-only `status` shows the five skills installed in
   `.claude/skills/` and in `.agents/skills/`.
10. A read-only command of each script the app or an agent starts exits 0:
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
- Every Python a test starts carries `-I -B`, the fake Git's own `-IB`
  included. The tests about `PYTHONPYCACHEPREFIX` and `PYTHONEXECUTABLE` set
  what those variables would set, `sys.pycache_prefix` and `sys.executable`,
  and build in the test's own process.
- The Git failures use a fake Git placed first on PATH. It records the folder
  it runs in, as it sees it.
- Git also lists what the source tracks, read-only.
- No test writes a name or an email into any config.
- Skips, each with its reason:
  - the tests that read the source's Git, where the source is not a Git
    checkout or no Git is found;
  - the tests against the kit, where `os-build/import/` is absent;
  - the case-folding test, on a volume that tells names apart by case.
- On Linux, `test_the_git_found_on_macos_is_never_the_shim` compares with
  nothing and cannot fail.

A build needs Git, so without one the build tests fail with `no-git`.

## Limits

- **A target whose parent another workspace's sandboxed agent can write.**
  For example, a temporary folder, or a folder inside another workspace's
  project. The command's own code runs nothing of that agent's and reads
  nothing from the build folder but its own state. But the agent can still:
  - **make `git init` run its program.** It plants a `.git` that holds only
    a `config` in the build folder before the init. From Git 2.54, a hook
    that config names for `reference-transaction` then runs as the user,
    outside the agent's sandbox; the build is refused afterwards
    (`git-not-clean`) and nothing lands, but the program has run.
    - `core.hooksPath=/dev/null`, the hook guard `project_git.py` passes,
      does not stop a hook named in the config.
      `-c hook.reference-transaction.enabled=false` stops it from Git 2.55;
      nothing found stops it on Git 2.54, the Git a Mac's developer tools
      give today. Before 2.54 Git has no such hooks.
    - Found by a second agent's review: a process that watched the target's
      parent and planted when the build folder appeared won 5 of 5 tries.
    - Not fixed here: the guard is `project_git.py`'s, for every caller.
  - redirect the command's writes through a folder link, since only a file's
    own name is guarded;
  - keep a changed copy in the finished workspace (`check_workspace.py`'s
    `tree` would show it);
  - replace the workspace afterwards. The app then runs the workspace's
    harness and generator, so that agent's code would run as the user,
    outside its sandbox.

  Mode 0700 on the build folder does not stop a process of the same user.
  Choose a target whose parent only the person writes.
- **What leaves the build folder** beside the target, never at it:
  - a terminating signal other than the four handled (SIGINT, SIGTERM,
    SIGHUP, SIGQUIT), such as SIGKILL, SIGUSR1 or SIGALRM;
  - a power loss;
  - a process ended by the system on Windows;
  - a removal that fails, for example on a file made immutable or a folder
    made unwritable. The command then names the folder in the `failed`
    event's `left` and on stderr, and leaves it there for the person to
    remove.
- **Copies are the working tree's bytes, not the committed ones.** An
  installer or a workspace built from a checkout with uncommitted edits
  carries those edits. Nothing checks for it.
- **`PATH` is trusted**, as `project_git.py` states. An entry in a temporary
  folder is accepted like any other.
- **The command uses two skills' files as they are,** private names
  included: `project_git.py`, and `generate_viz.py`'s functions and the bundle
  name its `main` uses. `tests/test_git.py` and `tests/test_render.py` pin
  every name used, so that a change there fails those tests first.
- **The command builds no example project, and has no `--refresh`.** Both
  come in later stages of PR 6.
- **Windows is unrun.** A rename there cannot replace a folder, so an existing
  empty target is removed just before the rename and made again if the rename
  fails. That is not one atomic step. Neither it nor the link fallback has
  run on Windows.
