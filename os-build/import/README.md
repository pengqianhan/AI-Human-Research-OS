# The import kit

What makes the product repository, SuperResearch-OS, from one commit of this
repository, by the rule in [HANDOFF.md](../../HANDOFF.md) Decisions, row
"Product repository: contents and timing": the product repository takes only
what a person who clones it alone needs to build, test, and run the app and to
understand its architecture. Planning and history stay here: `HANDOFF.md`,
`os-build/` (this kit included), ADR-0001 to 0004, `CHANGELOG.md`, the
presentation, the screenshots, and every workspace file. The kit writes a plain
folder; it creates no repository and pushes nothing.

| File | What it is |
|---|---|
| [manifest.json](manifest.json) | Every tracked file's class with pinned counts (M and B go as copies, S as editions; R and Dv stay; W, the workspace, is what no entry names), the must-be-absent list, the files of this workspace's copy of the example that a rehearsal takes, the editions, and the rehearsal workspace |
| [export.py](export.py) | Writes the product tree from `--commit` into `--dest` |
| [import_check.py](import_check.py) | Checks a written tree against the commit and the manifest, reports relative links whose target did not come along, and searches it for personal data |
| [importkit.py](importkit.py) | Code the two scripts share |
| [editions/](editions/) | The product editions of the six split files, and the rehearsal section of `AGENTS.md` |
| [rehearsal-workspace/](rehearsal-workspace/) | The rehearsal workspace's stubs |

## Two modes

- **Default: the real import.** The M and B files and the editions, and
  nothing else: no `memory/`, `ideas/`, `inbox/`, `paper-wiki/`, skill links,
  or `projects-folder/index.md`. The example `nanochat_cpu` and its idea file
  come as M files, under `os-ui/workspace-template/examples/` (PR 9); this
  workspace's own `projects-folder/nanochat_cpu/` and
  `ideas/nanochat-cpu-baseline.md` are W files and stay.
  The `README.md` edition ends with a line naming this repository and the
  commit, read from the source's `origin` remote at run time
  (`--workspace-url` overrides it, `--no-workspace-url` names the repository
  without an address).
- **`--rehearsal-workspace`.** Adds a placeholder workspace at the root (the
  stubs, links to the five shipped skills, the stub wiki's `viz.html`, this
  workspace's copy of the example, `projects-folder/nanochat_cpu/` and its
  idea file, which the stubs name, and a section in `AGENTS.md` that says so),
  which the product's checks read before PR 9's stage 3; none of them reads a
  workspace at the root now. It is never imported.

`import_check.py` takes the same flag; without it a folder is checked as the
real import. Both scripts read the kit from the commit (default `HEAD`), so
commit the kit first, or pass `--kit-from-worktree` to both while iterating.

## What the check fails on, and what it reports

It fails when a tracked file is in no class or two, or a pinned count does not
hold; when the folder has a `.git`; when any path on disk, ignored files
included, is on the must-be-absent list or is a tracked R or Dv file, or, in
the real import, lies under a workspace root; when a file differs from its
tracked source or from the edition, stub, or generated file the kit gives in
that mode, or is missing; when a W path is present (in a rehearsal, other
than the example's copy, the stubs, and the links); and when an edition, stub, or
generated file has the content of a file that stays. Files the export did not
write are allowed where the product's `.gitignore` files ignore them.

It reports, without failing, each Markdown file whose relative links point
to something the export does not hold, by file and count (`--json` has the
targets). Those are for pull requests before the import, not for the kit.

`--patterns` names a file kept outside the export and the repository, one
`label<TAB>text` per line: the owner's names, email addresses, home folder,
and host names, derived at run time. Never commit it. The check prints files
and line counts only.

- The file holds every written form of each name, one line each: joined and
  spaced (a credit line writes a name with a space where a login joins it),
  with hyphen or dot where one is used, and in every other script the person
  writes it in. The search compares bytes line by line, folding ASCII case
  only, so it finds exactly the forms listed. It cannot see text inside images
  or compressed streams (a PDF's, an archive's), text in another encoding
  (UTF-16, escapes such as `\u…` or `&#…;`), a name broken across two lines,
  or a name in a script or spelling the file does not hold; a clean result
  covers the listed forms in plain text only.

## Rehearse

From the repository root, with the pinned Python, and every check below run
with a throwaway `HOME` (and `USERPROFILE`), `CODEX_HOME` and
`CLAUDE_CONFIG_DIR` unset:

```bash
py() { uv run --no-project --python 3.12 -- python "$@"; }
py os-build/import/export.py --rehearsal-workspace --dest <empty folder outside the repository>
py os-build/import/import_check.py --rehearsal-workspace --export <that folder> --patterns <file> --json <file>
```

None of the product's checks needs that workspace any more: the import
condition below runs every one of them on the default export, and makes the
disposable repository the lines that need one run in.

## The import condition

The import may happen, on the Human Owner's word, when the commands below run
to the end at the commit to import: `set -e` stops them at the first command
that fails. Run them in bash from the repository root with a throwaway `HOME`
(and `USERPROFILE`), `CODEX_HOME` and `CLAUDE_CONFIG_DIR` unset, and with `OUT`
naming an empty folder outside the repository and `PATTERNS` the file above.
`GIT` may name the Git to run (default: `git` on `PATH`). The commands also
write beside `OUT`: `$OUT-repo` and the other `$OUT-…` names below, none of
which may exist yet.

```bash
set -e
out=${OUT:?an empty folder outside the repository}
patterns=${PATTERNS:?the patterns file, outside the repository}
repo="$out-repo"
py() { uv run --no-project --python 3.12 -- python "$@"; }
g() { GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 "${GIT:-git}" -C "$repo" -c user.name=test -c user.email=test@example.invalid "$@"; }
py os-build/import/export.py --dest "$out"
py os-build/import/import_check.py --export "$out" --patterns "$patterns"
mkdir "$repo" && cp -R "$out/." "$repo"
g init -q -b main && g add -A && g commit -q -m "The export, committed as the import commits it"
py -I -B os-ui/workspace-template/new_workspace.py --build-example-bundle "$out-example.bundle"
(cd "$out" && ./verify.sh)
(cd "$out" && for s in paper-wiki-manager research-project-manager paper-search research-skill-installer; do
  py -m unittest discover -s "research-skills-hub/open-paper-skills/$s/scripts" -p 'test_*.py' || exit 1
done)
(cd "$out" && py -m unittest discover -s os-harness/tests)
(cd "$out" && py -m unittest discover -s os-ui/generator/tests)
(cd "$out" && py -m unittest discover -s os-ui/workspace-template/tests)
(cd "$repo" && py -I -B os-ui/workspace-template/check_workspace.py "$out-new-workspace-example" --example nanochat_cpu)
(cd "$repo/os-ui/frontend" && npm ci && npm run typecheck && npm run build && npm test)
(cd "$repo/os-ui/client" && npm ci && npx tsc --noEmit -p . && npm test && npm run build && node scripts/check-installer.ts)
(cd "$repo/os-ui/client" && node scripts/workspace-template.ts copy out/workspace-template "$out-template" && node scripts/workspace-template.ts compare "$out-template" "$out-template-builds")
(cd "$repo/os-ui/client" && npm run test:e2e)
left="$(g status --porcelain --untracked-files=all)" && [ -z "$left" ] || { printf '%s\n' "$left"; exit 1; }
py os-build/import/import_check.py --export "$out" --patterns "$patterns"
echo "import condition: met"
```

These are the steps of the product's `ci.yml` and the client's own, on the
default export. None reads a workspace at the export's root, which holds
none: `verify.sh` builds a new workspace without the example and checks it,
`check_workspace.py --example` builds one with the example, each under a
temporary folder, and the end-to-end suite builds the workspace it opens with
the template the client's build assembles (`out/workspace-template/`).

The lines that need a repository run in `$OUT-repo`, a copy of the export made
before anything runs in either, with one commit: a made-up identity given on
the command line, no remote, and Git reading no system or global
configuration, as the import's own commit is made from the export. The
export itself is never made a repository: the last check fails on a `.git`
there.

- The client's build assembles the workspace template the installer carries,
  the example's idea file among its files, and builds the example's bundle
  from the committed tree; the installer check's tests and the comparison read
  the template through `new_workspace.py`
  ([os-ui/client/README.md](../../os-ui/client/README.md), "The installer
  check"). The end-to-end suite runs that build.
- The frontend's line runs there too, so the client's build finds the
  frontend's packages in the same tree.
- The line before the last check fails, and lists them, when those lines left
  a file the product's `.gitignore` files do not ignore, or changed a tracked
  one. The last check sees the same for the lines run in the export.

**The example project.** Its check, `check_workspace.py --example`, runs in
the repository, where the example's commit is made from the committed tree,
as the product's `ci.yml` edition runs it on every pull request.

- In the plain export it would fail, by design, rather than skip: the
  example's commit is made from a repository's committed tree, or taken from
  a bundle, and a plain folder holds neither
  ([os-ui/workspace-template/README.md](../../os-ui/workspace-template/README.md),
  "The example").
- The `--build-example-bundle` line runs from this checkout's root, at the
  commit to import. It shows that the example there still makes the commit
  the manifest pins, and its bundle lands beside the export, not in it.
- The workspace template's own tests of the real example skip on the export,
  each with its reason.
