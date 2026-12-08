# SuperResearch OS Desktop Client

A desktop app for macOS, Windows, and Linux that opens the
[os-ui](../README.md) app on your Research OS folder, with everything the
dev server offers — the root agent and project agent conversations, the
Paper Wiki's reading status, and the Papers panel — and the Skills page's
disable and enable, which only the desktop app offers, without a terminal,
`bash`, or `./os-ui/start.sh`. It keeps the snapshot fresh by itself
and notifies you when an agent turn ends.

The plan and settled design are in [DESIGN.md](DESIGN.md); the decision record
is [ADR-0005](../../docs/adr/0005-desktop-client.md). The repository's plain
files stay the only research state: the app stores nothing but its own
settings, and removing it leaves the OS unaffected.

## What you need

| | Needed for | Get it |
|---|---|---|
| A workspace: a Research OS folder, which holds `AGENTS.md`, `os-harness/harness.py`, and `os-ui/generator/generate.py` | everything | **New workspace…** makes one; **Open a workspace…** opens one you have |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | the snapshot and every script (it fetches the pinned Python) | recommended; without it a system Python ≥ 3.11 is used, and New workspace needs 3.12 or later |
| [Claude Code](https://docs.claude.com/en/docs/claude-code/setup) or [Codex](https://developers.openai.com/codex/cli), logged in | agent conversations | at least one |
| Git 2.45 or later | projects, runs, new workspaces, and the Code tab's Changes | required |

**Settings** (bottom of the left navigation, or **Help → System and
Prerequisites**) checks each of these and links to the installer of anything
missing. It also shows the Git name and email your commits would carry, read
from your global Git configuration (the app never sets them), with the two
`git config --global` lines to set them when they are not.

## Install

There are no published releases (DESIGN.md §0). Get an installer from a run of
the [Desktop client workflow](../../.github/workflows/desktop.yml) (Actions →
Desktop client → a run → Artifacts), or build one yourself (below).

- **macOS** (`SuperResearch-OS-<v>-mac-arm64.dmg` for Apple silicon, `-x64` for
  Intel): drag the app to Applications and open it. The build is ad-hoc
  signed, not notarized, so macOS blocks the first launch: open
  **System Settings → Privacy & Security** and click **Open Anyway**. If macOS
  says the app is damaged, run
  `xattr -dr com.apple.quarantine "/Applications/SuperResearch OS.app"` once.
- **Windows** (`SuperResearch-OS-<v>-win-x64.exe`, or `-arm64`): run the installer
  (per user; you can choose the folder). It is unsigned, so SmartScreen may
  warn: **More info → Run anyway**.
- **Linux** (`.deb` or `.AppImage`, x64 or arm64): on Ubuntu and Debian prefer
  `sudo apt install ./SuperResearch-OS-<v>-linux-amd64.deb`, which also installs an
  AppArmor profile so Chromium's sandbox works on Ubuntu 24.04. The AppImage
  needs `libfuse2` (`sudo apt install libfuse2t64` on Ubuntu 24.04), then
  `chmod +x` and run it.

## First start

1. Open **SuperResearch OS**. On first start it shows **Start with a
   workspace**: **New workspace…** makes one in a folder you choose (with the
   example project `nanochat_cpu` while its box is ticked), and **Open a
   workspace…** opens one you have (the folder containing `AGENTS.md`).
2. A folder you open is confirmed once: the app runs that folder's scripts
   (the snapshot generator now; os-harness and skill scripts when you use
   them). A workspace the app made itself opens without that question.
3. **Home** appears once the snapshot is generated (the first run may take a
   minute while uv downloads the pinned Python).

Make another workspace with **File → New Workspace…** (Ctrl/Cmd+N); switch
folders with **File → Open Workspace…** or **Open Recent**.
**View → Regenerate Snapshot** (Ctrl/Cmd+Shift+R) refreshes on demand; the app
also refreshes when the files the app reads change, when you come back
to the window, and every five minutes. **View → Notify When Agent Turns End**
switches notifications off. A web or mail link (in a paper note, for example)
opens in your browser only after you confirm its address. Closing the window quits the app; a running agent
turn keeps going and shows up again on the next start.

An app opened from Finder, the Dock, or a desktop launcher does not see your
shell's settings, so on macOS and Linux the client reads your login shell's
environment once at start (PATH, `OS_HARNESS_*`, `CODEX_HOME`, proxies). On
Windows, set such variables as user environment variables.

## Develop and build

Run from `os-ui/client` (Node 22.18+; the build installs the frontend's
packages on first use). Building also needs, unlike running the app:

- [uv](https://docs.astral.sh/uv/getting-started/installation/), with the
  pinned Python already installed (`uv python install "$(cat ../../.python-version)"`):
  the build never downloads one and uses no other Python;
- Git 2.45 or later, in a checkout whose `HEAD` holds the example project at
  `os-ui/workspace-template/examples/nanochat_cpu/` (a clone of this
  repository does).

Both serve the workspace template the installer carries (below). A build
that misses one stops with one line that names it.

```bash
npm ci
npm start                 # build, then start the app (it opens no workspace by itself: below)
npm test                  # unit tests (node --test); a file fails, named, after 10 min (see ../frontend/README.md, Tests)
npm run typecheck
npm run test:e2e          # Playwright end-to-end on a workspace it builds (after npm run build); on Linux: xvfb-run -a npm run test:e2e
npm run package           # installers for this OS into release/
npm run package:dir       # unpacked app only (fast)
```

A development run opens a workspace as an installed app does, never the
checkout it runs from: the folder given as `npm start -- --workspace <folder>`,
else the one in `OS_CLIENT_WORKSPACE`, else the folder opened last. With none
it shows **Start with a workspace**; a folder opened there with **Open a
workspace…** is the one later starts open.

Per-OS installers: `npx electron-builder --mac dmg --arm64` (or `--x64`) on
macOS, `--win nsis --x64` (or `--arm64`) on Windows, `--linux deb AppImage
--x64` (or `--arm64`) on Linux, each after `npm run build`. macOS and Windows
installers can only be built on their own OS.

`npm run build` writes `out/`: the os-ui frontend build (`out/renderer/`), the
main process (`out/main.cjs`, bundled with the shared endpoints in
[../frontend/server](../frontend/server/)), the preload, each bundled plugin's
manifest from [../frontend/plugins](../frontend/plugins/) (`out/plugins/`;
the build fails if one is missing), the icon from
[docs/brand](../../docs/brand/README.md), and the workspace template
(`out/workspace-template/`). At start the app logs the plugins it loaded
(`plugins: paper-wiki`) and any it could not, as `ERROR` lines.

The workspace template is a source that
[new_workspace.py](../workspace-template/README.md) makes a workspace from,
with no repository: every file the command opens to build one with and
without the example, at its own path, and the example's bundle, built by this
checkout's `new_workspace.py --build-example-bundle` through uv with the
pinned Python ([scripts/workspace-template.ts](scripts/workspace-template.ts)).
That is a Python of the pinned version chosen by uv, normally uv's managed
one. uv is started from a new empty folder outside the checkout (real paths
compared), with `--no-config` and without `VIRTUAL_ENV` and `CONDA_PREFIX`
in its environment, so a `.venv` at the checkout's root does not choose it.
A `.venv` in a parent of the temporary folder, or `UV_PYTHON_PREFERENCE`, can
still choose another Python of that version.
The installer carries it beside `app.asar`, as `workspace-template/` in the
app's resources folder, since Python reads no file inside an asar
(`extraResources` in [electron-builder.yml](electron-builder.yml)).

electron-builder copies a folder through one walker that drops every file
named `.gitkeep` or `.DS_Store`, whatever the patterns say (`WALKER_DROPS` in
[scripts/check-installer.ts](scripts/check-installer.ts) names the source
line), and the AppImage target copies the whole app folder through it a second
time into its stage (`app-builder-lib/out/targets/appimage/appImageUtil.js`,
lines 24 and 59), past anything `extraResources` could add. That copy makes no
empty folder, adds read for everyone and execute for group and others where
the owner has it, and `mksquashfs -all-root` makes root the owner. So the
template holds no file with either name (its three `.gitkeep` placeholders
come as stubs: [../workspace-template/README.md](../workspace-template/README.md),
"What is copied"), and since a template folder with no file would not survive
an AppImage, the manifest must never rely on one.

### The installer check

It catches files that reach the installer by mistake; it does not look
inside the app's JavaScript bundles, and it trusts code the build runs.

`node scripts/check-installer.ts`, after `npm run build`, holds `out/` and
the packaging config to the files Git tracks and to their places. CI's
required job runs it with its tests
([test/checkInstaller.test.ts](test/checkInstaller.test.ts)), and every row
of the desktop workflow runs it right after its build. What it holds:
**bundles are held by place; every other file in `out/` is a file Git
tracks, byte for byte, or the example's bundle.** Held by place means the
check sees that the file is where a bundle belongs and does not read it. The
bundles are `main.cjs` and `preload.cjs` (and their maps, which the package
leaves out), `renderer/index.html` and the files under `renderer/assets/`,
and each plugin's `site/main.js` where Git tracks its `site/main.ts`. "Git
tracks" means the index (`ls-files -s`); on CI's checkout that is the
commit. Node starts uv and nothing else; what Git tracks comes through the
check's Python, by `project_git.py`'s guarded Git (read-only), as
`check_workspace.py` reads it, and the probe keeps only the paths it needs
before it decodes them. A source with no `.git`, or no Git by that rule,
fails the check with one line; it never skips.

- **`out/`** holds exactly the names the build writes, each of its kind, and
  `plugins/` exactly the bundled plugins. `icon.png` is the tracked
  `docs/brand/app-icon.png`; every other file of `renderer/` is the tracked
  file at the same path under `os-ui/frontend/public/`; every other file of
  `plugins/<id>/` is the tracked file at the same path under
  `os-ui/frontend/plugins/<id>/`. An untracked or ignored file on disk is no
  source, and neither is a tracked file's unstaged edit: an untracked file
  of `public/` that the build copies into `out/renderer/` fails, and so does
  a Windows checkout with `core.autocrlf=true`. The build removes the dev
  server's `state.json` and `paper-wiki/` copy from `out/renderer/`, so those
  ignored caches pass. vite copies all of `public/` into `out/renderer/`, so
  anything named `assets` or `index.html` directly under the checkout's
  `os-ui/frontend/public/` would land in a bundle place, where the check does
  not read: the check fails on it with one line, tracked or not.
  No file in `out/` is a link, has a second name (a hard link), or is named
  `.gitkeep` or `.DS_Store`; and no link may sit under the checkout's
  `os-ui/frontend/public/` or a plugin's `site/`.
- **`out/workspace-template/`** holds exactly the files `new_workspace.py`'s
  own reader (`read_plan` and `read_source`) needs to build a workspace with
  and without the example, each with the source's bytes and executable bit
  (the bit is not compared on Windows, where neither Node nor Python reports
  one) and the bytes Git tracks at its path, and the bundle; no link and
  nothing else. None of those files may be named `.gitkeep` or `.DS_Store`:
  the line says why and to deliver it as a stub instead. The reader runs in
  a Python of the pinned version chosen by uv, which the check starts as the
  build does (above): from a new empty folder outside the checkout, real
  paths compared, with `--no-config` and without `VIRTUAL_ENV` and
  `CONDA_PREFIX`; a `.venv` in a parent of the temporary folder, or
  `UV_PYTHON_PREFERENCE`, can still choose another Python of that version.
  The check does not depend on which one runs it, because the reader's code
  is the checkout's and the example's commit id is pinned. The check imports
  nothing from the
  assembler ([scripts/workspace-template.ts](scripts/workspace-template.ts)):
  its hash, its lookup of uv and of the pin, and its paths are its own. Both
  it and the build run `os-ui/frontend/plugins/bundled.ts` (the bundled
  plugins' list) and this checkout's `new_workspace.py`.
- **`electron-builder.yml`** holds only keys the check knows, at every
  level, read by a strict reader of the YAML the file uses. The keys that
  would add to the package (`extraFiles`, `asarUnpack`, `extends`,
  `directories.app`, `extraMetadata`, a per-platform `files` or
  `extraResources`) fail by name. `files` sources are only `out/…` and
  `package.json`, with the template kept out of `app.asar`; `extraResources`
  is exactly the template's folder. `artifactName`, the output folder, the
  build-resources folder, the icon, `asar`, and `publish` (a plain `null`)
  are pinned, and no other string holds a `${` macro (electron-builder
  expands `${env.X}` from the environment).
- **Beside `electron-builder.yml`**, nothing electron-builder reads with no
  key naming it exists: `resources/` (it takes installer files from it by
  name), `app/` or `www/` (it packages either in place of this folder when it
  holds a `package.json`), and `electron-builder.env` (its command line loads
  it into the environment of what it starts).
- **`package.json`**'s `scripts` are exactly today's (a new one, such as a
  `postbuild`, runs with npm and could write into `out/`); it has no `build`
  key, no dependencies, and neither `react-scripts` nor `electron-webpack`
  (electron-builder would extend the configuration with its preset).
- **What was packaged**, on each row of the
  [desktop workflow](../../.github/workflows/desktop.yml) after electron-builder
  (`check-installer.ts packaged release`, then `installers release <scratch>`):
  the unpacked app's resources folder, then the same folder inside each
  installer the row built, opened under the runner's temporary folder (the
  `.deb` with `dpkg-deb`, the AppImage with its own `--appimage-extract`, the
  `.dmg` attached read-only with `hdiutil`, the NSIS `.exe` and the app
  archive inside it with 7-Zip). Each holds `app.asar` (whose header lists no
  `out/workspace-template`), `workspace-template/` held to the expected files
  as above, and beside them only what the OS's table in the script names for
  that form, each with what it is and each required one there:
  `apparmor-profile` in the unpacked app and the `.deb` (optional in an
  AppImage only: the deb target writes it while the AppImage copies, in
  parallel), `elevate.exe` on Windows, `icon.icns` and Electron's empty
  `*.lproj` locale folders on macOS. An installer it cannot open, or a kind
  of installer the row should have built and did not, fails.

What it trusts, and what it does not see:

- **It is a check against mistakes, not against code written to defeat it.**
  It runs in the build's own job and loads the same commit's code, so
  anything that runs code during the build or the check (a build script, a
  module either imports such as `bundled.ts`, npm or uv configuration, the
  Python environment uv chooses, the toolchain) can write the checkout,
  the check, or its inputs before the check reads them. What would close
  that is a separate job on a fresh checkout that takes `out/` as an
  artifact; it is not built (an option put to the Human Owner). The
  repository is public, so every tracked file CI's checkout holds is already
  public, and `human/private/` is ignored and never in CI: the check is
  about what the product ships, not a confidentiality barrier.
- **It answers**, for every file in `out/` that is not a bundle: is it the
  file Git tracks at the path it comes from, byte for byte; for every
  bundle: does it sit in its place; and for the packaging config and
  `package.json`: can they put anything into the installer but `out/`'s app
  files and the template? It does not say what a bundle holds.
- **What stays open.** The contents of `main.cjs`, `preload.cjs`,
  `renderer/index.html`, `renderer/assets/`, and each plugin's
  `site/main.js`: an import of a file outside `os-ui/` passes, and so does a
  build script that writes into one of those places. So does a stale,
  untracked `site/main.js` left in a plugin whose tracked `site/main.ts` is
  deleted on disk: the build copies it, and it sits in its place. Code that runs during
  the build or the check, from the commit itself or from the toolchain a
  lockfile names (vite, esbuild, electron-builder), is trusted not to work
  against the check: such code can change what the check reads, the check
  itself included, and a change that also edits the check, its tests, or the
  workflow steps that run it is not caught by them. A `-c.<key>=` override
  that a command line in a workflow or a script passes to electron-builder
  is not read; on the desktop rows, the check of what was packaged sees what
  it puts into the resources folder or the template, but not a file put
  elsewhere in the app (`extraFiles` lands beside the executable), nor what
  `app.asar` holds besides the template's absence.
- **The assembled folder is as trusted as the app's own code.** Whoever can
  write the installed app's resources can already replace `main.cjs`.
  Nothing here defends that folder after install.
- **The source is trusted as for a build.** The manifest's path rules and
  `read_source`'s refusals apply unchanged, because the command itself reads
  the assembled folder. A file with uncommitted edits in the checkout goes
  into the template with them, as into a workspace built there
  ([../workspace-template/README.md](../workspace-template/README.md),
  Limits), and the check then fails: it holds each template file to the
  tracked one too. `\r\n` line ends from a Windows checkout with
  `core.autocrlf=true` fail it the same way. The desktop workflow turns
  `core.autocrlf` off before its checkout on Windows, so every row's
  installer carries the committed bytes, and both template steps print a
  bytes-only digest that is the same on every row.

Useful variables:

| Variable | Effect |
|---|---|
| `OS_CLIENT_WORKSPACE` | open this folder (also `--workspace <dir>`) |
| `OS_CLIENT_USER_DATA` | keep settings and the log elsewhere (tests) |
| `OS_CLIENT_LOG_STDERR=1` | copy the log to stderr |
| `OS_CLIENT_E2E_EXECUTABLE` | run the E2E suite against a packaged app (`release` = the unpacked one in `release/`) |
| `OS_CLIENT_E2E_NO_SANDBOX=1` | tests only: start Electron with `--no-sandbox` (automatic as root) |
| `OS_CLIENT_E2E_DEREFERENCE=1` | tests only: the E2E suite's workspace with its skill links replaced by copies of what they point at, as `new_workspace.py` writes them where links cannot be made |
| `OS_CLIENT_E2E_TRACE=<file.zip>` | tests only: write a Playwright trace of the main E2E suite; the trace holds the whole launch environment, so keep it private and never upload one |

The log is `<userData>/logs/main.log` (**Help → Show Log File**): where the
environment came from, which Python is used, generator failures, turn
endings, and each New workspace run (its command line, its outcome, and the
command's stderr, such as Git's messages) — never prompts, keys, or file
contents.

New workspace ([DESIGN.md](DESIGN.md) §4: the page after the Welcome page,
and **File → New Workspace…**'s dialog) runs the
template this build assembles, `out/workspace-template/`, as the installer's
copy is run. With uv, `uv python find --no-project --no-config --system
<pin>` names the pinned Python and the app starts that file itself: no
`.venv` in its start folder or above chooses it. The find carries no switch
that keeps uv to the Pythons it installed, so when uv has none of the pin it
runs each `python3.12`, `python3`, and `python` on `PATH` to ask what it is
(on a Mac that includes `/usr/bin/python3`, the shim), and the file one names
is started if it passes the app's checks (not the shim, not a virtual
environment's). On Windows it also looks in the registry (PEP 514; uv's own
help for `uv python` says "On Windows, the registry is also searched for
Python executables"), so a registered Python of the pin is named and nothing
is fetched, whatever `PATH` holds; that is reasoned from uv's documentation,
not run. That is conceded under the Decisions row "macOS `/usr/bin`
shim: uv" in the AI-Human-Research-OS repository's `HANDOFF.md` ("No switch",
on the Human
Owner's word); [DESIGN.md](DESIGN.md) §5 records the switch that was built
and withdrawn, and why. Only when uv answers "No interpreter found" (matched
on uv's words with uv's colour removed, since your `FORCE_COLOR` or
`CLICOLOR_FORCE` colours uv's stderr even into a pipe; the log has it
without uv's colour; not every terminal escape code is removed) does
`uv python install` fetch it at Create; a fetch that fails says "uv could not
fetch Python 3.12. Check your internet connection, then try again.", and an
older uv that does not know a flag ends as "did not start", with the reason
in the log. What still steers which Python runs, from your own environment,
as seen with uv 0.12.13 on a `PATH` of scratch folders: `PATH` (which uv
runs; without uv, which Python; and the Pythons uv asks when it has none of
its own); `UV_PYTHON_INSTALL_DIR` (where uv's own Pythons are); and
`UV_PYTHON_PREFERENCE` (`only-system` passes over uv's own and asks each
Python on `PATH`; `only-managed` asks none of them), `UV_NO_MANAGED_PYTHON`
(as `only-system`), and `UV_CONFIG_FILE` (read despite `--no-config`; its
`python-preference = "only-system"` as the variable). `UV_ENV_FILE` does
not (only `uv run` read it).

The folder you choose is pinned when you choose it: the real path of the
folder that holds it is taken then and kept by the app. Create refuses a
folder whose parent has changed since (a link put there, say), and what opens,
and is remembered in Open Recent, is that pinned parent joined with the name
you chose, never the path the command printed. A folder renamed into place,
at the name or at its parent, is still not seen.

A run outlives a reload of the window. The main process keeps the last run's
record until the next Create starts: going, with what its progress line is
worded from (the example or not, uv with the pin, the last step), then its
outcome; the bridge's `newWorkspaceRun()` (no arguments, the app's top frame
only) returns it. A page that loads while a run is going shows New workspace
by itself (the page after Welcome, or the dialog over an open workspace),
once the page's ask for the record answers, and the form follows the run
from its own first draw, with its controls off (the dialog's Escape and
Cancel too) until the run ends, or the record, asked once more, says
nothing is going or cannot be read. One that loads after a run that
failed shows that failure, with Show log, whenever New workspace is opened,
until you choose another folder or Create again; it shows it by itself only
if no page has been given that failure yet: if the page that ran the Create
showed it, a later load does not. While a run is going nothing else opens a
workspace: File → Open Workspace…, Open Recent's items, and Welcome's Open a
workspace… are disabled, and the main process refuses them, the bridge's
`chooseWorkspace()`, and a second launch's folder (the log names each
refusal). A known limit: an open already past its last check still
finishes. Without uv, opening a workspace waits for a Python version check;
a Create that starts during that wait runs while the other workspace opens,
the reloaded page follows the run, and the run's own workspace, if made,
opens after and wins.

Which Python New workspace runs, by what is on the machine (Git and the app's
files present; "shown by" says what shows each row: a real uv here, offline,
in a whole Create or, for a Python on `PATH` with none of uv's own, in a
scratch run of the find; the unit tests' fake uv; reasoning from another
row; for Windows's registry, reasoning from uv's documentation alone; or,
for your own preference, reasoning from uv's help and the fake uv, not run).
The last two rows are not among the sixteen combinations: a Python in the
Windows registry, and your own `UV_PYTHON_PREFERENCE=only-system` (or
`UV_NO_MANAGED_PYTHON`), which the app passes on as it is:

| uv | uv's own Python 3.12 | Python 3.12+ on PATH | network | Python row | ready | blocker | Create | shown by |
|---|---|---|---|---|---|---|---|---|
| present | there | there | up | ok · uv with Python 3.12 (.python-version) | yes | none | find names uv's own Python 3.12; the build runs | reasoned |
| present | there | there | down | ok · uv with Python 3.12 (.python-version) | yes | none | find names uv's own Python 3.12; the build runs | run |
| present | there | not there | up | ok · uv with Python 3.12 (.python-version) | yes | none | find names uv's own Python 3.12; the build runs | reasoned |
| present | there | not there | down | ok · uv with Python 3.12 (.python-version) | yes | none | find names uv's own Python 3.12; the build runs | run |
| present | not there | there | up | ok · uv with Python 3.12 (.python-version) | yes | none | find: none of uv's own, so it runs the Pythons on PATH (on Windows, those in the registry too) to ask and names one; no fetch; the app starts it if its checks accept it; the build runs | reasoned |
| present | not there | there | down | ok · uv with Python 3.12 (.python-version) | yes | none | find: none of uv's own, so it runs the Pythons on PATH (on Windows, those in the registry too) to ask and names one; no fetch; the app starts it if its checks accept it; the build runs | run |
| present | not there | not there | up | ok · uv with Python 3.12 (.python-version) | yes | none | find: no Python 3.12 anywhere (uv's "No interpreter found", matched with uv's colour removed); uv python install fetches 3.12; find names it; the build runs | test with the fake uv |
| present | not there | not there | down | ok · uv with Python 3.12 (.python-version) | yes | none | fetch-failed: "uv could not fetch Python 3.12. Check your internet connection, then try again." | test with the fake uv |
| absent | there | there | up | ok · /path/to/python3 (uv not found) | yes | none | the app starts that Python itself (-I -B); the build runs | reasoned |
| absent | there | there | down | ok · /path/to/python3 (uv not found) | yes | none | the app starts that Python itself (-I -B); the build runs | reasoned |
| absent | there | not there | up | missing · uv not found and no Python 3.11+ on PATH | no | no-python | not offered; refused before start (no-python) | reasoned |
| absent | there | not there | down | missing · uv not found and no Python 3.11+ on PATH | no | no-python | not offered; refused before start (no-python) | reasoned |
| absent | not there | there | up | ok · /path/to/python3 (uv not found) | yes | none | the app starts that Python itself (-I -B); the build runs | reasoned |
| absent | not there | there | down | ok · /path/to/python3 (uv not found) | yes | none | the app starts that Python itself (-I -B); the build runs | test with the fake uv |
| absent | not there | not there | up | missing · uv not found and no Python 3.11+ on PATH | no | no-python | not offered; refused before start (no-python) | reasoned |
| absent | not there | not there | down | missing · uv not found and no Python 3.11+ on PATH | no | no-python | not offered; refused before start (no-python) | test with the fake uv |
| present | not there | not there; a Python 3.12 in the Windows registry | up or down | ok · uv with Python 3.12 (.python-version) | yes | none | find: none of uv's own and none on PATH, but on Windows uv also looks in the registry (PEP 514) and names the registered one; no fetch; the app starts it if its checks accept it; the build runs | reasoned from uv's documentation, not run |
| present | there or not | not there | up | ok · uv with Python 3.12 (.python-version) | yes | none | with your own UV_PYTHON_PREFERENCE=only-system (or UV_NO_MANAGED_PYTHON): find passes over uv's own and finds none on PATH; uv python install fetches 3.12; find passes over it again; did-not-start | reasoned from uv's help and the fake uv, not run |

"Not there" for a Python on `PATH` means none of 3.12 or later: with uv, an
older one there is asked and passed over, as none; without uv, a Python 3.11
there is `old-python` instead, and a 3.10 or older counts as none. The check
before Create downloads nothing and runs no find, so with uv it says ready
even when Create will have to fetch. A fetch's first real run is CI's
(`desktop.yml`, "New workspace's real fetch at Create"). Without uv, the
Python that starts is the first `python3` (then `python`) in an absolute
`PATH` entry, never the macOS `/usr/bin` shim, run once with `--version` to
check it is 3.12 or later: the app itself runs that program, as it runs Git
and uv from `PATH`. With uv, uv's find asks the Pythons on `PATH` the same
way when it has none of its own, the shim included; `PATH` is trusted for all
three. A Git whose version cannot be read is an error in Settings, and New
workspace is not offered for it.

The Git name and email in Settings are read in a new empty folder the app
makes inside its own folder for the read, with that folder (its real path) as
Git's ceiling, so a `.git` in the app's folder is not read; the folder is
removed afterwards, also when a read fails or times out. Control and
bidirectional-control characters are removed from the two values before they
reach the page; a value of nothing else reads as not set.

Its unit tests (`test/newWorkspace.test.ts`) make one
real workspace in their own temporary folder, below a planted `.venv` that
must not run, so `npm test` needs uv with its own Python of the pin (`uv
python install "$(cat ../../.python-version)"`; a Python of the same version
that uv did not install does not count, and the test never fetches one), or,
without uv, a system Python 3.12, and Git 2.45 or later, as building does.
That test gives its children `UV_PYTHON_PREFERENCE=only-managed` (the app
sets no such switch), so uv's find never runs a Python on the test's `PATH`,
which is not the test's own and on a Mac holds the shim. The real fetch,
"real fetch at Create on a CI runner", is skipped unless
`NEW_WORKSPACE_REAL_FETCH=1`, and with it refuses to run anywhere but a CI
runner; `desktop.yml` runs it alone on every row. It gives its children
`UV_PYTHON_PREFERENCE=only-managed` too, with an empty install folder, so a
runner's Python on `PATH` cannot answer the find and the fetch runs.

The end-to-end suite opens a workspace it builds itself, with the example,
in a new folder under the temporary folder: the build's
`out/workspace-template/` (so `npm run build` first), whose
`new_workspace.py` it runs with `-I -B` and a throwaway home; with no
repository beside that template, the example comes from its bundle. The
suite reads no workspace of the checkout: what its cases need beyond a new
workspace they write into the built one. From the checkout it reads only
product files: the stand-in agents in `os-harness/tests/`, the plugins'
fixtures, the Paper view's vendor list, and the pin; and one S1 case checks
that the checkout's three markers exist, so that its Welcome shows a
development run not falling back to the checkout it runs from. That build,
and the end-to-end cases that Create, need uv's own Python of the pin in the
folder `uv python dir` names in the suite's environment (or
`UV_PYTHON_INSTALL_DIR`); without it they fail by name rather than skip. The
suite pins itself to uv's own Python, and gives the app's find a `PATH` of
one empty folder, so that its cases do not depend on what a row has on
`PATH`; these are the suite's own arrangements, not a switch in the app. Its
case with no Python of uv's own (the refused fetch) also gives that launch
`UV_PYTHON_PREFERENCE=only-managed`, on every row: an empty `PATH` does not
keep uv's find from a Python in the Windows registry. The other cases that
Create have uv's own Python of the pin, which uv's default preference names
first.

## Check it on your machine

The cloud session that built the client verified Linux x64, and `desktop.yml`
builds and tests every OS on CI runners (DESIGN.md §15). No runner has your
agent logins or a first open on a real desktop, so on each of your machines:

- [ ] The app opens the workspace you opened last (with none, the Welcome
      page below) and shows **Home**: the root-agent bar, a card for each
      project, and the snapshot time at the bottom of the left navigation.
- [ ] **The Welcome page.** Start once with no folder (for a packaged app, a
      new user account or the app's settings file moved aside): **Start with
      a workspace**, **New workspace…** and **Open a workspace…**, and the
      prerequisite rows with no Folder row and Claude Code and Codex reading
      "Checked once a workspace is open.". **Open a workspace…** on a folder
      you have not opened before asks whether to open it.
- [ ] **New workspace.** **New workspace…**, then **Choose…**: the system's
      folder chooser, titled "Choose a folder for the new workspace", where
      you can make a new folder. The field shows the path and cannot be
      typed into. Leave the example ticked and **Create**: "Starting
      Python…", then "Making the example's repository…" and "Copying
      files…"; the window then opens the new workspace on **Home** with
      `nanochat_cpu`'s card, and no question about opening it. Send a short
      message in `nanochat_cpu`'s conversation: "on <hash> · clean".
- [ ] **New workspace without the example**, from **File → New
      Workspace…** (Ctrl/Cmd+N) over the open workspace: a dialog with the
      workspace's own rows; untick the example, choose an empty folder, and
      **Create**: **Home** says "No projects yet. Ask the root agent to start
      one, for example: …".
- [ ] **What New workspace refuses or warns about.** **Choose…** a folder
      that holds a file: "This folder is not empty…", and **Create** stays
      disabled. Choose a new folder inside a Git repository: "This folder is
      inside the Git repository at …", and **Create** stays enabled; a new
      folder in a temporary folder (`/tmp` on macOS and Linux): "This folder
      is in a temporary folder, where other programs can write. A folder only
      you use is safer.", and **Create** stays enabled. On macOS or Linux,
      choose a new folder inside a folder you cannot write
      (`chmod a-w <folder>`), then **Create**: "SuperResearch OS cannot write
      to this folder: Permission denied." and **Show log**, which shows
      `main.log` in the file manager.
- [ ] **Without Git** (or with Git older than 2.45): on the Welcome page
      **New workspace…** is disabled with "Git is needed for projects and
      runs. Install it, then Check again." (or "Git <v> is too old: …") and
      **How to install**, while **Open a workspace…** still works.
- [ ] **Settings** (left navigation, or **Help → System and Prerequisites**):
      Python and at least one agent are `ok`; Claude Code and Codex show your
      logins. **Git** reads "needed for projects, runs, and new workspaces:
      version 2.45 or later" with its version and path. **Git name and
      email** shows yours, as your commits carry them; without them it reads
      `not set` with the two `git config --global` lines and **Copy the two
      lines** (paste: the two lines). **Check again** reads them again.
- [ ] **Home → Open conversation**: a short question to the root agent gets an
      answer from your own login; **Close conversation** folds it back into
      the bar.
- [ ] A project card (or **Projects**, or the project under **Quick access**)
      opens its workspace. **Overview** shows the project; the conversation on
      the left lists that project's sessions under **Conversations**, and
      collapses to a thin strip and back. The tabs are **Overview**, **Idea**,
      **Code**, **Skeleton**, **Assets**, **Paper**.
- [ ] **A turn's commit lines.** Send a short message in a project's
      conversation and read the turn: under its "model · login" line, the
      commit it started on ("on c4d4a85 · clean", "on c4d4a85 · 3 changed,
      1 new", "no commit yet", "not a Git repository", or "Git not found");
      after "done · … s", the commit it ended on ("ended on c4d4a85 · …").
      Click the short hash, then paste: the full hash.
- [ ] **The Code view.** In a project's workspace, click the **Code** tab:
      - **Files** lists the project's `Code/` folder on the left; click a
        folder to open it and a file to read it on the right (it says
        "read-only"). A file that is not text, or larger than 32 MiB, says so
        instead.
      - Click **Changes**: the project's commits appear, newest first (with no
        Git history it says "No history to show"; if Git is missing or too
        old it says so and points to **Settings**). Click a commit: its
        changed files and a diff of the first one appear; click another file
        to see its diff.
      - Click a line of a file, or a commit, or a line of a diff: a dark bar at
        the bottom names it and, for a line or a commit, shows the start of
        its text and how long it is, with **Ask the agent about this**.
      - Click **Ask the agent about this**: the conversation opens (if it was
        collapsed) with a small chip above the input naming what you chose
        and how many lines it carries, the cursor in the input, and the hint
        "click a reference to see exactly what is sent". The chip's text is
        not shown yet.
      - Click the chip: under the chips, exactly what will be sent before
        your message appears ("Sent before your message, exactly:"); when it
        is long, a line under it says how long it is and that it scrolls.
        Click the chip again to close it. Nothing is sent until you press
        Send.
      - Click the chip's **×**: it goes away.
- [ ] **The Skeleton view.** In the `nanochat_cpu` workspace, click the
      **Skeleton** tab:
      - A card shows the paper's working title, thesis, audience, and
        research question, with its status (*draft*). Under it, **Claims and
        evidence** lists C1 to C5, each *verified*; below that, the rest of
        `paper_skeleton.md` is folded by section, each with its line and how
        many entries it holds.
      - Click C2: on the right, its evidence as the skeleton states it, the
        file it names (`Code/results/summary.json`), and the study that uses
        it (*Main result*). The dark bar at the bottom names the claim's
        line, `paper_skeleton.md:116 · claim C2`, with the start of the row
        and its size.
      - Click **Ask the agent about this**: a chip appears above the
        conversation's input and, under it without a click, the exact text
        that will be sent: the claim's row as written in the file, link
        addresses and `|` included. Nothing is sent until you press Send;
        remove the chip with its **×**.
      - Open a section (**Experiments**, say) and click a row or a line: the
        bar names that line and the section.
      - Make the window narrower until the evidence column on the right goes:
        the evidence of the claim you clicked opens under its row instead.
      - Ask the agent to change C5's status from `verified` to `weak` in
        `paper_skeleton.md`, then click **Reload**: C5 shows *weak* and the
        count says 4 verified. Ask it to change the status back to
        `verified`, click **Reload** again, and check C5 is *verified*, so
        the project is as it was.
- [ ] **The Assets view.** In the `nanochat_cpu` workspace, click the
      **Assets** tab. Nothing here changes a file.
      - **Figures** (`Figs/`) shows the two training-curve pictures as cards;
        **Reference runs** (`Baselines/`), **Results** (`Code/results/`),
        and **Datasets** list their files, each with its size, and the four
        datasets of `Code/README.md`'s Data section, each marked *listed*.
        The two files of `Baselines/openresearch-demo/` that its `README.md`
        describes have that description under their name.
      - Click a figure: on the right it appears large, with its size and
        where it is used (`Code/README.md:131` or `:150`). The dark bar at
        the bottom names its path, `Figs/…`.
      - Both figures are drawn without a click, and no panel shows "The
        agent gets this name: …". That sentence appears only when the name
        the agent gets differs from the path (a character that could be
        misread, written as `⟨U+…⟩`, or a path over 200 characters); a
        picture that would freeze the view shows **Show** and why instead.
      - Click `training_metrics.csv` under **Results**: its first rows, and
        "First 20 of 943 rows"; the size line says how many rows it has.
        Click `summary.json`: its first 40 lines, and the lines of
        `paper_skeleton.md` and `Code/README.md` that name it.
      - Click a dataset (`karpathy/climbmix-400b-shuffle`): what
        `Code/README.md` says about it, its address as text, and "Listed in
        `Code/README.md:208`"; the bar names that line and the dataset.
      - Select any of them and click **Ask the agent about this**: a chip
        appears above the conversation's input and, under it without a
        click, the exact text that will be sent, `About <the path or line>`.
        Nothing is sent until you press Send; remove the chip with its **×**.
      - Make the window narrower until the preview column goes: the preview
        then sits above the list.
- [ ] **The Idea view.** In the `nanochat_cpu` workspace, click **Idea**: the
      questions, experiments, results, and claims of `nanochat_cpu` as boxes
      in columns, joined by coloured lines. Click a node: its full text, its
      links, and what it points to appear above the map. Ask about it: a chip
      appears, and nothing is sent until you press Send. **Reload** in its bar
      reads `idea_graph.md` again; the view writes nothing. A project made
      from the template starts with an empty table, drawn as
      **0 nodes · 0 links**; a project with no `idea_graph.md` says
      **No idea file to draw** and shows the header line an agent writes.
- [ ] **The Paper view.** In the `nanochat_cpu` workspace, click the **Paper**
      tab:
      - The paper appears as pages, like a PDF reader, read-only. The bar
        above it says **Page 1 of 4** and **Fit · …%**.
      - Click **›** (next page) and **‹** (previous page): the page number
        changes and the view moves to that page. Scroll with the mouse or
        trackpad: the page number follows.
      - Click **+** and **−**: the pages get bigger and smaller (the label
        shows a percentage); **Fit width** makes a page as wide as the view
        again. Make the window narrower or wider: in Fit width the pages
        follow.
      - Drag across some text of the paper, as you would to copy it: the text
        is highlighted and the dark bar at the bottom names it, for example
        `paper/main.pdf p. 1 · Setup` (the page, and the section it is in),
        with the start of the selected text and its size under it.
        Click **Ask the agent about this**: a chip appears above the
        conversation's input, and under it, without a click, the exact text
        that will be sent. Nothing is sent until you press Send.
      - **Read that text before you press Send.** A PDF can hold text you do
        not see on the page (white on white, hidden, or a font that shows
        other letters than it stands for), and selecting across it quotes it
        too. The bar and the composer show what will really be sent; if it
        holds words you did not select, remove the chip.
      - Switch to **Overview** and back to **Paper**: you are on the same page.
      - With the agent (or by hand), rename `paper/main.pdf`, then click
        **Reload**: the view says the paper has not been built yet and offers
        `paper/main.tex` to ask about. Rename it back and click **Try again**:
        the paper is back.
- [ ] **Paper wiki**: a paper's Status buttons appear and change the note's
      `status:` line.
- [ ] **Skills** (left menu, between **Paper wiki** and **Plugins**): the page
      looks as before, with a green "Skills Hub · bundled plugin" line above the
      title. Type `filetree` in the search box and click the card
      **filetree-simple**: its details slide in from the right, and the
      shading covers the Skills area but not the left menu.
      Click **Home** in the left menu, then **Skills** again: the details are
      still open. Under **Installs**, click **disable** beside `repo-claude`:
      it says *working...*, then *disable* again (the open details keep the old
      word, as before; the mockup showed *enable* at once). Close the details
      and open them again: the button now says *enable*. Click **enable** to put
      it back. Click **Copy install command** and paste into a text editor: the
      command shown. Quit and reopen while on Skills: the app comes back on
      Skills.
- [ ] **Regenerate** at the bottom of the left navigation ends with "Snapshot
      updated".
- [ ] **Collapse** shrinks the navigation to icons. Quit and reopen: the app
      comes back on the page and project you left, with the same panels
      collapsed.
- [ ] With the window in the background, a finished turn shows a notification.
- [ ] macOS: Open Anyway works; Windows: the installer and Start-menu entry
      work; Linux: the `.deb` starts from the application menu.

If something fails, **Help → Show Log File** and send `main.log` along with
what you saw.

## Layout

```text
os-ui/client/
  DESIGN.md              # plan and settled design
  TESTER.md              # the sheet a tester gets with an installer
  electron-builder.yml   # packaging targets per OS
  scripts/build.mjs      # frontend build + esbuild bundles → out/
  scripts/workspace-template.ts  # assembles out/workspace-template/; the rows' probes
  scripts/check-installer.ts     # the installer check
  src/main/              # main process: index.ts wires the modules
  src/preload/           # window.osDesktop bridge
  src/shared/            # IPC channel names
  test/                  # unit tests (node --test)
  e2e/                   # Playwright end-to-end tests
```
