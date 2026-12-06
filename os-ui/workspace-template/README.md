# Workspace template

What a new workspace gets, and the command that makes one. The desktop app's
New workspace runs this command; a person can run the same command with no
app.

| File | What it is |
|---|---|
| [manifest.json](manifest.json) | Everything a new workspace gets: the copies (an explicit list of files), the files under the copied folders that are not copied and why, the stubs, the skill links, the generated `paper-wiki/viz.html`, and the example project with its pinned commit |
| [stubs/](stubs/) | The new files a workspace starts with: `AGENTS.md`, `.gitignore` (kept as `stubs/gitignore`), and empty memory, ideas, inbox, paper wiki, and projects index. [stubs/example/](stubs/example/) holds the editions a workspace with the example gets instead of four of them |
| [new_workspace.py](new_workspace.py) | Builds a workspace from the manifest, with or without the example, builds the example's bundle, and refreshes an existing workspace's copies. Standard library only, Python 3.12 |
| [examples/](examples/) | The example project's source, [nanochat_cpu/](examples/nanochat_cpu/index.md), and beside it its idea file, [nanochat-cpu-baseline.md](examples/nanochat-cpu-baseline.md) ([The example](#the-example)) |
| [check_workspace.py](check_workspace.py) | Builds a workspace into a folder and checks that it works, with or without the example; CI runs both |
| [tests/](tests/) | Unit tests for the manifest, the stubs, the command, its Git, its renderer, the example, the refresh, and the check |

## Make a workspace

From the repository root:

```bash
uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/new_workspace.py <target> [--example nanochat_cpu] [--json]
uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/new_workspace.py --build-example-bundle <out file> [--json]
```

The first makes a workspace, with the example project when `--example` names
it. The second, the bundle-building command, writes the example's bundle for
the installer (the desktop client's
[build.mjs](../client/scripts/build.mjs)). [The example](#the-example) says what both
do with it. Without `--example`, the first does exactly what it did before the
example existed, and reads none of the example's files.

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
    process (below);
  - with `--example`: the example's folder with its own `.git`, the idea's
    copy, and the stub editions in place of their stubs
    ([The example](#the-example)).
- **The command's own code starts no program from the build folder and no
  child Python, and reads nothing from the build folder except its own
  state.** That state is the stat of the folder itself, when it is made,
  renamed or removed, and the clean-init check of its `.git`, which follows
  no link. With the example, it is also the example's check, which reads its
  `.git` and its files back ([The example](#the-example), step 5). What is
  read back decides only whether the build goes on.
  - Git is the only program the command itself starts, and no Git runs
    `init`: `project_git.py` writes the workspace's empty repository, and
    the example's, in the command's own process. The one Git command with
    the build folder as its working folder is `git --version`, the floor's
    check. What a `.git` planted there does is in Limits. On macOS, when
    PATH's first `git` is the `/usr/bin/git` shim, `project_git.py` also
    runs `/usr/bin/xcode-select -p` to find the developer folder's Git.
  - With the example, Git also runs two read-only commands in the source.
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

**Git.** The workspace is a Git repository with no commit, on branch
`main`: the `.git` that a guarded `git init` with an empty template writes,
written by Python. No Git runs `init`, nothing is added or committed, no
`git config` runs, and no name or email is written anywhere.

- Which Git is found, its environment, its deadline, the empty repository's
  writer (`make_empty_repository`), and the check of what a clean init writes
  all come from `project_git.py`, executed as above. The writer makes each
  entry exclusively. Where there are directory descriptors it never writes
  through a link; by path (Windows) a link swapped in after a folder's look
  is followed, and only the check afterwards refuses what was written. It
  decides the four keys a real init probes the file system for (`filemode`,
  `symlinks`, `ignorecase`, `precomposeunicode`) by the same probes, removing
  the probes' entries as it goes (best effort: one it cannot remove stays, and
  the check refuses it). On Windows it writes `symlinks = false` without a
  probe and hides `.git`, as Git for Windows 2.56.1 did on CI's rows.
  `tests/test_git.py`'s `EmptyRepositoryTest` holds it to a real guarded init,
  byte for byte, on every CI row that has Git, the desktop rows included,
  with the hidden attribute on Windows.
- The order:
  1. Git is found before anything is written, and finding it starts no Git
     process. With no Git by that rule the result is `no-git`, and nothing is
     written.
  2. `git --version` (the 2.45 floor) then runs with the build folder as its
     working folder, and Python writes the empty repository. So
     `git-too-old`, `git-failed` and `git-timed-out` make one empty folder
     beside the target and remove it. A `.git`, or an entry in it, already
     in the way of the write is `git-not-clean`; any other refusal of the OS
     is `cannot-write`.
  3. **A stop during a Git run waits for the run.** That covers the lookup's
     `xcode-select` and `--version` (a stop during the repository's write
     waits for it the same way). The stop is recorded, the run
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
     it is written, and again just before the rename.

**The source root** is fixed by the script's own place: it is the folder
whose `os-ui/workspace-template/` holds `new_workspace.py`. In a checkout,
that is the repository root. The installer's folder keeps every path the
manifest names at the same relative path, this folder's script and manifest
included, so the same rule finds it there. A script whose folder is not
`os-ui/workspace-template/` refuses to run (`bad-source`, rule `layout`). No
option names another source.

**The installer's folder** is a source with no repository. The desktop
client's build assembles it as `out/workspace-template/`: every file this
command opens to build a workspace with and without the example (the
manifest's copies, its stubs and the example's editions, the example's idea
file, this script, and the manifest), each at its own path with its mode,
and the example's bundle at the manifest's `bundle` path, built from the
checkout by the bundle-building command. With no `.git` there, the example
comes from that bundle ([The example](#the-example)). `tests/`,
`check_workspace.py`, this README, and the example's own folder are not in
it. The installer carries it beside `app.asar`, and the client's installer
check holds it to what this command's own reader lists
([../client/README.md](../client/README.md), "The installer check"). The
packagers copy it file by file and make no empty folder, and drop files named
`.gitkeep` or `.DS_Store`, so the manifest names neither and never relies on
a folder that holds no file ([What is copied](#what-is-copied-and-what-is-not)).

## Refresh a workspace

```bash
uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/new_workspace.py --refresh <workspace> [--dry-run] [--json]
```

It makes each file the manifest names under `copies` in `<workspace>` equal
to the source's, bytes and executable bit, and changes nothing else. Those
copies are the code the app runs from the workspace: the harness, the
generator, the project template, and the five skills. It never touches a
stub, the example or its idea file, `paper-wiki/viz.html`, a skill link,
anything under a `.git`, or a file the manifest does not name. It starts no
program, no Git and no child Python, and executes no source file. Each file
it writes is reported as it lands.

**What it trusts, and what it holds.**

- **The workspace is the person's own.** A process that can write the
  workspace can replace the copies after any refresh; no refresh defends
  against that, as a build does not (Limits).
- **A process that writes the workspace while the refresh runs is outside
  the claim.** Such a process can already rewrite the copies.
- **Against what is in the workspace when it starts, it writes no byte
  outside `<workspace>`.** Every name is reached from the workspace's folder
  one name at a time, never through a link. A link at a copy's name, or at
  any folder on the way to it, is refused, not followed, and so is anything
  at a copy's name that is not a regular file.
- **The source** is trusted as for a build: the manifest and every source
  file are held to the same rules (`bad-manifest`, `bad-source`), stubs
  included, though no stub is written.

**What counts as a workspace.** Each is refused before anything is read
from it beyond what decides it, and nothing is ever made:

- nothing at `<workspace>` (`no-workspace`);
- a file, or a link, a link to a workspace included (`not-a-folder`);
- a path with a folder named `.git`, in any case (`target-in-git`);
- the source root or a folder inside it (`target-inside-source`), or a
  folder holding the source root (`source-inside-target`). Both compare
  file identities, as the build does;
- a folder without the client's three markers, `AGENTS.md`,
  `os-harness/harness.py` and `os-ui/generator/generate.py`, each a regular
  file reached without a link (`not-a-workspace`, naming the marker). Two of
  them are copies, so a workspace that lost one of those two is refused, not
  repaired.

**How it runs.**

1. **The look.** It reads every source once and looks at every copy's place
   before anything is written. A copy whose size or executable bit differs
   from the source's is changed; one of the same size is read and compared.
   A missing copy, or a missing folder on the way, will be created. A link,
   or anything but a regular file at a copy's name, or a file where a
   folder of copies should be, refuses the whole refresh
   (`refresh-blocked`), and nothing is written.
2. **The writes,** one copy at a time, in the manifest's order. An
   unchanged copy is never written, so its modification time stays. Each
   changed or missing copy is written as a new file beside its name, named
   `.new-workspace-refresh-` plus random hex, created exclusively and never
   through a link, then renamed onto the name. So, whenever the process is
   stopped or killed, the name holds the old file or the new one. Nothing is
   claimed about a power loss. Something already at the new file's name, a
   link included, is never written through: the run ends `cannot-write`. A
   missing folder on the way is made, never through a link. The new file's
   mode is `755` or `644`, filtered by the umask, as in a build.
3. **The stops.** SIGINT, SIGTERM, SIGHUP and SIGQUIT are held across each
   copy's write: a stop takes effect once that copy is whole and reported,
   and no new file is left beside it. A stop during the look writes nothing.
   Either way the result is `failed` with `interrupted`.

`--dry-run` is the look alone: it writes nothing and names each copy that
would be changed or created.

**Before and after.** Edits a person made to a copy are overwritten: the
command runs no Git and cannot tell an edit from an old copy. Commit first,
run `--dry-run`, refresh, and read `git diff` after.

**What a refresh leaves.**

- A failure after the look ends the run with `failed` `cannot-write`,
  naming in `path` the copy being written. The copies already written were
  each reported before it. The look does not examine whether each folder
  can be written, nor the caller's umask. So a folder that cannot be
  written, a full disk, or a umask that removes the owner's write or search
  bit from new folders ends the run after some copies have been written.
  Folders made for a copy whose write then failed are left, and under such
  a umask they cannot be used. The copies after it are as they were.
- A copy the manifest no longer names stays in the workspace: the command
  keeps no record of what an earlier source named.
- A skill link that holds the skill's copies instead, which a build writes
  where links cannot be made, is noted (`link-holds-copies`) and not
  refreshed.
- A file at a copy's name with a second name is replaced by the rename; the
  other name keeps the old bytes, though its link count drops by one and its
  change time moves. "No byte outside" does not mean "nothing outside
  touched".
- After a kill, or a power loss, run the refresh again. A
  `.new-workspace-refresh-` file may be left beside a copy; a later refresh
  neither looks for it nor removes it.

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
| `step` | `step`: one of `read-manifest`, `check-target`, `find-git`, `git-init`, `copy-files`, `write-stubs`, `make-links`, `render-viz`, `move-into-place`, in that order. With `--example`: `read-manifest`, `check-target`, `find-git`, `git-init`, `example-commit`, `example-checkout`, `copy-files`, `write-stubs`, `make-links`, `render-viz`, `move-into-place`, in that order. The bundle-building command: `read-manifest`, `check-target`, `find-git`, `example-commit`, `example-checkout`, `move-into-place`, in that order. The refresh: `read-manifest`, `check-target`, `compare`, `write`, in that order; a dry run stops after `compare` |
| `note` | `code` `inside-git-repository`, and `path`, the nearest folder above the target that holds a `.git` (found by looking, not by running Git). A note never stops the build. The refresh's note: `code` `link-holds-copies`, and `path`, a skill link's path that holds something other than a link |
| `changed`, `created` | The refresh: `path`, a copy rewritten, or written where none was. One per file, printed as it lands |
| `would-change`, `would-create` | A dry run: `path`, a copy the refresh would rewrite or create |
| `done` | `target` (with its parent's real path), `linked` (the links made), `copied` (link paths written as copies instead), `notes`; with `--example`, also `example`: `name`, `commit` (the pinned id), and `from` (`repository` or `bundle`). The bundle-building command's `done` has `bundle` (the file, with its parent's real path) and `commit`; it is the only sign that the file is whole. The refresh's `done` has `target`, the counts `changed`, `created` and `unchanged` (for a dry run, what would be), `dry_run`, and `notes` |
| `failed` | `reason`, one code from the table below, and that code's fields. Also `left`, the build folder's path, when its removal failed; a line saying so goes to stderr too. For the bundle-building command, `left` is its file, when something stays at the file's name that it could not remove |

**The exit status agrees with the last event:** 0 after `done`, 1 after
`failed`.
- Once the build has ended, the stop signals are blocked and what is pending
  is dropped. As a script, they stay blocked until the process exits. So a
  stop sent after the last event changes neither the outcome nor the exit
  status. The block is the main thread's; a second layer covers a stop that
  reaches another thread once the last event is printing. This holds where
  the platform can block signals: not on Windows, where no stop has been
  sent to it.
- A caller that must choose between them trusts the last event.
- A usage error, such as a target together with `--build-example-bundle`, or
  neither, exits 2 with argparse's own message. So do `--refresh` with a
  target, `--build-example-bundle` or `--example`, and `--dry-run` without
  `--refresh`.
- A stop that arrives before the command has installed its handlers ends it
  with the signal's own status. That happens while it reads its arguments,
  before any event and before anything is written.

| Reason | When | Fields |
|---|---|---|
| `bad-source` | The script is not in `os-ui/workspace-template/` (`layout`); `manifest.json` is missing, unreadable, or of another format (`manifest`); a checked source file cannot be read (`unreadable`); the source's `project_git.py` (`git-module`) or `generate_viz.py` (`renderer-module`) fails to compile, raises anything (an exit, or a `KeyboardInterrupt` it raises itself, included) while it loads, or lacks a name the command uses; or `stubs/paper-wiki/` holds anything other than the wiki stubs the manifest names, with their copied bytes (`render-input`) | `rule`, `entry`; for `unreadable`, `os_reason`; for the two module rules, `error` (the exception's type) or `missing` (the name) |
| `bad-manifest` | An entry the builder refuses. Nothing is written | `entry` and `rule`, one of the rules below |
| `no-parent` | The target's parent does not exist or is not a folder | |
| `target-inside-source` | The target, or the refresh's workspace, is the source or lies inside it, compared by file identity, so a spelling in another case on a case-folding volume counts too | |
| `not-a-folder` | The target is a file or a link, or became one during the build; the refresh's workspace is a file or a link | |
| `not-empty` | The target holds anything, hidden files counted. It is checked first, and the final rename fails if something arrived during the build | |
| `cannot-write` | The OS refused a write: making the build folder, a file, a link or a link's folder, an empty repository's entry, or the rename. Writing `viz.html` where something already is, a link planted there included, is one too. For the refresh, also a look the OS refused, at the workspace or a copy's place | `os_reason`, the OS's message, and `errno`, its symbolic name; for a refresh's write, also `path`, the copy being written |
| `no-git` | No Git by `project_git.py`'s rule: none in an absolute PATH entry, and on macOS none behind the `/usr/bin/git` shim (the Command Line Tools stub does not count). Nothing is written | |
| `git-too-old` | The Git found is older than the floor | `floor` |
| `git-failed` | `git --version`, or one of the example's two reads of the source (`git rev-parse`, `git archive`) failed, a source whose `HEAD` has no folder at the example's source path included; the archive passed 64 MiB; or `rev-parse` answered with something other than one SHA-1 id, as a SHA-256 repository does. Git's stderr goes to stderr, for the log only | |
| `git-timed-out` | `git --version`, or one of the example's two reads of the source passed `project_git.py`'s deadline | |
| `git-not-clean` | A `.git`, or an entry in it, was already in the way when Python wrote the empty repository; or the `.git` holds what a clean init does not write, right after it is written or just before the rename; with the example, also the example's `.git`, right after it is written and again after its config is read. The finding goes to stderr | |
| `render-failed` | A `generate_viz.py` function raised anything while `viz.html` was rendered. The traceback goes to stderr, for the log only | `path`, and `error`, the exception's type |
| `interrupted` | SIGINT, SIGTERM, SIGHUP or SIGQUIT during the build. During a Git run it takes effect when the run returns, within `project_git.py`'s deadline. During a refresh's write it takes effect once that copy is whole and reported | |
| `unknown-example` | `--example` names another example than the manifest's | |
| `example-source` | No `.git` at the source root and no bundle at the manifest's place (`none`); the bundle-building command from a source with no `.git` (`no-repository`) | `rule` |
| `example-tree` | A member of the archive is not a folder or a regular file without an execute bit (a link, a hard link, a FIFO, an executable), is named twice, or is one more than 65,536; an entry of a bundled tree is not a folder or a mode-100644 file (a link, an executable, a gitlink, a zero-padded mode), or its name holds `/`; any path not of manifest names (so no `.git`), `.env` in any case, equal to another lower-cased, or more than 256 names deep; a path both a file and a folder; or a tree not in Git's own form | `entry` (below the example) and `mode` |
| `example-bundle` | The bundle at the manifest's place is a link or not a regular file (`not-a-file`), or is over 64 MiB (`size`); a bundle's header is not exactly a v2 bundle of `refs/heads/main` at the pin with no prerequisite (`header`); its pack is not one this command would write: not version 2, a wrong SHA-1, a delta, a tag or no type, a size written in more bytes than it needs, a stream that inflates past or short of its size or not at all, an object twice, more than 65,536 objects or 64 MiB, a byte after the last object (`pack`); or its objects are not exactly those the pinned commit reaches (`objects`) | `rule` |
| `example-converted` | The tree Python makes from the files `git archive` gives is not the committed tree `git rev-parse` names: the archive changed them. An attribute does that (`export-ignore`, an end-of-line or `ident` attribute), and so does the source's config (`tar.umask` hiding an executable's mode bits); a gitlink, which the archive gives as an empty folder, shows here too. It is checked before the pin, so no pin is ever set to converted files | `committed` (the tree `rev-parse` names) and `archived` (the tree the archive's files make) |
| `example-commit` | The commit the manifest's author, date, and message make for the committed tree, the commit a bundle names, or the one they make for a bundled tree, is not the manifest's pin | `expected` (the pin) and `got` |
| `example-not-clean` | The example's `.git` or files are not what the allowlist and the pinned commit say, after the checkout or just before the rename. The finding goes to stderr | |
| `out-exists` | The bundle-building command's file exists, a link included, or appeared before it was created | |
| `out-in-git` | The bundle-building command's file would lie inside a folder named `.git` in any case | |
| `out-not-a-file` | The bundle-building command's file is named with a trailing separator | |
| `no-workspace` | The refresh's workspace does not exist. Nothing is made | |
| `target-in-git` | The refresh's workspace has a folder named `.git` in any case in its path | |
| `source-inside-target` | The refresh's workspace holds the source root, compared by file identity | |
| `not-a-workspace` | The refresh's workspace lacks one of the client's three markers as a regular file reached without a link | `marker` |
| `refresh-blocked` | The refresh's look found, at a copy's place, a link at its name or at a folder on the way (`link`), a file or anything else where a folder on the way should be (`not-a-folder`), or a folder, FIFO or anything but a regular file at its name (`not-a-file`). Nothing is written | `path` (below the workspace) and `rule` |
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
  - `shape` also covers the example's section, checked whenever the manifest
    is read: its keys and their types, a 40-hex `commit`, an `author` of the
    form `Name <address>`, a `date` of the form `<seconds> <zone>`;
  - `edition-not-a-stub`: with `--example`, an edition's path is not a stub's.
- **The destinations.** Every name is plain ASCII, so destinations are
  compared lower-cased, as a case-folding file system compares such names:
  - `duplicate`: two destinations that compare equal; with `--example`, also
    an example's copy at a path the workspace already gets;
  - `file-and-folder`: a destination inside another destination, a link
    included; with `--example`, the example's folder counts as one;
  - `link-target`: a link that does not name a folder of copies inside the
    workspace, in exactly that folder's spelling.

## The example

With `--example nanochat_cpu`, the workspace also holds
`projects-folder/nanochat_cpu/`: the example's files and a `.git` with one
commit, whose id the manifest pins. The commit is made with no Git name or
email of the user's and with no network, so every machine gets the same id
for the same source. The manifest's `example` section names:

- the folder in the source's committed tree (`source`),
  [examples/nanochat_cpu/](examples/nanochat_cpu/index.md) in this folder;
- its place in the workspace (`path`);
- where a source with no repository keeps the bundle (`bundle`);
- the pinned `commit`, and the `author` (also the committer), `date`, and
  `message` it is made with, each one constant;
- the idea file, a copy that goes with the example only (`copies`): its
  place in the workspace, `ideas/nanochat-cpu-baseline.md`, and its source
  in this folder, [examples/nanochat-cpu-baseline.md](examples/nanochat-cpu-baseline.md);
- four stub editions (`stubs`), written in place of their stubs.

**Where the commit comes from.**

- **From the repository**, when the source root holds a `.git` (a folder, or
  a linked worktree's file; a shallow clone will do). Git reads the source
  twice, read-only and guarded:
  1. `git rev-parse --verify --end-of-options HEAD:<source>`: the id of the
     committed tree. (`HEAD:<source>^{tree}` would be read as part of the
     path.)
  2. `git archive --format=tar HEAD:<source>`: its files.
  - The tree Python makes from the files the archive gives must be that
    committed tree, else the build is refused with `example-converted`.
    `git archive` applies the attributes that change what it writes
    (`export-ignore`, an end-of-line or `ident` attribute), and the source's
    config can change a mode (`tar.umask`); a gitlink is given as an empty
    folder, which no tree holds. Each makes another tree. So the files are
    exactly `HEAD`'s committed tree, never the checkout's: an uncommitted
    edit is not carried.
  - Only then must the commit the manifest's constants make for that tree be
    the pin (`example-commit`). A pin is therefore never set to converted
    files.
- **From a bundle**, only when the source has no `.git`: the file at the
  manifest's place, read once. No Git command runs on this route but
  `git --version`. No bundle there is `example-source` `none`. The example's files on
  disk are never used instead, and a repository that fails to read is never
  replaced by a bundle.

**How the example is made.**

1. **The archive.** Python reads it from memory with `tarfile`, never
   extracting it. Only regular files and folders are taken; a link, a hard
   link, any other member, a file with an execute bit, or a name given twice
   is refused. Every path is held to the tree rule:
   - folders and non-executable files only;
   - paths of manifest names, so no `.git`;
   - no `.env`;
   - no two paths equal lower-cased;
   - at most 256 names deep, which also bounds every walk down a tree.

   Python then makes each blob and tree in Git's form, compares the top tree
   with the committed one, and makes the commit from it and the manifest's
   constants. The tar's own mode bits are not what holds against an
   executable: with `tar.umask=0777` in the source's config every member
   reads as no permission at all, and it is the tree comparison that refuses
   it.
2. **The bundle.** Python writes it: the header
   `# v2 git bundle\n<pin> refs/heads/main\n\n`, then a version-2 pack with
   no deltas. The objects go in a fixed order (the commit, then the trees by
   id, then the blobs by id), each its type-and-size header and one zlib
   stream, then the pack's SHA-1. It is never written into the build folder.
3. **The reader.** Python is the only reader of a bundle, the one it just
   wrote and one at the manifest's place alike. It refuses everything the
   writer would not produce:
   - any other header;
   - a pack that is not version 2, or whose SHA-1 is wrong;
   - more than 65,536 objects, or 64 MiB inflated;
   - a delta, a tag, or no type;
   - a size written in more bytes than it needs, the pack's form of a
     leading zero;
   - a stream inflating past or short of its declared size, or not at all;
   - an object twice, or a byte after the last object.

   Then it checks the objects:
   - each object hashes to its id;
   - the commit is exactly what the constants make for its tree;
   - each tree is in Git's own form and held to the tree rule, and no entry
     name holds `/`;
   - the objects are exactly those the commit reaches.
4. **The example's `.git`.** `projects-folder/nanochat_cpu/` is made, its
   empty repository written by project_git, and checked clean. Its config is read and checked
   clean again. Then Python writes, each with the exclusive, no-link write
   every other file gets:
   - every object, loose;
   - `refs/heads/main`;
   - the files;
   - the index.

   The index holds no stat data, as `git read-tree` writes its entries. Git
   never writes the example's objects, working tree, or index.
5. **The example's checks**, now and again just before the rename. Each level
   of `.git` and of the files is opened without following a link, by
   descriptor where the platform has them. Each file is opened without
   blocking and without following a link at its name, judged by the `fstat`
   of that descriptor (a regular file of one name; for a file of the
   example, no execute bit; for a file of `.git`, at most 64 MiB), and read
   from it: what is checked is what is read. That it is also the file
   looked at before is a second check only, since a file made again can keep
   the old one's inode number.
   - `.git` holds exactly:
     - `HEAD` on `refs/heads/main`;
     - the config the clean init wrote;
     - the index written here;
     - `objects/info/` and `objects/pack/`, both empty;
     - the loose objects written, and no other;
     - `refs/heads/main` at the pin;
     - `refs/tags/`, empty.
   - So there is no remote, reflog, `packed-refs`, `FETCH_HEAD`,
     `ORIG_HEAD`, `description`, `info/`, hook, alternates, or pack.
   - Every object file is read again, inflated within 64 MiB, and hashed to
     its name: what is checked is the content, not a record of it. Its
     header must be exactly `<type> <length>`, the length in decimal with no
     sign or leading zero and equal to the body's, as Git writes it; the name
     is the hash of that form, so another spelling of the header would
     otherwise pass.
   - The files, read back from disk, recompute to a tree whose commit by the
     manifest's constants is the pin. So every byte is the commit's, every
     file has mode 100644 and one name, and there is no link, extra file,
     empty folder, `.git` below the top, or path more than 256 names deep.

**Every status reads every file.** The index holds no stat data, so a status
run without optional locks hashes every file each time; `git_state.py` runs
it that way, so it never refreshes the index. Here that read took 50 to 100
ms for the example's 73 files (1.4 MB). A plain `git status`, with optional
locks, refreshes the index once.

**The registration.** `research-project-manager adopt nanochat_cpu` would
write three things: the portfolio row in `memory/MEMORY.md`, the bullet in
`projects-folder/index.md`, and the line `/projects-folder/nanochat_cpu/` in
`.gitignore`.

- Those three are stub editions in [stubs/example/](stubs/example/), written
  in place of their stubs. Nothing of the project manager runs during the
  build.
- `check_workspace.py --example` and `tests/test_example.py` prove that they
  are byte for byte what the real `adopt` writes: in a copy of a built
  workspace, they put the three base stubs back and run `adopt`.
- A fourth edition adds the idea's bullet to `ideas/index.md`. It is outside
  what `adopt` proves; the dangling-link check covers it.
- `adopt`'s edits read no date and no machine. Its line ends follow the
  platform's text mode, so the proof holds where that is `\n`.

**What is pinned, and what is not.**

- The commit id is pinned: it is a SHA-1 of fixed bytes.
- The bundle's bytes are not pinned: zlib's output is the library's.
- A real Git accepts both: `tests/test_example.py` runs `git bundle verify`
  and a clone of the bundle, and `fsck --strict --full` on the clone and on
  a built example. `check_workspace.py --example` has a guarded Git clone
  the bundle and `fsck` the clone, and asks it about the finished example
  too.

**When the example changes.** The example's folder is
[examples/nanochat_cpu/](examples/nanochat_cpu/index.md), in this folder.
This repository's own `projects-folder/nanochat_cpu/`, from which it was
copied, is a project of the repository's owner; a commit there changes
neither the example nor its pin. The idea file's source,
[examples/nanochat-cpu-baseline.md](examples/nanochat-cpu-baseline.md), is
not in the example's folder: a change to it changes no pin, only the
workspaces built after it. Any commit that changes a file of the
example's folder changes its committed tree, so its commit, and the build is
refused with `example-commit`, giving `expected` and `got`. Then:

1. Set `example.commit` in [manifest.json](manifest.json) to the `got` id,
   and only to an id `example-commit` gave: it means the committed tree
   itself changed. `example-converted` is never a reason to re-pin; it means
   the archive did not give the committed tree, so the attribute or config
   that changed it must go. `tests/test_example.py` names the pin too.
2. If the example's `PROJECT_MEMORY.md` Snapshot changed, set the row in
   [stubs/example/memory/MEMORY.md](stubs/example/memory/MEMORY.md) (and the
   bullet in the projects index if its goal changed) to what `adopt` writes.
   `check_workspace.py --example`'s `adopt` check fails until they match.

**`--build-example-bundle <out>`.**

- It needs a repository. Its rules for `<out>`:
  - `<out>` must not exist (`out-exists`);
  - its parent must be a folder (`no-parent`);
  - it may not lie inside a folder named `.git` (`out-in-git`);
  - it may not end in a separator (`out-not-a-file`).
- It finds Git and checks the floor, as a build does (`no-git`,
  `git-too-old`). It runs the two reads of the source (`rev-parse`, then the
  archive), makes the bundle, and reads its own bytes back through the
  reader.
- Then it creates `<out>` exclusively and without following a link at its
  name, and writes the bytes from memory. No folder is made beside `<out>`,
  and no repository anywhere.
- On a failure or a stop before the file is whole, it removes `<out>` only
  while that name is still the file it made. When something stays at the
  name, the `failed` event names it in `left`.

## What is copied, and what is not

Every copy is a class B file of the import kit's
`os-build/import/manifest.json`, and every class B file that is not copied is
named under `not_copied` with its reason. The tests pin both directions while
that kit is present. Where the source is a Git checkout, the tests also pin
each copied folder: every file Git tracks there is either a copy or named
under `not_copied`. A file added to the harness, the generator, the project
template, or one of the five skills therefore fails the tests until it is
classed. The five skills are copied whole, their tests included. The manifest
copies 65 files. Three kinds of file are left out:

- the tests of the harness and the generator, which are the product's own;
- `LICENSE`, an open question for the Human Owner;
- the project template's three `.gitkeep` placeholders (`Code/`,
  `Code/Datasets/`, `Figs/`). The desktop installer copies this folder with
  electron-builder, whose folder copy drops every file named `.gitkeep` or
  `.DS_Store`, so a copy of one would never reach a workspace built from an
  installer. Each reaches every workspace instead as a stub of the same one
  byte, kept as `stubs/projects-folder/templates/ai_research_template/.../gitkeep`
  (a name no packager drops), and a test holds each stub to its source's
  bytes. A refresh rewrites copies only, so it does not restore a deleted
  placeholder. No file a workspace gets from this folder may have either
  name; the tests and the client's installer check both refuse one.

The stubs are the source of truth for a workspace's shape. The import kit's
rehearsal stubs are a placeholder workspace with the example's row. A test
holds them to the same headings, tables, defaults, and links while the kit is
present. Each stub also differs from every file the source tracks outside
this folder, unless it holds only whitespace: such a file carries no one's
content (the three placeholders hold one newline, as other tracked files do).

## Check a workspace

```bash
uv run --no-project --python 3.12 -- python -I -B os-ui/workspace-template/check_workspace.py <folder> [--example nanochat_cpu]
```

- `<folder>` must be absent or empty, and a folder only the person (or CI)
  writes. The check builds a workspace at `<folder>/workspace` with this
  source's `new_workspace.py`, started with `-I -B`, then checks it. Given
  that `<folder>` is the person's own, the check writes only inside it.
- **The check is not built against another process writing `<folder>`
  while it runs.** It reads the workspace by path, following links, and it
  runs Git (the bundle's clone, `fsck`, `count-objects`, `rev-parse`), the
  real `adopt`, and the `refresh` check's refresh, in
  `<folder>/refresh-copy`, there. So such a process can make Git run its program, or
  move the clone's writes elsewhere, while the check still passes (Limits).
  A `passed` is the person's evidence only for a folder of their own.
- With `--example`, the workspace is built with the example, and the
  bundle-building command writes its bundle to `<folder>/bundle/`. A source
  with neither a repository nor a bundle fails the build check: the check is
  never skipped.
- Every Python it starts carries `-I -B`, a script through a small runner
  that puts the script's own folder on `sys.path`, as a plain start would. Each
  runs as the same Python, in the workspace, with a throwaway `HOME` (and
  `USERPROFILE`) at `<folder>/home`. `CODEX_HOME`,
  `CLAUDE_CONFIG_DIR` and `OS_HARNESS_SESSIONS` are unset, and nothing uses
  the network.
- Each check prints `OK`, `FAIL`, `SKIP` with its reason, or `REPORT`, which
  never fails. The exit status is 0 when nothing failed.
- **Deadlines, two cases.**
  - A program the check itself times out (`subprocess.run`'s deadline: 180 s
    for a Python, `project_git.py`'s 10 s for a Git command) fails the check
    that started it, with the command and the deadline named. No check after
    it runs, and the run ends `check: FAILED`. The program is killed, but a
    child of a timed-out Git may outlive it.
  - A Git that `project_git.py`'s rule cannot give (none found, too old, or
    its own `--version` run past the rule's deadline) fails each check that
    asks for it, with the rule's reason in the line. The run goes on to the
    checks that need no Git.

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
5. Nothing of the source came along. No file other than a copy that holds
   more than whitespace may have the content of a file the source tracks
   outside this folder. A file of whitespace only carries no one's content,
   so it cannot be the owner's content coming along; the project template's
   `.gitkeep` stubs, one newline each, are such files. This folder's stubs
   are the workspace's by design, so they are not compared with themselves.
   It is skipped for one reason only: a source that is not
   a Git checkout (`SKIP`, saying so). No Git by `project_git.py`'s rule,
   with the rule's reason, or `git ls-files` failing, fails it.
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
11. The refresh, last, on a copy of the workspace at `<folder>/refresh-copy`:
    a copy changed, a copy deleted, the stub `AGENTS.md` edited, and a file
    the manifest does not name added. `new_workspace.py --refresh` reports
    and restores exactly the two copies, to their sources' bytes and
    executable bit, and every other entry, each `.git` included, keeps its
    bytes, inode and modification time. A second refresh writes nothing.
    With `--example`, the example's files and its `.git` are among those
    entries.

With `--example`, these change or are added:

- **build:** the example's steps. The check computes the commit the
  example's files give, from the bytes on disk; it must be the manifest's
  pin and the one the `done` event names.
- **bundle:** the bundle-building command exits 0. The check reads its bytes
  itself, and the commit its files give must be the workspace's. Then a
  guarded Git reads the pack too, whatever the check's own reading found: it
  clones the bundle into the check's folder (only the file transport, no
  hook, no template, objects checked as they arrive, nothing checked out),
  `fsck --strict --full` exits 0 there, the clone's `HEAD` is the
  workspace's commit, and its `HEAD^{tree}` is the tree the check's own
  reading of the bundle gave, when that reading succeeded. (`git bundle
  verify` reads only the header: it accepts a bundle whose pack is
  damaged.)
- **tree:** the editions take the place of their stubs, and the idea's copy
  is there with its source's bytes. The example's files are there, each with the bytes and mode
  100644 of the blob its commit lists: from the source's `HEAD` where the
  source is a checkout, else from the example's own repository.
- **example-git:** with no state of the build's:
  - the example's `.git` passes `new_workspace.py`'s allowlist, and its
    config is a clean init's;
  - every object file is read, inflated, and hashed again;
  - the objects are exactly those the pinned commit reaches, found by
    reading them;
  - the index is the one their files give, and the files recompute to the
    pin.

  Then a guarded Git judges it: `fsck --strict --full` exits 0, its object
  count is the files' with none in a pack, and `HEAD^{tree}` is the source's
  `HEAD:<source>` where the source is a checkout.
- **own-content:** one named exception, exactly the example's files and its
  idea's copy.
- **stub-links:** the editions and the idea's copy are checked too.
- **git-state:** `git_state.py` also reads the example as on `main` at the
  pin, with nothing changed or untracked.
- **ignored:** the workspace's repository sees the example's folder as
  ignored.
- **generator:** its `state.json` holds the example as a registered project.
- **validate:** it reports no finding for the example.
- **adopt:** the proof of [The example](#the-example)'s registration.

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
  it runs in, as it sees it. Its failing, hanging, and slow modes act on
  `--version`, the one Git run in the build folder.
- `tests/test_git.py`'s `EmptyRepositoryTest` compares the empty repository
  Python writes with a real guarded init by the Git the rule finds, and runs
  a real Git in it. With `EMPTY_REPOSITORY_NEEDS_GIT=1`, as the desktop rows
  set it, a missing Git fails it instead of skipping it.
- Git also lists what the source tracks, read-only.
- The example's tests make a small example in a Git repository in the test's
  own folder: a plain one, a linked worktree, and a shallow clone. Each sets
  the manifest's pin to that example's commit. A test commits with the
  identity on the command line only. Bundles the reader must refuse are made
  in Python by the tests.
- The stop tests place a Git first on PATH that sleeps before `archive`, then
  runs the Git the rule finds. Each stop signal is sent while it sleeps.
- No test writes a name or an email into any config.
- Skips, each with its reason:
  - the tests that read the source's Git, where the source is not a Git
    checkout or no Git is found;
  - the tests of the real example, where the source is not a Git checkout
    (the import kit's export, until it is made a repository) or has no
    `os-ui/workspace-template/examples/nanochat-cpu-baseline.md`;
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
  - redirect the command's writes through a folder link, since only a file's
    own name is guarded. A build can pass with such a link: a second
    agent's review planted one at `projects-folder` or `os-harness` in the
    build folder and the build ended `done` (at `projects-folder`, 10 of 10
    tries on each of two Gits; at `os-harness`, 20 of 20 in all, on both Gits,
    with and without the example; on the code before the init change, 5 of 5
    per Git for each), with the files written into the
    link's target and the link kept in the finished workspace. A link inside
    the example's folder is refused (`example-not-clean`), but only after its
    files have been written into the link's target;
  - keep a changed copy in the finished workspace (`check_workspace.py`'s
    `tree` would show it);
  - replace the workspace afterwards. The app then runs the workspace's
    harness and generator, so that agent's code would run as the user,
    outside its sandbox.

  Mode 0700 on the build folder does not stop a process of the same user.
  Choose a target whose parent only the person writes.

  **What was found and closed.** A second agent's review found that such an
  agent could make `git init` run its program. It planted a `.git` holding
  only a `config` in the build folder before the workspace's init, or in the
  example's folder before the example's, and from Git 2.54 a
  `reference-transaction` hook that config named ran as the user when the
  init made `HEAD` (20 of 20 tries at each init on Git 2.55, 5 of 5 and 4 of
  5 on Apple Git 2.54); `core.hooksPath=/dev/null` did not stop it. It was
  closed by running no `git init`: `project_git.py` writes the empty
  repository itself, so the plant meets an exclusive write and the build is
  `git-not-clean`. `tests/test_example.py`'s `InitPlantTest` plants it at
  both repositories, with and without the example, and shows that it is
  refused and nothing runs; it also plants shapes that were not seen to fire
  against a real init (a full repository, a `.git` file naming one, a `.git`
  in the build folder's parent), which hold the refusal, or `--version`
  starting nothing. `git --version`, still run with the build folder as its
  working folder, started nothing under those plants with Apple Git 2.54 and
  Git 2.55 on macOS, and opened neither a planted `HEAD` nor `config`; Linux
  is held by CI's run of that test, and Windows has not run it.
- **With `--example`, in that same case.** No Git runs in the build folder
  but `git --version`: Python writes the example's empty repository as it
  writes the workspace's. The bundle never touches the build folder: Python writes it, keeps
  it in memory, and is its only reader. Python writes the example's objects,
  ref, files, and index.
  - **What was found and removed.** Before this route, these did start a
    program or move a write: `git bundle unbundle` (a planted
    `core.alternateRefsCommand`, with a bundle given a prerequisite);
    `git read-tree` (a configured `post-index-change` hook); `bundle create
    <file>` (through a link at its file). None of these commands runs now.
  - A folder link still redirects Python's writes into the example, as the
    first bullet concedes, and the build is not always refused then: see that
    bullet for when it passes.
- **A target on a FAT32 or exFAT volume under macOS** cannot be built: macOS
  writes `._*` AppleDouble files into the new `.git` (it did into Git's own
  too, before Python wrote it), so the clean-init check refuses it and the
  build ends `git-not-clean`.
- **`check_workspace.py` and a `<folder>` another process writes.** The
  check trusts its folder (Check a workspace). A third review raced a writer
  of `<folder>` against `check_workspace.py --example`. A
  `reference-transaction` hook appended to the clone's config as the clone
  wrote it ran in 1 of 3 tries, and so did a planted
  `core.alternateRefsCommand` with `objects/info/alternates`; each time the
  check exited 0. A link at `<folder>/bundle-clone` to an empty folder
  elsewhere got the clone's `.git`, and the check still exited 0. The check
  is not hardened against this, by decision: hardening the clone alone would
  claim more than the check holds.
- **The bundle-building command's file.** A kill mid-write leaves a partial
  `<out>`. Only the `done` event says the file is whole. A process that can
  write `<out>`'s parent can replace the file once it exists, before or
  after `done`.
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
  carries those edits. Nothing checks for it. The example's idea file is
  written from its source's working-tree bytes too; the example's own files
  are the committed ones.
  - Line endings too: a Windows checkout with `core.autocrlf=true`, the
    default of GitHub's Windows images and of many Git for Windows installs,
    holds the copies with `\r\n`, and so does what is built from it. The
    desktop workflow turns it off before its checkout, so every installer
    carries the committed bytes; the installer check compares with the
    checkout it runs in, so it would not see the difference.
- **The source repository is read by two commands**, `git rev-parse` and
  `git archive`, with project_git's guards. The source's Git is trusted with
  the script itself.
  - The source's own config and attributes apply to the archive: a filter
    its config names and an attribute assigns would run. That is the
    source's owner's choice. What they change in the files is refused
    (`example-converted`); that a filter ran is not undone.
  - A source of another object format (SHA-256) is `git-failed`: `rev-parse`
    answers with a 64-hex id, not one SHA-1 id, and the log says so.
  - A blob-less partial clone fails in the archive itself (`git-failed`):
    `--no-lazy-fetch` stops the fetch of the missing blobs.
  - The bundle at the manifest's place is as trusted as the script beside
    it, and read by the same reader.
  - `out-in-git` goes by the folder's name `.git` alone: a repository whose
    files are elsewhere is not recognised.
- **`PATH` is trusted**, as `project_git.py` states. An entry in a temporary
  folder is accepted like any other.
- **The command uses two skills' files as they are,** private names
  included: `project_git.py`, and `generate_viz.py`'s functions and the bundle
  name its `main` uses. `tests/test_git.py` and `tests/test_render.py` pin
  every name used, so that a change there fails those tests first.
- **What a refresh concedes** ([Refresh a workspace](#refresh-a-workspace)):
  - a process that writes the workspace while the refresh runs is outside
    its claim, and any process that can write the workspace can replace the
    copies after it;
  - edits a person made to a copy are overwritten, and a copy the manifest
    no longer names stays;
  - a skill link's path that holds the skill's copies instead (the build's
    fallback where links cannot be made) is noted, never refreshed;
  - comparing an unchanged copy reads it, so its access time moves where
    the file system records one: every copy's did on this Mac's APFS
    volume. Its modification and change times stay;
  - on a case-folding volume a copy held under another case, such as
    `os-harness/Core.py`, is refreshed through the copy's name and keeps
    that spelling (seen on APFS). On a case-sensitive volume the same rules
    make it a file the manifest does not name, with the copy created beside
    it (not run);
  - a umask that removes the owner's execute bit, such as `177`, leaves the
    executable copy without it, so every refresh rewrites it again (seen
    with umask `177`; `077` keeps the bit);
  - the look does not examine whether each folder can be written, nor the
    caller's umask: a folder that cannot be written, or a umask that removes
    the owner's write or search bit from new folders, ends the run after
    some copies have been written (each reported, and the failure naming the
    copy being written). Folders made for a copy whose write then failed are
    left, unusable under such a umask;
  - a copy with a second name outside the workspace keeps its bytes there,
    but its link count drops and its change time moves;
  - after a kill or a power loss the person runs it again; a
    `.new-workspace-refresh-` file may be left beside a copy.
- **Where the example's route has run.**
  - Homebrew Git 2.55.0 and Apple Git 2.54.0, on macOS, ran the archive
    probe: a plain repository, a linked worktree, a shallow clone, and long
    names.
  - Each ran the builds and the tests, `rev-parse` and `check_workspace.py`'s
    clone of the bundle included, when it came first on PATH: Homebrew Git
    2.55.0, and Apple Git 2.54.0 from the developer folder.
  - CI's Ubuntu job, with the Git of CI's Ubuntu image, ran the tests and
    built and checked a workspace with the example at `621cf89`.
  - The six rows of the desktop client's workflow (Linux x64 and arm64,
    macOS arm64 and x64, Windows x64 and arm64) at `6a75572`:
    - the client's build ran the bundle-building command from the checkout,
      and the bundle's SHA-256 was the same on all six and on the Mac above
      (Python 3.12.16 on the rows, 3.12.14 on the Mac);
    - each row built a workspace without and with the example from a copy of
      the installer's folder moved outside the checkout (the bundle route)
      and from the checkout (the repository route), and the two were the
      same file for file, the example at the pin;
    - the Git project_git chose: `/usr/bin/git` 2.56.1 on Linux, Homebrew's
      2.56.1 on macOS arm64, `/usr/local/bin/git` 2.55.0 on macOS x64, and
      Git for Windows 2.56.1 (its ucrt64 build on x64, clangarm64 on arm64).
  - The same six rows at `ef60806`, after the placeholders became stubs: the
    folder the same bytes on every row (90 entries), and every installer
    holding it whole, both AppImages included.
  - Git 2.45, the floor, did not.
  - Each command of a build took under 0.06 s, `rev-parse` included,
    against `project_git.py`'s 10 s deadline. The check's clone, `fsck`
    and `rev-parse` of the bundle took under 0.4 s together.
- **Windows: only the builds above have run.** That is the bundle-building
  command, and a build without and with the example into a target that did
  not exist, from the installer's folder and from a checkout. The rest is
  unrun there:
  - A rename there cannot replace a folder, so an existing empty target is
    removed just before the rename and made again if the rename fails. That
    is not one atomic step, and it has not run.
  - The link fallback has not run anywhere. On both Windows rows every
    build made its ten skill links as links (`linked` 10, `copied` 0).
  - With the example: its `.git` and files are read back by path, not by
    descriptor, so a swap there is not closed. `adopt` writes `\r\n` line
    ends there, so the `adopt` check cannot hold. Neither
    `check_workspace.py` nor this folder's tests have run there.
  - The refresh goes by path there too, and has not run on Windows.
