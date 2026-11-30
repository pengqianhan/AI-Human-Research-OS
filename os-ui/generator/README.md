# os-ui/generator

Read-only Python scanner (standard library only, uv-managed) that walks this
repository and writes `os-ui/frontend/public/state.json` per the schema in
[`../DESIGN.md`](../DESIGN.md) Section 2. It never modifies repository content
and never runs `git commit`. Its two Git reads (`rev-parse HEAD`, the last 15
commits) find Git by the harness's rule ([`git_state.py`](../../os-harness/git_state.py)
`find_git`, reimplemented in `generate.py`): absolute `PATH` entries outside the
workspace, and on macOS never the `/usr/bin/git` shim, the developer folder's
Git in its place. Without one, `repo_head` is null and the activity has no Git
entries, with the warning a missing `git` gave.

## Commands

```bash
cd os-ui/generator
uv run python generate.py            # generate state.json once, then validate
uv run python generate.py --watch    # foreground dev tool: re-generate every
                                      # 2s when a source file changes; Ctrl-C to stop
```

`state.json` is gitignored (see `../.gitignore`) — it is a cache, not a
source of truth. Missing or unparseable repository sections become `null` or
`[]` rather than invented data; warnings go to stderr. Validation checks the
generated schema and repository invariants without pinning the changing skill
catalog to a fixed item count. A workspace with no projects yet is valid: an
Active Projects table in `memory/MEMORY.md` with zero rows is a warning, not a
failure. A missing `memory/MEMORY.md`, or one without that table, still fails.

## Tests

From the repository root, standard library only:

```bash
uv run --no-project --python 3.12 -- python -m unittest discover -s os-ui/generator/tests
```

Each case builds a workspace in a temporary folder and runs the generator
there with a throwaway `HOME`. From this checkout they copy only
`generate.py` and the skills installer's script and target table.
