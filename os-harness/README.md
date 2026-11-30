# Research OS Harness

The harness lets the Research OS hand a task to Claude Code or Codex and get a
structured, recorded result back. It runs the vendors' own CLIs, so each
turn uses the login you already have (a Claude Pro/Max or ChatGPT
subscription), not an API key. Decision record:
[ADR-0003](../docs/adr/0003-subscription-cli-harness.md).

## Goal

One uniform call runs one agent turn in one directory:

- Claude Code and Codex are driven through the same commands and the same
  event vocabulary.
- Every turn is billed to the CLI's own login, and the trace says so (`auth`).
- Every session can be resumed, and its full trace stays on disk for later
  review and reflection.

The root agent (the `project-dispatch` skill) and a human in a terminal both
use it as their building block. Out of scope: daemons, UIs, and parallel
scheduling.

## Commands

Run from the repository root with any Python 3.9+. There are no dependencies.

On macOS, `/usr/bin/python3` is a shim, the same file as `/usr/bin/git`, that
runs whatever program its xcrun cache in the temporary folder names, and a
project agent can write that folder. There, run the harness through uv, kept
to the Pythons it installed: `uv run --no-project --managed-python --python
3.12 -- python os-harness/harness.py check`, and so on (with
`UV_PYTHON_PREFERENCE` set, which uv refuses beside `--managed-python`, use
`--python-preference only-managed` in its place). Plain `uv run` is not
shim-free (observed with uv 0.12.13): when its search for a Python 3.12 reaches
`/usr/bin` before a match, uv runs `/usr/bin/python3`. With uv's default
settings that does not happen when 3.12 is one uv installed (`uv python install
3.12`) or a matching Python comes earlier on `PATH`; it does with a
`python-preference` of `system` or `only-system` (in a `uv.toml`, the working
folder's included, or `UV_PYTHON_PREFERENCE`) or `UV_NO_MANAGED_PYTHON`. The
switch does not cover a `--python` or `UV_PYTHON` naming a path, a `.venv`
in the working folder or a folder above it, the environment `VIRTUAL_ENV` or
`CONDA_PREFIX` names, or what `UV_PYTHON_INSTALL_DIR` holds: uv runs those
interpreters whatever they link to. With the switch uv uses no Python it did
not install: where none matches and it cannot download one, it fails where a
system Python would have run. Installing a Python is itself not shim-free:
whether uv does it by itself or through `uv python install`, it starts
`install_name_tool` by bare name, which in `/usr/bin` is the same shim, once
per install (observed with uv 0.12.13). `project-dispatch` documents the plain
form.

```bash
python os-harness/harness.py check
python os-harness/harness.py run --agent claude --cwd projects-folder/nanochat_cpu "Summarize the project status"
python os-harness/harness.py resume <session-id> "Now list the open questions"
python os-harness/harness.py sessions
python os-harness/harness.py show <session-id>
python os-harness/harness.py stop <session-id>
```

- `check` prints each CLI's version and login state.
- `run` starts a session and runs its first turn. It takes `--agent`
  (`claude` or `codex`), `--cwd`, `--mode`, and `--model`.
- `resume` runs the next turn of a session, keeping its agent, directory, mode,
  and model.
- `run` and `resume` also accept these options:
  - `--detach`: returns as soon as the turn is recorded, while a background
    worker runs it.
  - `--timeout SECONDS`: stops the turn after that long.
  - `--json`: prints one ASCII-escaped JSON event per line, for a calling
    program.

  A prompt of `-` is read from stdin. `resume` refuses a session whose turn is
  still running.
- `sessions` lists sessions with their status; add `--json` for machine
  output, including `last_result`. The status is one of:
  - `running`: a turn is in progress.
  - `ok` or `failed`: how the last turn ended.
  - `stopped`: the process running a turn died before the turn ended.
- `show` replays one trace. `stop` ends a running turn, including its CLI
  process, and records it as failed.

The exit status is:

- 0 when the turn succeeded.
- 1 when the turn failed.
- 2 when no turn could start: bad arguments, an unknown session, or a missing
  CLI.

## Permission modes

| `--mode` | Claude Code | Codex | Use for |
|---|---|---|---|
| `read-only` | `--permission-mode dontAsk` | sandbox `read-only` | questions and reviews |
| `workspace` (default) | `--permission-mode acceptEdits` | sandbox `workspace-write` | editing files in `--cwd` |
| `full` | `--permission-mode bypassPermissions` | sandbox `danger-full-access` | trusted directories that need shell commands |

The two agents do not behave identically in each mode:

- **Claude.** In `read-only` and `workspace` mode, anything that would need
  approval, including shell commands, is refused. The final `done` event lists
  refused tools under `denied`. Use `full` when the agent must run code.
- **Codex.** Every mode runs with `approvalPolicy: "never"`. If Codex asks for
  approval anyway, the harness declines and records a `declined` event.
- **Codex on Windows.** The `read-only` and `workspace` modes need Codex's
  Windows sandbox. When it is not ready, the turn fails within seconds and
  names the sandbox status, instead of stalling on the first tool call. Finish
  the sandbox setup in Codex, or use `full`.
- **Codex home.** The sandbox state and the login belong to the Codex home the
  harness inherits. Orca, for example, sets `CODEX_HOME` to its own managed
  directory, and that directory's sandbox can be unready while `~/.codex` is
  ready.

## Subscription login

The harness removes `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` from the
child environment, so Claude Code falls back to its own login. It also
removes the variables that a parent Claude Code session sets for its own
process tree, so the harness also works from inside a Claude Code session.

Each turn's `started` event records `auth`:

- `subscription` for a Claude login with no API key, or a ChatGPT login for
  Codex.
- Otherwise the key source, together with a `warning` event.

Codex's `started` event also records the account's `plan`.

## Session traces

Each session is one JSONL file in `os-harness/sessions/`. Git ignores it. Set
`OS_HARNESS_SESSIONS` to use another directory.

- The first line is the session header: `id`, `agent`, `cwd`, `mode`, `model`,
  `created`.
- Each turn then adds a `prompt` record followed by its events, each stamped
  with `turn` and `time`.

| Event | Fields | Meaning |
|---|---|---|
| `started` | `native_id`, `model`, `auth`, `plan` | the vendor session is ready |
| `text` | `text` | a complete assistant message |
| `tool` / `tool_result` | `name`, `input` / `ok`, `output` | a tool call and its outcome (output is clipped to 2,000 characters) |
| `warning`, `declined`, `rate_limit` | `message`, `request`, `info` | things a caller should know |
| `done` | `ok`, `result`, `error`, `native_id`, `duration_ms`, `usage`, `denied`, `cost_usd` | the turn ended; always the last event |

`native_id` is the vendor's own session or thread id. `resume` passes it back,
and it also locates the vendor's full native log:

- Claude: `~/.claude/projects/`
- Codex: `$CODEX_HOME/sessions/`

The `prompt` record holds `text` and `pid` (which tells a running turn from a
stopped one), and both it and the `done` record hold `git`, below.

## Repository state

Each turn records the state of the Git repository at its `--cwd` twice: in its
`prompt` record before the agent starts, and in its `done` record after the
agent's process has ended. That holds for both agents and for every way a
turn ends: finished, failed, interrupted, and the `done` record `stop` writes
for a worker it had to kill. [git_state.py](git_state.py) reads it. **The
read never writes**: it runs no `init`, `add`, `commit`, `stash`, `config`, or
ref update, and `--no-optional-locks` keeps even the index's stat refresh from
being written. Nobody commits on a turn's behalf; the record only says what
was left uncommitted.

`git` is one of two shapes:

```json
{"head": "<full hash>", "branch": "main", "changed": ["a.txt", "d.txt"], "untracked": ["notes.txt", "data/"],
 "counts": {"changed": 2, "untracked": 2}, "truncated": false}
{"reason": "no-repository"}
```

- `head`: the full hash of `HEAD`'s commit, or `null` when there is no commit
  yet.
- `branch`: the branch `HEAD` names, or `null` when detached.
- `changed`: every tracked path `git status` reports as staged or unstaged,
  deletions and unmerged paths included. With no commit yet, that is every
  path the index holds, since it is compared with the empty tree.
- `untracked`: paths neither tracked nor ignored. An untracked folder is one
  entry, `name/`, not its files.
- `counts`: the true number of each. Each list keeps its first **100** paths in
  Git's order; `truncated` is true when either list was cut.

The reasons, a fixed set:

| `reason` | When |
|---|---|
| `git-not-found` | No `git` in an absolute `PATH` entry outside the turn's folder and this workspace (on Windows only `git.exe` or `git.com`). On macOS `/usr/bin/git` is never run, since it is a shim that runs whatever program its xcrun cache in the temporary folder names: the read runs `<xcode-select -p>/usr/bin/git` in its place (one absolute path, a regular executable outside the turn's folder and this workspace), and there is none on a Mac without the Command Line Tools, whose `/usr/bin/git` is a stub that opens an install dialog when run |
| `git-too-old` | Git older than 2.45, the Code view's floor |
| `no-repository` | `<cwd>/.git` does not exist. Only `<cwd>/.git` counts: a project without its own `.git` never records the enclosing workspace's commit |
| `git-file-or-link` | `<cwd>/.git` is a file (a linked worktree or a submodule checkout points elsewhere with `gitdir:`), a link or junction, or not a folder |
| `refused` | `.git` has a `commondir` (another repository's config and refs) or an `info/attributes`, which could pick a filter that would run while status compares the working tree |
| `timed-out` | the read passed its deadline |
| `failed` | Git failed or printed what the reader does not expect, or the read itself broke. Git's stderr goes to the harness's log (a detached turn's `sessions/<id>.log`), never into the record |

**Time.** One deadline of 5 s bounds the whole read: on macOS the
`xcode-select -p` lookup, `git --version` (once per process), `rev-parse
--show-object-format`, `status`, and `symbolic-ref` when status prints
`(detached)`, since a branch may be named that. A Git still running at the
deadline is killed with its process group and reaped within 2 s more; a pipe
a child of Git still holds open does not hold the read, since the group is
killed even after its leader exits and the read ends by the deadline and that
grace. A process that Git's child started in a session of its own is not in
the group and keeps running after the read; under the guards Git starts no
program, so only a Git named by the trusted `PATH` could start one. So a read adds at most 7 s before the prompt
record, and as much again before the `done` record: 14 s a turn at worst,
outside the turn's own `--timeout`. An ordinary project's read takes tens of
milliseconds. A failed read never fails the turn.

**The guards** are the Code view's (`os-ui/frontend/server/codeGit.ts`),
ported to `status`, and named beside each line in `git_state.py`:

- Explicit `--git-dir` and `--work-tree`, never discovery.
- No global or system config and no `GIT_*` variable from the environment;
  `--no-lazy-fetch` and `protocol.allow=never`, so no transport starts.
- On macOS the `/usr/bin/git` shim is never run (the `git-not-found` row
  above), and no variable that picks the program behind the Git found reaches
  it or the `xcode-select` probe (`DEVELOPER_DIR`, `SDKROOT`, `TOOLCHAINS`,
  `xcrun_*`, `DYLD_*`, `LD_*`). The desktop client's Code view and Settings
  check hold this rule too (`os-ui/client/src/main/codeView.ts` `findGit`,
  `codeGit.ts` `gitEnv`), knowing the shim by device and inode rather than by
  its path and real path.
- Nothing the repository holds runs a program: no hook (no index write, and
  `core.hooksPath` pointed nowhere), no `core.fsmonitor`, no `.gitattributes`
  from the working tree, index, or `HEAD` (`--attr-source` with the empty
  tree, `core.attributesFile` and system attributes off), so no filter, and no
  Git started in a nested repository (`--ignore-submodules=all`).
- Line-ending conversion off, long paths on for Git for Windows.

**The twin.** [research-project-manager's project_git.py](../research-skills-hub/open-paper-skills/research-project-manager/scripts/project_git.py) reimplements these guards for a project's `git init` and one read of the workspace's index, since a skill cannot import the harness; a change to the guards here is made there too. Both find Git by the same rule, the macOS shim included, drop the same variables, and run Git with the same deadline rules. The lookup alone (`find_git`, `developer_git`, and the dropped variables, not the read's other guards) is reimplemented in [the generator](../os-ui/generator/generate.py) and [paper-search's paper_search.py](../research-skills-hub/open-paper-skills/paper-search/scripts/paper_search.py), the scripts the desktop client starts that run Git; a change to the rule is made in each.

**What a hostile `.git/config` can still do.** It cannot run a program or
write through this read: every key that names one is overridden on the
command line, which beats an `include` or `includeIf` file too. It can make
the read fail (a broken file) or time out (an include or `core.excludesFile`
naming a FIFO), read a file it names as config or as ignore rules, and make
the record wrong: `core.ignoreStat`, ignore rules, or index flags can hide
changes. Before a `full` turn this concedes nothing more, since that agent
gets a shell in the same folder; the guards matter for the `read-only` and
`workspace` turns, whose agent may write `.git` but not run it, and for the
read after such a turn.

**Limits.** The user's global config is not read, so neither are a
`core.excludesFile` it names nor its Git LFS filter: a file only that list
hides shows as untracked, and an LFS file whose stat changed shows as
changed. Git's default ignore file, `~/.config/git/ignore` (or under
`$XDG_CONFIG_HOME`), is still read. `--ignore-submodules=all` leaves a
nested repository's changed commit out of `changed`. A path is kept whole, so
a record holds at most 100 entries of at most 8 KiB in each list (an entry
longer than that fails the read): about 1.6 MB at worst, against a few
kilobytes for an ordinary project. A `.git` swapped between the checks and
Git's own reads is not caught. A turn's prompt record is written after the
first read, so for up to 7 s a second turn in the same folder is not yet
refused.

## Using a different CLI build

`OS_HARNESS_CLAUDE` and `OS_HARNESS_CODEX` override the command. Each takes a
path or a JSON list. For example, this runs a newer Codex without changing the
global install:

```bash
export OS_HARNESS_CODEX='["npx", "-y", "@openai/codex@latest"]'
```

On Windows, use the full path that `where npx` prints, such as
`C:\\Users\\<you>\\AppData\\Roaming\\npm\\npx.cmd`.

## Tests

```bash
python -m unittest discover -s os-harness/tests            # offline: fake CLIs and temporary repositories, ~30 s
OS_HARNESS_LIVE=1 python -m unittest os-harness/tests/test_live.py   # real CLIs, small quota use
```

The live tests run three turns per agent:

1. The agent replies `pong`.
2. A resumed turn recalls `pong`.
3. The agent writes a file.

They accept these variables:

- `OS_HARNESS_LIVE_CLAUDE_MODEL`: the Claude model (default `haiku`).
- `OS_HARNESS_LIVE_CODEX_MODEL`: the Codex model (default: Codex's own).
- `OS_HARNESS_LIVE_MODE=full`: runs every turn in full mode, for machines where
  Codex's Windows sandbox is not set up.

## Limitations

- **One process per turn.** Each turn starts a fresh CLI process: about 2 s of
  startup for Claude, and more for Codex through `npx`. A `--detach` worker
  lives only for its turn. There is no long-lived process and no daemon.
  Detached output is logged to `sessions/<id>.log`.
- **One turn per session at a time.** Running two turns of the same session
  concurrently is not guarded against.
- **Whole messages only.** Assistant text arrives as complete messages, not
  token streams. Codex sub-agent threads are left out of the trace.
- **Model and CLI must match.** A model that is too new for the installed CLI
  fails the turn and shows the vendor's error. Update the CLI, or pass
  `--model`.

## Design notes

The adapter layering follows alphaXiv OpenResearch (MIT): one adapter per
vendor, each launching its official CLI in headless mode, with events
normalized into one vocabulary. The code is a small reimplementation in
Python; none of it was copied.

Protocol details come from two sources:

- The installed CLIs: `claude --help`, and `codex app-server
  generate-json-schema` for codex-cli 0.142.4.
- Live runs on 2026-09-26, with Claude Code 2.1.283 and codex-cli 0.157.1.
  One of them showed that `claude --resume` replays the previous turn's init
  and result before the new turn's messages, so the adapter treats a result as
  final only when nothing follows it.
