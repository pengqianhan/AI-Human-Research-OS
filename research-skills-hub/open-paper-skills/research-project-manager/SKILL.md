---
name: research-project-manager
description: Create, adopt, inspect, validate, update, sync, or archive Research Projects under `projects-folder/`. Use when asked to start a project from a template or promote an idea into a project, register a project folder that already exists or give a project its own Git repository, list the project portfolio or check that projects still match the template contract, change a project's stage, status, owner, priority, or next action, archive a project, rewrite the Active Projects table from project memory, or fix a `project contract` failure reported by `./verify.sh`.
---

# Research Project Manager

Manages the projects under `projects-folder/`. One rule carries the skill:
**the `## Snapshot` in a project's `PROJECT_MEMORY.md` is the source of its
state, and its row in the `## Active Projects` table of `memory/MEMORY.md` is
a projection of that Snapshot.** The script writes the row; a row is changed
by changing the Snapshot and running `sync`.

Run from the repository root unless you pass `--repo`. Below, `$S` stands for
`research-skills-hub/open-paper-skills/research-project-manager/scripts/manage_research_project.py`.

## Definitions

- **Project**: a directory directly under `projects-folder/` (never
  `templates/`) that contains `PROJECT_MEMORY.md`.
- **Registered**: the project has a row in the Active Projects table.
- **Unregistered**: a project without a row. **Phantom**: a row without a
  project. **Stray**: a directory under `projects-folder/` with no
  `PROJECT_MEMORY.md`. All three are `validate` errors.
- **Contract**: `assets/project-contract.toml` lists the required files, the
  Snapshot fields and the table column each one projects to, and the stage and
  owner vocabularies. Changing the project layout is an edit there plus the
  matching edit in the template; `validate` fails while the two disagree.

## Commands

```bash
python $S status                    # every project, its Snapshot, unregistered/phantom/stray
python $S status --json             # keys match os-ui state.json: portfolio, projects, unregistered_projects
python $S validate                  # all projects; exit 1 on any error (what ./verify.sh runs)
python $S validate my_project   # one project
python $S validate --absent-ok      # a project absent from this checkout but ignored here is a warning
python $S new my_project --from-idea ideas/my-idea.md \
    --owner human-led --stage probe --priority P1 --goal "One sentence on what the project proves."
python $S new demo --dry-run        # print the plan, write nothing
python $S adopt my_project --dry-run   # an existing project folder: row, bullet, ignore line, repository
python $S set my_project --stage develop --next-action "run round 3"
python $S sync                      # rewrite every row from its Snapshot
python $S archive my_project --status "results in paper/main.pdf"
```

## Workflow

### Start a project

1. When the project comes from an idea, locate its concept file under `ideas/`.
2. Run `new <Name> [--from-idea <idea.md>] [--template] [--owner] [--stage]
   [--priority] [--goal] [--origin]`. It copies the template, fills Project
   name, Started (today, linked to the idea), Owner, Stage, Priority, Goal, and
   Origin, sets the title of the copied `index.md` to the name and its summary
   to the goal, stamps the template line in the copied `AGENTS.md` with the
   template name and today, adds the portfolio row, adds a bullet under
   `# Projects` in `projects-folder/index.md`, and sets `status: promoted` plus
   a `project:` back-link in the idea's frontmatter. Names match
   `^[A-Za-z][A-Za-z0-9_-]*$`. Then the project becomes its own Git
   repository (see "The project's own repository").
3. Fill by hand what needs research judgement: the "Setup after copying"
   section of the copied `index.md` lists it (remaining Snapshot fields,
   `paper_skeleton.md`, `paper/main.tex`, and project-specific rules in
   `AGENTS.md`).
4. Run `validate <Name>`. Done when it reports no error. Empty Snapshot fields,
   an `index.md` still titled as the template (`index_title_is_template`), and
   an `AGENTS.md` without a dated template line (`template_sync_missing`) stay
   warnings until fixed.

### The project's own repository

`new` and `adopt` give a project its own Git repository, on branch `main`
with no commit: the `.git` a guarded `git init` writes, written by
`scripts/project_git.py` itself, so no Git runs `init` and none reads a
`.git` someone else planted where it is made. Git is still required and found
first through the guarded runner (Git 2.45 or later from an absolute `PATH`
entry; on macOS never the `/usr/bin/git` shim, which runs whatever its xcrun
cache in the temporary folder names, but the developer folder's own Git that
`xcode-select -p` names; no global config, template, or hook). When the
workspace root has a `.git`,
the line `/projects-folder/<Name>/` is written to its `.gitignore` first
(the file is created when missing), so the workspace never sees the
project's files; a failed init takes the line back. The first commit is the
Human Owner's, offered on Accept by `project-dispatch`.

- The repository is written only in a short-lived folder named
  `.research-os-init-…`, made beside the workspace folder (in the folder
  that holds it) and nowhere else: never in a temporary folder or one named
  by `TMPDIR`. Each entry is created exclusively, so a `.git` or an entry
  already in its way refuses the init, and never through a link where there
  are directory descriptors (Windows has none: there a link swapped in after
  a look is followed, and only the check afterwards refuses it). The new
  `.git` is moved in by one rename and taken only as a clean init writes
  it. A `.research-os-init-…` folder left beside the workspace after a
  crash or a kill is safe to delete.
- What that guards against: closed by construction against a project agent
  that can write the workspace and the temporary folders, because the
  repository is written only in a folder that agent cannot write, and no
  Git runs the init; the premise is that the folder holding the workspace is
  not one it can write. Conceded: a workspace kept directly in a folder such
  an agent can write (a temporary folder) is not covered; there it can change
  the new `.git` after the check, and on Windows, by swapping the private
  folder's `w` for a link before the write, have the whole `.git` written
  into the link's target, refused afterwards but left there (that it could
  make Git write an empty repository into another folder was shown against
  Git's init, which no longer runs). Such an
  agent can still read the private folder; under a macOS sandbox a
  descriptor it opened there gave it nothing its path rights did not (not
  run on Linux). Within the premise it can make an init fail, not pass. A program with the
  user's full file access needs no race and is out of scope.
- A root agent that cannot write the workspace's parent (a sandboxed one)
  gets the `note:` line instead of a repository: `new` still creates and
  registers the project, and `adopt <Name>` is run from a shell that can
  write that folder.
- Without a usable Git, `new` likewise creates and registers the project
  and prints one `note:` line; `adopt <Name>` gives it the repository once
  the cause is gone.
- Make projects in the main checkout. In a linked worktree the workspace
  ignores the new project, and its folder lives only in that worktree, so
  it goes when the worktree is removed.
- Not guarded: a workspace that sits inside another Git repository (the
  line and the tracked-files check concern the workspace root only), a
  workspace `.git/index` rewritten to hide tracked files from `adopt`'s
  check, and links in the template, which the copy follows.

### Adopt an existing project folder

`adopt <Name>` takes a folder under `projects-folder/` that holds
`PROJECT_MEMORY.md` (copied in, or made before this command existed) and
writes, in order: the ignore line, the repository (when the folder's `.git`
is a folder already, it only registers and runs no Git command in it), the
portfolio row as `sync` writes it, and the index bullet when missing. A
second run changes nothing.

1. Check the Write Lease first (`project-dispatch`'s `H sessions --json`): a
   `running` session in the project holds it; wait for it to end.
2. Run `adopt <Name> --dry-run`, then `adopt <Name>`.

It refuses, writing nothing: a name that is not an entry of
`projects-folder/` exactly as listed (case included); a `.git` file or link
in the project, a `.git` folder that fails Git's own repository test (a
regular `HEAD` holding a ref under `refs/` or a full object id, and
`objects/` and `refs/` folders it can search), one holding a `commondir` or
`gitdir` file, and a
`.git` in another case; and a workspace
repository that still tracks files under the folder (they are untracked
there first, a Human Owner decision) or whose index it cannot read (the
workspace's `.git` is a file, as in a linked worktree, or no usable Git is
found). `adopt` registers an existing repository as it is and does not
vouch for its config (a work tree set elsewhere, `bare`, hooks).

### Change project state

- `set` changes stage, status, owner, priority, next action, evaluator status,
  current question, goal, or origin: it rewrites the Snapshot bullet and
  re-projects the row in one step. Editing the Snapshot by hand is equally
  valid; run `sync` afterwards so the row follows. Write links in Snapshot
  values relative to the project directory; the projection rebases them for
  `memory/MEMORY.md` and `projects-folder/index.md`.
- Write the dated Progress Log line and any Key Decisions row yourself; the
  script only ever touches Snapshot bullets and portfolio rows.
- To bring a project up to a changed template, follow "Port template changes"
  in [projects-folder/templates/index.md](../../../projects-folder/templates/index.md).
- `archive` sets Stage to `archived`. The directory and the row stay, so the
  project remains navigable and the GUI keeps showing it. Deleting a project is
  a Human Owner git operation recorded in `HANDOFF.md`; there is no `remove`.

### Repair a validate failure

Each finding carries a code; the fix follows from it:

| Code | Fix |
|---|---|
| `unregistered`, `row_drift` | `sync` |
| `snapshot_missing_label` | add the labelled bullet from the template's Snapshot, then `sync` |
| `stage_vocabulary`, `owner_vocabulary` | `set --stage` or `set --owner` with a listed value |
| `phantom_row` | delete the row by hand, or restore the directory it names; a project that is its own repository and absent from this checkout is `project_not_in_checkout` under `validate --absent-ok` when `.gitignore` has its line. The line counts only while no `!` line follows it: after a `!` line is added below it, CI reports `phantom_row` for that project until `adopt <Name>` is run in the main checkout (it appends the line again) or the `!` line is moved above it |
| `stray_directory` | move the directory out, or give it a `PROJECT_MEMORY.md` |
| `idea_*`, `promoted_idea_without_project` | fix the idea's frontmatter: `status: promoted`, `project:` pointing at the project |
| `template_*` | edit the contract and the template together |

Warnings never fail `./verify.sh`.

## What `new` leaves to others

Agent directories (`.claude/`, `.agents/`) are created by
`research-skill-installer` on the first project-level install; the Python
environment by `uv-env` when code starts; evaluator-protection rules in
`.claude/settings.json` are per-project decisions; the script never commits.
Importing an external repository as a project is out of scope.

## Position in the OS

`validate` is the structural slice of the Project Integrity Gate defined in
`CONTEXT.md`: file layout, Snapshot fields, vocabularies, portfolio projection,
and idea back-links. Write Lease semantics are not implemented. `./verify.sh`
runs `validate` for every project, so run it before finishing any change under
`projects-folder/`. The read-only `os-ui` renders the same files this script
maintains; its "unregistered project" warning is the human's cue to have an
agent run `sync`.

## Guardrails

- Change a row through its Snapshot and `sync`; a hand-edited row is reported
  as `row_drift` and overwritten by the next `sync`.
- `sync` never deletes a row: phantom rows are reported, and removing one is a
  deliberate manual edit.
- `new` refuses an existing directory or one whose name differs only in
  case, a name outside the pattern (the whole name: a trailing newline
  too), a file without `type: Idea`, an idea already promoted to another
  project, a template copy that holds a `.git` in any case (the copy is
  removed), and a workspace `.gitignore` that is not one regular file of at
  most 1 MiB with a single name (a link, a hard link, a FIFO, or larger).
- Run `./verify.sh` after any command that writes.

---

_Original skill, Pengqian Han. Part of the AI-Human Research OS._
