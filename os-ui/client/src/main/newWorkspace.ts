/**
 * New workspace in the main process (os-build/step3-split-and-git.md §6 S2;
 * README.md, "New workspace"): the app runs the installed template's
 * new_workspace.py (os-ui/workspace-template/README.md) into the folder its own
 * chooser returned, and opens the result without the trust question.
 *
 * - The template is the installer's `workspace-template/` beside app.asar, or
 *   `out/workspace-template/` in a development run (scripts/build.mjs).
 * - The Python, with uv: `uv python find --no-project --no-config --system
 *   <pin>` names a file and the app starts that file itself with `-I -B`.
 *   `--system` passes over every virtual environment, so a `.venv` in the
 *   start folder or any folder above it does not choose it (a real-build test
 *   plants one). No switch keeps the find to uv's own Pythons (the Decisions
 *   row "macOS `/usr/bin` shim: uv"): when uv has none of the pin, find runs
 *   each python3.12, python3, and python on PATH to ask what it is, the macOS
 *   shim included, and on Windows looks in the registry too (uv's own help
 *   for `uv python`; reasoned from it, not run); the file it names is what
 *   starts, if it passes the checks here. The file is refused if it is the
 *   macOS shim or a virtual environment's (a `pyvenv.cfg` beside it or one
 *   folder up). Only when find
 *   answers "No interpreter found" (its words, matched with uv's colour
 *   removed) does `uv python install --no-config --no-bin --no-registry
 *   <pin>` fetch it (a failure is `fetch-failed`); a usage error from an
 *   older uv is `did-not-start`. uv's find and fetch get the children's
 *   environment as it is. Without uv, a system Python of 3.12 or later. It
 *   starts
 *   in a new empty folder under the app's own `userData`, never inside a
 *   workspace, the checkout, or the system's temporary folder, with no
 *   `VIRTUAL_ENV` or `CONDA_PREFIX` in its environment. What still steers it:
 *   README.md, "New workspace".
 * - The chosen folder's facts carry F's rule (C, a warning only): the folder that
 *   will hold it lies in a workspace or in a temporary folder, where other
 *   programs can write. It never refuses: the command decides.
 * - When a folder is chosen, the real path of its parent is pinned (kept here,
 *   with the folder).
 * - Before anything starts: one run at a time; a folder the chooser returned;
 *   the template whole and its pin a version; a Git, refused when its version
 *   cannot be read (`git-unreadable`, with the Settings row's own detail) or is
 *   below 2.45 (the Git this app's lookup finds; the command looks again for
 *   its own); the folder as it is now, refused with the command's own codes
 *   (`no-parent`, `not-a-folder`, `not-empty`), never stricter than the
 *   command, or with the app's `bad-place` where those would misname it (the
 *   volume's root, a folder that would hold it but cannot be looked at, a
 *   link at the chosen name) or when its parent's real path is no longer the
 *   pinned one; and a Python.
 * - The command's events are read as they come, each line capped. The outcome
 *   is its last `done` or `failed`: a `done` counts only with exit status 0 and
 *   a target whose real path, taken here, is the pinned parent joined with the
 *   chosen name; with no terminal event the program did not start (or was
 *   stopped).
 * - What opens, and then joins Open Recent so its trust question is skipped
 *   (design §5.8 f), is this process's own string for it, the pinned parent
 *   joined with the chosen name, never the command's. A run that opens
 *   nothing sends its outcome last as progress (`ended`), for a page that
 *   follows it.
 * - The run's record (runRecord) is kept here from its Create until the next
 *   Create starts, however often it is read: going, with the facts a page
 *   words its progress from (the example or not, uv with the pin or a system
 *   Python, the last step), then its outcome, and whether a page was given
 *   that. A page asks for it when it loads, so a reload during a run follows
 *   the run, and one after it shows the outcome; a failure only while its
 *   folder is still the one chosen. While a run is `going`, index.ts refuses
 *   every other way of opening a workspace.
 * - On quit during a run, the quit is held (holdQuit) until stop() resolves:
 *   wait for the run, then SIGTERM, then wait more than the command's Git
 *   deadline before SIGKILL (the template's README, "Git"). That run opens
 *   nothing, whenever it ends: a workspace it made stays where it was made
 *   (`made-while-quitting`). A quit with no run going marks nothing, and a
 *   later Create is a new run.
 *
 * Electron-free: index.ts gives it the dialog, the opener, and the log.
 */
import { spawn as nodeSpawn } from "node:child_process";
import type { ChildProcess, SpawnOptions } from "node:child_process";
import { existsSync, lstatSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, isAbsolute, join, sep } from "node:path";
import { gitEnv, parseGitVersion } from "../../../frontend/server/codeGit.ts";
import { processRunner, shimFor } from "../../../frontend/server/process.ts";
import type { IsShim } from "../../../frontend/server/process.ts";
import type {
  CreateFailure,
  CreateOutcome,
  CreateProgress,
  CreateRequest,
  FolderChoice,
  FolderFacts,
  FolderRule,
  NewWorkspaceRun,
  RunFacts,
} from "../../../frontend/src/lib/desktop.ts";
import { WORDS as PREREQ_WORDS } from "../../../frontend/src/lib/prerequisites.ts";
import { findGit } from "./codeView.ts";
import { choosePython, isExecutableFile, runnerProbe, which } from "./python.ts";
import type { Exists, Probe } from "./python.ts";
import { missingMarkers } from "./workspace.ts";

/** The template's folder in the installer's resources (electron-builder.yml, extraResources) and in out/ (build.mjs). */
export const TEMPLATE_FOLDER = "workspace-template";
/** The command, below the template's folder (its own place decides its source root: the template's README). */
export const SCRIPT = ["os-ui", "workspace-template", "new_workspace.py"] as const;
/** The example the checkbox adds: the manifest's `example.name` (a test holds them equal). */
export const EXAMPLE_NAME = "nanochat_cpu";
/** The Git the command refuses below (project_git.py's MIN_GIT). */
export const GIT_FLOOR: readonly [number, number] = [2, 45];
/** The system Python accepted when uv is not found: the command is written for 3.12. */
export const PYTHON_FLOOR: readonly [number, number] = [3, 12];
/** A pin is a version and nothing else: uv would run a path given in its place (DESIGN.md §5). */
export const PIN = /^3\.\d{1,3}(\.\d{1,3})?$/;
/** The start folders' prefix, under userData. */
export const START_PREFIX = "new-workspace-start-";
/** One event line, and all of stdout: the command's events are a few hundred bytes each. */
export const LINE_CAP = 64 * 1024;
export const STDOUT_CAP = 4 * 1024 * 1024;
/** stderr lines copied to the log, and each line's length there. */
export const STDERR_LINES = 200;
export const STDERR_LINE_CAP = 500;
/** Quitting during a run: wait for it; then SIGTERM and wait past the command's 10 s Git deadline; then SIGKILL. */
export const QUIT_WAIT_MS = 30_000;
export const TERM_WAIT_MS = 12_000;
/** After the program exits, how long its pipes may stay open (a grandchild holding them) before they are let go. */
export const CLOSE_WAIT_MS = 5_000;

/** The template's folder: beside app.asar when packaged, else beside the bundled main.cjs (out/). */
export function templateFolder(packaged: boolean, resourcesPath: string, mainDir: string): string {
  return packaged ? join(resourcesPath, TEMPLATE_FOLDER) : join(mainDir, TEMPLATE_FOLDER);
}

/** Whether `rel` below `root` is a regular file reached with no link at it or at a folder on the way. */
function plainFile(root: string, rel: readonly string[]): boolean {
  try {
    for (let i = 1; i < rel.length; i++) {
      if (!lstatSync(join(root, ...rel.slice(0, i))).isDirectory()) return false;
    }
    return lstatSync(join(root, ...rel)).isFile();
  } catch {
    return false;
  }
}

/** The template's script and pin, or null when either is missing, a link, or the pin is not a version. */
export function readTemplate(template: string): { script: string; pin: string } | null {
  if (!plainFile(template, SCRIPT) || !plainFile(template, [".python-version"])) return null;
  let pin: string;
  try {
    pin = readFileSync(join(template, ".python-version"), "utf8").trim();
  } catch {
    return null;
  }
  return PIN.test(pin) ? { script: join(template, ...SCRIPT), pin } : null;
}

/** The nearest folder at or above `dir` that holds a `.git` entry, by looking (no Git runs), as the command's note finds it. */
export function enclosingRepository(dir: string): string | null {
  for (let at = dir; ; at = dirname(at)) {
    try {
      lstatSync(join(at, ".git"));
      return at;
    } catch {
      // not here
    }
    if (dirname(at) === at) return null;
  }
}

/**
 * The temporary folders F's rule warns about (C, chosen by the Human Owner on 2026-12-02): this process's
 * os.tmpdir(), the children's TMPDIR, and, off Windows, /tmp and /var/tmp. Compared by real path.
 */
export function temporaryRoots(env: NodeJS.ProcessEnv, platform: NodeJS.Platform): string[] {
  const roots = [tmpdir(), env.TMPDIR, ...(platform === "win32" ? [] : ["/tmp", "/var/tmp"])];
  return roots.filter((root): root is string => typeof root === "string" && root !== "");
}

/** Whether `dir` is `root` or below it; without regard to case where the file system usually ignores it. */
function isInside(dir: string, root: string, platform: NodeJS.Platform): boolean {
  const fold = (path: string) => (platform === "darwin" || platform === "win32" ? path.toLowerCase() : path);
  const [d, r] = [fold(dir), fold(root)];
  return d === r || d.startsWith(r.endsWith(sep) ? r : r + sep);
}

/**
 * F's rule, C: a warning, never a refusal, about the folder that will hold the new workspace (its parent, by real
 * path) when another program may write it. Inside a workspace (a folder above holding the three markers, whose
 * agents can write it) comes first, since its sentence names that workspace; then inside a temporary folder. It sees
 * only these two kinds of place.
 */
export function placeRule(parentReal: string, tempRoots: readonly string[], platform: NodeJS.Platform): FolderRule | null {
  for (let at = parentReal; ; at = dirname(at)) {
    if (missingMarkers(at).length === 0) return { code: "inside-workspace", path: at, blocks: false };
    if (dirname(at) === at) break;
  }
  for (const root of tempRoots) {
    let real: string;
    try {
      real = realpathSync.native(root);
    } catch {
      continue; // not on this machine
    }
    if (isInside(parentReal, real, platform)) return { code: "temporary-folder", path: real, blocks: false };
  }
  return null;
}

/** Where F's rule looks: the temporary folders, and the platform for comparing paths. */
export interface Places {
  tempRoots: readonly string[];
  platform: NodeJS.Platform;
}

/** The errors of looking at the chosen name that mean the folder holding it cannot be searched. */
const UNSEARCHABLE = new Set(["EACCES", "EPERM"]);

/**
 * The facts of a chosen folder, and the code for refusing it as it is now: the command's own (never stricter), or
 * the app's `bad-place` for three places the command's words would misname: the volume's root (nothing holds it), a
 * folder that would hold it but cannot be looked at, and a link at the chosen name (the command refuses each too:
 * `no-parent`, `cannot-write`, `not-a-folder`). With `places`, F's rule fills `rule`; it never makes a refusal.
 */
export function lookAtFolder(path: string, places: Places | null = null): { facts: FolderFacts; refusal: string | null } {
  const parent = dirname(path);
  const volumeRoot = basename(path) === "";
  let parentMissing = false;
  let unsearchable = false;
  if (!volumeRoot) {
    try {
      parentMissing = !statSync(parent).isDirectory();
    } catch (error) {
      // As check_target: not there (ENOENT, ENOTDIR) is no-parent; any other error (EACCES, ELOOP, ...) is not.
      const code = (error as NodeJS.ErrnoException).code;
      if (code === "ENOENT" || code === "ENOTDIR") parentMissing = true;
      else unsearchable = true;
    }
  }
  let kind: FolderFacts["kind"] = "other";
  let looked = false;
  try {
    const info = lstatSync(path);
    looked = true;
    kind = info.isSymbolicLink() ? "link" : info.isDirectory() ? "folder" : info.isFile() ? "file" : "other";
  } catch (error) {
    const code = (error as NodeJS.ErrnoException).code;
    if (code === "ENOENT") {
      kind = "missing";
      looked = true;
    } else if (!parentMissing && code !== undefined && UNSEARCHABLE.has(code)) {
      unsearchable = true; // the folder that would hold it is there, and cannot be searched
    }
  }
  let empty: boolean | null = null;
  if (kind === "folder") {
    try {
      empty = readdirSync(path).length === 0; // hidden files count
    } catch {
      empty = null;
    }
  }
  let real = parent;
  if (!parentMissing) {
    try {
      real = realpathSync.native(parent);
    } catch {
      // the look above already saw it
    }
  }
  // The app's code first, for the three places the command's words would misname; then the command's codes for what
  // it would refuse at check-target. Any other look the OS refused is left to the command.
  const refusal =
    volumeRoot || unsearchable || kind === "link"
      ? "bad-place"
      : parentMissing
        ? "no-parent"
        : looked && kind !== "missing" && kind !== "folder"
          ? "not-a-folder"
          : kind === "folder" && empty === false
            ? "not-empty"
            : null;
  const facts: FolderFacts = {
    path,
    kind,
    empty,
    parentMissing,
    enclosingRepository: parentMissing ? null : enclosingRepository(real),
    // F's seam (design §6, F): C's rule, a warning only, when the caller asks for it.
    rule: parentMissing || places === null ? null : placeRule(real, places.tempRoots, places.platform),
    refusal,
  };
  return { facts, refusal };
}

/** Create's one argument from the renderer: exactly `{ example: boolean }`, nothing else (no path, no program). */
export function isCreateRequest(value: unknown): value is CreateRequest {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return false;
  if (Object.getPrototypeOf(value) !== Object.prototype) return false;
  const keys = Object.keys(value);
  return keys.length === 1 && keys[0] === "example" && typeof (value as { example: unknown }).example === "boolean";
}

/** The children's environment without the two variables that would choose uv's Python. */
export function childEnvironment(env: NodeJS.ProcessEnv): NodeJS.ProcessEnv {
  return Object.fromEntries(Object.entries(env).filter(([key]) => key.toUpperCase() !== "VIRTUAL_ENV" && key.toUpperCase() !== "CONDA_PREFIX"));
}

/** The command line: the Python's prefix, the script, the target, the example, --json. Nothing from the renderer but the box. */
export function commandLine(prefix: readonly string[], script: string, target: string, example: boolean): string[] {
  return [...prefix, script, target, ...(example ? ["--example", EXAMPLE_NAME] : []), "--json"];
}

/** One parsed event of the command: an object with a string `event`. */
export type CommandEvent = Record<string, unknown> & { event: string };

/** Splits stdout into events as it arrives: one JSON object per line, each line capped, the whole capped. */
export class EventReader {
  private pending = "";
  private skipping = false;
  private total = 0;
  overflow = false;

  /** What is held of a line not yet ended: never more than LINE_CAP. */
  get buffered(): number {
    return this.pending.length;
  }

  push(chunk: Buffer | string): CommandEvent[] {
    const text = typeof chunk === "string" ? chunk : chunk.toString("utf8");
    this.total += Buffer.byteLength(text);
    if (this.total > STDOUT_CAP) {
      this.overflow = true;
      return [];
    }
    const events: CommandEvent[] = [];
    const parts = (this.pending + text).split("\n");
    this.pending = parts.pop() ?? "";
    for (const line of parts) {
      if (this.skipping) {
        this.skipping = false; // the rest of an overlong line
        continue;
      }
      const event = EventReader.parse(line);
      if (event !== null) events.push(event);
    }
    if (this.pending.length > LINE_CAP) {
      this.pending = "";
      this.skipping = true;
    }
    return events;
  }

  /** The last line, when the stream ends without a newline. */
  end(): CommandEvent[] {
    const line = this.skipping ? "" : this.pending;
    this.pending = "";
    const event = EventReader.parse(line);
    return event === null ? [] : [event];
  }

  static parse(line: string): CommandEvent | null {
    if (line.trim() === "" || line.length > LINE_CAP) return null;
    try {
      const value: unknown = JSON.parse(line);
      if (typeof value === "object" && value !== null && !Array.isArray(value) && typeof (value as { event?: unknown }).event === "string") {
        return value as CommandEvent;
      }
    } catch {
      // not an event: the command prints nothing else on stdout
    }
    return null;
  }
}

/** A field of an event as text, or null. */
const text = (value: unknown): string | null => (typeof value === "string" ? value : null);

/** What a run saw, for the outcome. */
export interface RunRecord {
  lastStep: string | null;
  terminal: CommandEvent | null;
  code: number | null;
  overflow: boolean;
  stopped: boolean;
  mayRemain: boolean;
  spawnError: boolean;
}

/** A failure with the platform and nothing else known yet. */
export function failure(reason: string, platform: string, more: Partial<CreateFailure> = {}): CreateFailure {
  return { ok: false, reason, step: null, started: false, fields: {}, left: null, buildFolderMayRemain: false, gitVersion: null, platform, made: null, problem: null, ...more };
}

/**
 * The outcome of a finished run, before any opening: a `done` with exit status 0, or the failure. A `failed` event is
 * taken whatever the status (it means nothing was left at the target); a `done` needs status 0, because only it
 * opens a folder.
 */
export function judge(run: RunRecord, platform: string): { done: CommandEvent } | CreateFailure {
  const base = { started: true, step: run.lastStep, buildFolderMayRemain: run.mayRemain };
  const event = run.terminal;
  if (event?.event === "failed") {
    const fields: Record<string, string> = {};
    for (const [key, value] of Object.entries(event)) {
      if (key === "event" || key === "reason" || key === "left") continue;
      if (typeof value === "string" || typeof value === "number") fields[key] = String(value);
    }
    return failure(text(event.reason) ?? "unknown", platform, { ...base, fields, left: text(event.left) });
  }
  if (event?.event === "done") {
    if (run.code === 0) return { done: event };
    return failure("unconfirmed", platform, { ...base, made: text(event.target) });
  }
  if (run.stopped) return failure("stopped", platform, base);
  if (run.overflow) return failure("output-too-long", platform, base);
  return failure("did-not-start", platform, { ...base, started: !run.spawnError });
}

/** A path's real path (links resolved, by this process), or null when it cannot be resolved. */
export function realOrNull(path: string): string | null {
  try {
    return realpathSync.native(path);
  } catch {
    return null;
  }
}

/**
 * Whether the folder the command made is the chosen folder itself: its real path, taken by this process, is the pinned
 * parent (the real path of the chosen folder's parent, taken when it was chosen) joined with the chosen name. The
 * command's own string is never compared raw (Python and Node can spell one real path two ways, as behind macOS's
 * /var link or a Windows short name). A link put at the chosen name, or at its parent after it was chosen, is refused
 * by this: the made folder's real path then lies behind the link. A real folder renamed into place, at the name or at
 * the parent, is not seen (the template's README concedes it as "replaced afterwards").
 */
export function madeAtChosen(made: string, pinnedParent: string, name: string): boolean {
  return realOrNull(made) === join(pinnedParent, name);
}

/**
 * What uv writes when it colours: uv colours its stderr into a pipe when the person's environment has FORCE_COLOR or
 * CLICOLOR_FORCE (seen with uv 0.12.13: SGR, `ESC[1m ESC[31m error ESC[39m ESC[0m ...`), and a link is an OSC 8. So
 * this removes 7-bit CSI sequences (ESC [, parameters, one final byte: colour among them) and OSC sequences ended by
 * BEL or ESC \. It is not every escape code: it leaves 8-bit CSI, other ESC sequences (ESC ( B, ESC 7), and a sequence
 * cut off; an OSC with no end of its own runs to the next BEL, taking the text between.
 */
const ESCAPES = /\u001b\[[0-?]*[ -/]*[@-~]|\u001b\][^\u0007\u001b]*(?:\u0007|\u001b\\)/g;

/** A program's text with uv's colour and links removed (ESCAPES): what is matched and what is logged. */
export function withoutEscapes(text: string): string {
  return text.replace(ESCAPES, "");
}

/** uv's answer is a usage error, a flag it does not know (clap's words), never "No interpreter found". */
export function uvUsageError(stderr: string): boolean {
  return /^error: unexpected argument '/m.test(stderr) || /^Usage: uv /m.test(stderr);
}

/**
 * uv's find answered that it has no Python of the request, in whatever places it looked ("in managed installations or
 * search path", or one of the two when a preference narrows it; uv 0.12.13). `stderr` is without uv's colour.
 */
export function uvHasNoSuchPython(stderr: string): boolean {
  return /^error: No interpreter found for Python /m.test(stderr);
}

type Timers = { setTimeout: (fn: () => void, ms: number) => unknown; clearTimeout: (handle: unknown) => void };
type Spawn = (command: string, args: readonly string[], options: SpawnOptions) => ChildProcess;

export interface NewWorkspaceDeps {
  platform: NodeJS.Platform;
  /** The template's folder (templateFolder). */
  template: string;
  /** The app's own folder (app.getPath("userData")); start folders are made in it. */
  userData: string;
  /** The children's environment, as the rest of the app gives it (shellEnv.ts). */
  env: () => NodeJS.ProcessEnv;
  /** The app's folder chooser: an absolute path, or null when cancelled. */
  chooseFolder: () => Promise<string | null>;
  /** Opens a workspace without the trust question; null when it opened, else the problem. */
  open: (dir: string) => Promise<string | null>;
  log: (line: string) => void;
  /** Called when a run starts and when it ends (the menu's Open items follow `going`); a throw from it is logged and goes no further. */
  changed?: () => void;
  /** Overrides for tests. */
  spawn?: Spawn;
  findGit?: (env: NodeJS.ProcessEnv, probe: Probe) => Promise<string | null>;
  gitVersion?: (git: string, cwd: string, env: NodeJS.ProcessEnv) => Promise<string | null>;
  probe?: (cwd: string, env: NodeJS.ProcessEnv) => Probe;
  exists?: Exists;
  isShim?: IsShim;
  timers?: Timers;
}

/** `git --version` with the Code view's Git environment, as the Settings check runs it. */
async function realGitVersion(git: string, cwd: string, env: NodeJS.ProcessEnv): Promise<string | null> {
  try {
    const result = await processRunner(env)([git, "--version"], { cwd, timeoutMs: 30_000, env: gitEnv });
    return result.code === 0 ? result.stdout.trim() : null;
  } catch {
    return null;
  }
}

interface ActiveRun {
  child: ChildProcess;
  closed: Promise<void>;
  record: RunRecord;
}

/**
 * One Create, from its first check to its outcome, and what a quit did to it: `quitting`, it starts nothing more and
 * opens nothing; `stopping`, the held quit's stop; `released`, that stop has resolved and its quit was let go. A quit
 * marks only the run that was going: the next Create is a new run.
 */
interface RunState {
  quitting: boolean;
  stopping: Promise<void> | null;
  released: boolean;
}

/** The folder the chooser returned, the real path of its parent taken then (the pinned parent) or null, and the facts the page was shown. */
interface Chosen {
  path: string;
  pinnedParent: string | null;
  facts: FolderFacts;
}

/**
 * The last run, kept until the next Create starts: the choice it used, its facts, its outcome once it has one, and
 * whether a page was given that.
 */
interface LastRun {
  chosen: Chosen;
  facts: RunFacts;
  outcome: CreateOutcome | null;
  given: boolean;
}

/** New workspace for one window: the chosen folder, one run at a time and its record, the stop on quit. */
export class NewWorkspace {
  private chosen: Chosen | null = null;
  private active: ActiveRun | null = null;
  private busy = false;
  /** The last run's record (runRecord), from its Create until the next Create starts: not cleared by being read. */
  private last: LastRun | null = null;
  /** The run in progress, from its first check to its outcome: stop() waits for it. */
  private work: Promise<CreateOutcome> | null = null;
  /** That run's state, while it is going. */
  private current: RunState | null = null;
  private readonly timers: Timers;
  private readonly deps: NewWorkspaceDeps;

  constructor(deps: NewWorkspaceDeps) {
    this.deps = deps;
    this.timers = deps.timers ?? { setTimeout: (fn, ms) => setTimeout(fn, ms), clearTimeout: (h) => clearTimeout(h as NodeJS.Timeout) };
  }

  /**
   * The app's chooser; its answer is kept for Create and its facts returned. The renderer never sends a path. While a
   * run is going the chooser does not open, and an answer that comes back once one has begun is not kept: both say
   * `busy`, and the folder the run uses stays the chosen one.
   */
  async choose(): Promise<FolderChoice> {
    if (this.busy) return { canceled: true, busy: true };
    const picked = await this.deps.chooseFolder();
    if (this.busy) return { canceled: true, busy: true };
    if (picked === null || picked === "" || !isAbsolute(picked) || picked.includes("\0")) return { canceled: true };
    // The parent's real path, pinned now with the facts the page shows: Create and the open hold to it.
    const places: Places = { tempRoots: temporaryRoots(this.deps.env(), this.deps.platform), platform: this.deps.platform };
    const facts = lookAtFolder(picked, places).facts;
    this.chosen = { path: picked, pinnedParent: realOrNull(dirname(picked)), facts };
    return { canceled: false, folder: facts };
  }

  /** Whether a run is going, from Create's first check to its outcome: every other way of opening a workspace waits for it. */
  get going(): boolean {
    return this.busy;
  }

  /**
   * The last run's record, for a page that has just loaded (or opened the form): none; going, with the facts its
   * progress is worded from; or ended, with its outcome. It lasts until the next Create starts, however often it is
   * read. `folder` is the chooser's facts for the run's folder. A failure is answered only while that choice is still
   * the one Create would use: once the person chooses again (the form's Choose… clears the failure it showed), the
   * answer is none, so no failure shows beside a folder it was not about. An answer that carries a failure gives it:
   * `given` says whether one had before.
   */
  runRecord(): NewWorkspaceRun {
    const last = this.last;
    if (last === null) return { state: "none" };
    const facts: RunFacts = { ...last.facts, python: last.facts.python === null ? null : { ...last.facts.python } };
    const folder = last.chosen.facts;
    if (last.outcome === null) return { state: "going", facts, folder };
    if (!last.outcome.ok && this.chosen !== last.chosen) return { state: "none" };
    const given = last.given;
    if (!last.outcome.ok) last.given = true;
    return { state: "ended", facts, folder, outcome: last.outcome, given };
  }

  /** Makes a workspace in the chosen folder and opens it. `request` is the renderer's, checked here. */
  async create(request: unknown, progress: (event: CreateProgress) => void): Promise<CreateOutcome> {
    const { platform } = this.deps;
    if (!isCreateRequest(request)) throw new Error("New workspace takes { example: boolean } only");
    if (this.busy) return failure("busy", platform);
    const chosen = this.chosen;
    if (chosen === null) return failure("no-folder", platform);
    this.busy = true;
    const state: RunState = { quitting: false, stopping: null, released: false };
    this.current = state;
    // The run's own record, in place of the last one: its facts as they come, before any page hears them.
    const last: LastRun = { chosen, facts: { example: request.example, python: null, step: null, opening: false }, outcome: null, given: false };
    this.last = last;
    const tell = (event: CreateProgress) => {
      if (event.kind === "started") last.facts.python = { uv: event.uv, pin: event.pin };
      else if (event.kind === "step") last.facts.step = event.step;
      else if (event.kind === "opening") last.facts.opening = true;
      progress(event);
    };
    // Nothing between `busy` and the `try` below can throw (the hook's throw is caught; `make` is async): every way
    // out of the run sets its outcome before `busy` is false, so the record never answers `going` with no run.
    this.changed("start");
    const work = this.make(chosen, request.example, tell, state);
    this.work = work;
    try {
      let outcome: CreateOutcome;
      try {
        outcome = await work;
      } catch (error) {
        // The run's own code threw: its caller gets the error, and the page that started it says to look at the
        // folder first. The record, and a page following the run, get the outcome that says the same.
        last.outcome = failure("stopped", platform, { started: true });
        progress({ kind: "ended", outcome: last.outcome });
        throw error;
      }
      last.outcome = outcome;
      // A run that ends without opening a workspace says so last, with its outcome: a page that follows the run (it
      // asked for the record after a reload, and the run was going) learns of its end this way.
      if (!outcome.ok) progress({ kind: "ended", outcome });
      return outcome;
    } finally {
      this.work = null;
      this.current = null;
      this.busy = false;
      this.changed("end");
    }
  }

  /** The `changed` hook (the menu's Open items), at a run's start or end: a throw from it is logged, and never reaches the run or its caller. */
  private changed(when: "start" | "end"): void {
    try {
      this.deps.changed?.();
    } catch (error) {
      this.deps.log(`new workspace: updating the menu at the run's ${when} failed: ${String(error)}`);
    }
  }

  private async make(chosen: Chosen, withExample: boolean, progress: (event: CreateProgress) => void, state: RunState): Promise<CreateOutcome> {
    const { platform } = this.deps;
    const target = chosen.path;
    let start: string | null = null;
    try {
      const template = readTemplate(this.deps.template);
      if (template === null) {
        this.deps.log(`new workspace: the template at ${this.deps.template} is missing, incomplete, or its pin is not a version`);
        return failure("no-template", platform);
      }
      const env = childEnvironment(this.deps.env());
      mkdirSync(this.deps.userData, { recursive: true });
      start = mkdtempSync(join(this.deps.userData, START_PREFIX));
      const probe = this.deps.probe ? this.deps.probe(start, env) : runnerProbe(processRunner(env), start);

      const git = await (this.deps.findGit ?? ((e, p) => findGit({ env: e, probe: p })))(env, probe);
      if (git === null) return failure("no-git", platform);
      // A Git whose version cannot be read is refused as the Settings row shows it (an error, with the row's own
      // detail); below the floor, with its version. The command checks again with the Git it finds.
      const version = await (this.deps.gitVersion ?? realGitVersion)(git, start, env);
      const parsed = version === null ? null : parseGitVersion(version);
      if (parsed === null) {
        this.deps.log(`new workspace: ${git} --version answered ${JSON.stringify((version ?? "nothing").slice(0, STDERR_LINE_CAP))}; refused`);
        return failure("git-unreadable", platform, { problem: PREREQ_WORDS.gitRow });
      }
      if (parsed[0] < GIT_FLOOR[0] || (parsed[0] === GIT_FLOOR[0] && parsed[1] < GIT_FLOOR[1])) {
        return failure("git-too-old", platform, { gitVersion: parsed.join(".") });
      }

      const { refusal } = lookAtFolder(target);
      if (refusal !== null) return failure(refusal, platform);
      // The parent as it was when chosen: a link or another folder put there since is refused before anything starts.
      if (chosen.pinnedParent === null || realOrNull(dirname(target)) !== chosen.pinnedParent) {
        this.deps.log(`new workspace: the folder that holds ${target} is not the one chosen (now ${realOrNull(dirname(target))}, then ${chosen.pinnedParent}); refused`);
        return failure("bad-place", platform);
      }
      const pinnedPath = join(chosen.pinnedParent, basename(target));

      // The Python last, since uv may fetch it: the wait line names the pin only when uv chooses it.
      const uv = which("uv", env.PATH ?? env.Path ?? "", platform, this.deps.exists ?? isExecutableFile);
      if (state.quitting) return failure("stopped", platform);
      progress({ kind: "started", uv: uv !== null, pin: uv !== null ? template.pin : null });
      const python = uv !== null ? await this.uvPython(uv, template.pin, start, env, state) : await this.systemPython(template.pin, env, probe);
      if (state.quitting) return failure("stopped", platform);
      // With uv, a Python it could not find: the program did not start (uv is there, so "needs uv" is untrue); one it
      // could not fetch has its own code, with the pin.
      if ("reason" in python) return failure(python.reason, platform, python.reason === "fetch-failed" ? { fields: { pin: template.pin } } : {});
      const prefix = python.prefix;

      const argv = commandLine(prefix, template.script, target, withExample);
      this.deps.log(`new workspace: ${argv.join(" ")} (in ${start})`);
      const record = await this.run(argv, start, env, progress);
      const judged = judge(record, platform);
      if ("ok" in judged) {
        this.deps.log(`new workspace: ${judged.reason}${judged.step ? ` after ${judged.step}` : ""}${judged.left ? `; left ${judged.left}` : ""}`);
        return judged;
      }
      const done = judged.done;
      const made = text(done.target);
      const linked = Array.isArray(done.linked) ? done.linked.length : 0;
      const copied = Array.isArray(done.copied) ? done.copied : [];
      this.deps.log(`new workspace: done at ${made}; ${linked} skill links${copied.length ? `; written as copies, not links: ${copied.join(", ")}` : ""}`);
      // Only the target this process received, and only when it is the chosen folder itself under the pinned parent.
      if (made === null || !madeAtChosen(made, chosen.pinnedParent, basename(target))) {
        this.deps.log(`new workspace: the command's target ${made} is not the chosen folder ${pinnedPath}; not opened`);
        return failure("unexpected-target", platform, { started: true, step: record.lastStep, made });
      }
      // Made while the app quits: nothing is opened or remembered; the workspace stays where it was made.
      if (state.quitting) {
        this.deps.log(`new workspace: made at ${pinnedPath} while the app quits; not opened`);
        return failure("made-while-quitting", platform, { started: true, step: record.lastStep, made: pinnedPath });
      }
      // What opens and is remembered is this process's own string for the folder, never the command's.
      progress({ kind: "opening" });
      const problem = await this.deps.open(pinnedPath);
      if (problem !== null) return failure("not-opened", platform, { started: true, step: record.lastStep, made: pinnedPath, problem });
      this.chosen = null;
      const example = typeof done.example === "object" && done.example !== null ? (done.example as Record<string, unknown>) : null;
      return {
        ok: true,
        workspace: pinnedPath,
        example: example ? { name: text(example.name) ?? "", commit: text(example.commit) ?? "" } : null,
      };
    } finally {
      if (start !== null) rmSync(start, { recursive: true, force: true });
    }
  }

  /** Without uv: a system Python of 3.12 or later, with -I -B. */
  private async systemPython(pin: string, env: NodeJS.ProcessEnv, probe: Probe): Promise<PythonAnswer> {
    const { platform } = this.deps;
    const choice = await choosePython({ repoRoot: this.deps.template, path: env.PATH ?? env.Path ?? "", probe, platform, exists: this.deps.exists, version: pin, floor: PYTHON_FLOOR });
    return choice.kind === "python" && choice.prefix !== null ? { prefix: [...choice.prefix, "-I", "-B"] } : { reason: "no-python" };
  }

  /**
   * With uv: the pinned Python as a file the app starts itself, with -I -B. `uv python find --system` passes over
   * every virtual environment, the `.venv` of the start folder and of every folder above it included (seen with uv
   * 0.12.13: `uv run`, even with `--isolated`, started such a `.venv`'s interpreter). It carries no switch that keeps
   * it to uv's own Pythons: when uv has none of the pin, it runs the Pythons on PATH to ask what they are (conceded
   * under the Decisions row "macOS `/usr/bin` shim: uv"). Only when find answers that uv has no Python of the pin does
   * `uv python install` fetch one, and find ask again; a fetch that fails is `fetch-failed`. A usage error (a flag this
   * uv does not know) or any other answer is `did-not-start`. Each is the run's child while it runs, so a quit stops
   * it too.
   */
  private async uvPython(uv: string, pin: string, cwd: string, env: NodeJS.ProcessEnv, state: RunState): Promise<PythonAnswer> {
    const find = [uv, "python", "find", "--no-project", "--no-config", "--system", pin];
    let found = await this.uvCommand(find, cwd, env);
    if (found.code !== 0) {
      if (state.quitting) return { reason: "stopped" };
      if (!uvHasNoSuchPython(found.stderr)) {
        this.deps.log(`new workspace: ${uvUsageError(found.stderr) ? "uv did not know a flag of `uv python find`" : "uv python find failed"}: ${firstLine(found.stderr)}`);
        return { reason: "did-not-start" };
      }
      this.deps.log(`new workspace: uv found no Python ${pin}; fetching it`);
      const fetched = await this.uvCommand([uv, "python", "install", "--no-config", "--no-bin", "--no-registry", pin], cwd, env);
      if (state.quitting) return { reason: "stopped" };
      if (fetched.code !== 0) {
        if (uvUsageError(fetched.stderr)) {
          this.deps.log(`new workspace: uv did not know a flag of \`uv python install\`: ${firstLine(fetched.stderr)}`);
          return { reason: "did-not-start" };
        }
        this.deps.log(`new workspace: uv could not fetch Python ${pin} (exit ${fetched.code}): ${firstLine(fetched.stderr)}`);
        return { reason: "fetch-failed" };
      }
      found = await this.uvCommand(find, cwd, env);
    }
    if (found.code !== 0) {
      this.deps.log(`new workspace: uv python find failed after the fetch: ${firstLine(found.stderr)}`);
      return { reason: "did-not-start" };
    }
    const python = this.acceptedPython(found.stdout);
    if (python === null) {
      this.deps.log(`new workspace: uv named no Python the app starts: ${JSON.stringify(found.stdout.slice(0, STDERR_LINE_CAP))}`);
      return { reason: "did-not-start" };
    }
    this.deps.log(`new workspace: Python ${pin} from uv: ${python}`);
    return { prefix: [python, "-I", "-B"] };
  }

  /**
   * One of uv's own commands, with its stdout and stderr (each capped); the exit code, or null when it could not start.
   * Its stderr comes back without uv's colour, so a coloured answer is matched by its words.
   */
  private async uvCommand(argv: string[], cwd: string, env: NodeJS.ProcessEnv): Promise<{ code: number | null; stdout: string; stderr: string }> {
    const raw = { text: "", err: "" };
    const record = await this.run(argv, cwd, env, () => {}, raw);
    return { code: record.spawnError ? null : record.code, stdout: raw.text, stderr: withoutEscapes(raw.err) };
  }

  /**
   * The file uv named: one line, an absolute path to an executable file that is not the macOS shim and is not a
   * virtual environment's (Python takes a `pyvenv.cfg` beside the program or one folder up as one).
   */
  private acceptedPython(stdout: string): string | null {
    const lines = stdout.replace(/\r?\n$/, "").split(/\r?\n/);
    const file = lines[0] ?? "";
    if (lines.length !== 1 || file === "" || !isAbsolute(file) || file.includes("\0")) return null;
    if (!(this.deps.exists ?? isExecutableFile)(file)) return null;
    if ((this.deps.isShim ?? shimFor(this.deps.platform))(file)) return null;
    for (const dir of [dirname(file), dirname(dirname(file))]) if (existsSync(join(dir, "pyvenv.cfg"))) return null;
    return file;
  }

  /**
   * Starts a program and reads it to the end: the command, its events as progress; or, with `raw`, one of uv's own
   * commands, whose stdout is kept as text (capped) and never read as events.
   */
  private run(argv: string[], cwd: string, env: NodeJS.ProcessEnv, progress: (event: CreateProgress) => void, raw: { text: string; err: string } | null = null): Promise<RunRecord> {
    const record: RunRecord = { lastStep: null, terminal: null, code: null, overflow: false, stopped: false, mayRemain: false, spawnError: false };
    const reader = new EventReader();
    const spawn = this.deps.spawn ?? (nodeSpawn as Spawn);
    let child: ChildProcess;
    try {
      child = spawn(argv[0]!, argv.slice(1), { cwd, env, windowsHide: true, stdio: ["ignore", "pipe", "pipe"] });
    } catch (error) {
      record.spawnError = true;
      this.deps.log(`new workspace: could not start ${argv[0]}: ${String((error as Error).message ?? error)}`);
      return Promise.resolve(record);
    }
    let resolveClosed!: () => void;
    const closed = new Promise<void>((resolve) => (resolveClosed = resolve));
    this.active = { child, closed, record };

    const take = (events: CommandEvent[]) => {
      for (const event of events) {
        if (event.event === "step" && typeof event.step === "string") {
          record.lastStep = event.step;
          progress({ kind: "step", step: event.step });
        } else if (event.event === "note" && typeof event.code === "string") {
          progress({ kind: "note", code: event.code, path: text(event.path) });
        } else if (event.event === "done" || event.event === "failed") {
          record.terminal = event;
        }
      }
    };
    let stderrLines = 0;
    let stderrPending = "";
    // A whole line at a time, without uv's colour (uv's colour and links do not span a line).
    const logStderr = (line: string) => {
      if (stderrLines < STDERR_LINES) this.deps.log(`new workspace: stderr: ${withoutEscapes(line).slice(0, STDERR_LINE_CAP)}`);
      else if (stderrLines === STDERR_LINES) this.deps.log("new workspace: stderr: (the rest is not logged)");
      stderrLines++;
    };
    child.stdout?.on("data", (chunk: Buffer) => {
      if (raw !== null) {
        if (raw.text.length < LINE_CAP) raw.text = (raw.text + chunk.toString("utf8")).slice(0, LINE_CAP);
        return;
      }
      take(reader.push(chunk));
      if (reader.overflow && !record.overflow) {
        record.overflow = true;
        this.deps.log("new workspace: stdout passed its cap; stopping the command");
        this.signal("SIGTERM");
      }
    });
    child.stderr?.on("data", (chunk: Buffer) => {
      if (raw !== null && raw.err.length < LINE_CAP) raw.err = (raw.err + chunk.toString("utf8")).slice(0, LINE_CAP);
      const parts = (stderrPending + chunk.toString("utf8")).split(/\r?\n/);
      stderrPending = (parts.pop() ?? "").slice(0, STDERR_LINE_CAP * 4);
      for (const line of parts) if (line.trim() !== "") logStderr(line);
    });

    return new Promise<RunRecord>((resolve) => {
      let finished = false;
      let closeTimer: unknown = null;
      const finish = () => {
        if (finished) return;
        finished = true;
        if (closeTimer !== null) this.timers.clearTimeout(closeTimer);
        take(reader.end());
        if (stderrPending.trim() !== "") logStderr(stderrPending);
        child.stdout?.destroy();
        child.stderr?.destroy();
        this.active = null;
        resolveClosed();
        resolve(record);
      };
      child.on("error", (error) => {
        record.spawnError = true;
        this.deps.log(`new workspace: could not start ${argv[0]}: ${String((error as Error).message ?? error)}`);
        finish();
      });
      child.on("exit", (code) => {
        if (finished) return;
        record.code = code;
        // A grandchild can hold the pipes after the program has exited; let them go after a while.
        closeTimer = this.timers.setTimeout(finish, CLOSE_WAIT_MS);
      });
      child.on("close", (code) => {
        if (record.code === null) record.code = code;
        finish();
      });
    });
  }

  /** Sends `signal` to the running program, noting that its build folder may stay where its own cleanup cannot run. */
  private signal(signal: "SIGTERM" | "SIGKILL"): void {
    const run = this.active;
    if (run === null) return;
    // Windows has no stop the command can catch: kill() ends it at once, its build folder left beside the target.
    if (signal === "SIGKILL" || this.deps.platform === "win32") run.record.mayRemain = true;
    try {
      run.child.kill(signal);
    } catch {
      // already gone
    }
  }

  /** Resolves true when the run has ended within `ms`. */
  private within(run: ActiveRun, ms: number): Promise<boolean> {
    return new Promise((resolve) => {
      const timer = this.timers.setTimeout(() => resolve(false), ms);
      void run.closed.then(() => {
        this.timers.clearTimeout(timer);
        resolve(true);
      });
    });
  }

  /**
   * For quitting: wait for the running program to end (QUIT_WAIT_MS); then SIGTERM, which the command turns into its
   * own cleanup after any Git run within its 10 s deadline, and wait TERM_WAIT_MS; then SIGKILL. The program is the
   * Python itself (or uv's own find or fetch), signalled directly, not its process group. Then wait, at most
   * QUIT_WAIT_MS, for the run to reach its outcome. The run going now is marked: it starts nothing more and opens
   * nothing, whenever it ends. With no run going, nothing is marked.
   */
  async stop(): Promise<void> {
    if (this.current !== null) this.current.quitting = true;
    const run = this.active;
    if (run !== null) await this.end(run);
    const work = this.work;
    if (work === null) return;
    await new Promise<void>((resolve) => {
      const timer = this.timers.setTimeout(resolve, QUIT_WAIT_MS);
      const settled = () => {
        this.timers.clearTimeout(timer);
        resolve();
      };
      work.then(settled, settled);
    });
  }

  private async end(run: ActiveRun): Promise<void> {
    run.record.stopped = true;
    if (await this.within(run, QUIT_WAIT_MS)) return;
    this.deps.log("new workspace: still running at quit; sending SIGTERM");
    this.signal("SIGTERM");
    if (await this.within(run, TERM_WAIT_MS)) return;
    this.deps.log("new workspace: still running; sending SIGKILL (its build folder may stay beside the chosen one)");
    this.signal("SIGKILL");
    await this.within(run, CLOSE_WAIT_MS);
  }

  /**
   * For the app's before-quit. With no run going: false, the quit goes on, and nothing is marked (a Create afterwards
   * works). With a run going: true (the caller prevents the quit), the run is marked so it opens nothing whenever it
   * ends, and `quit` is called once, when stop() has resolved. A second quit, or the last window closed, during the wait
   * is held too; the quit that `quit` makes is not held again, even if the run has not settled yet. If the app is still
   * alive after it, the next Create is a new run.
   */
  holdQuit(quit: () => void): boolean {
    const state = this.current;
    if (state === null) return false;
    if (state.released) return false;
    if (state.stopping === null) {
      state.quitting = true;
      // Let the quit go on even if the stop fails, or the app could never quit.
      const release = () => {
        state.released = true;
        quit();
      };
      state.stopping = this.stop().then(release, release);
    }
    return true;
  }
}

/** What finding the Python came to: its command line, or the reason Create stops there. */
type PythonAnswer = { prefix: string[] } | { reason: "no-python" | "did-not-start" | "fetch-failed" | "stopped" };

/** The first line of a program's stderr, for the log. */
const firstLine = (text: string): string => text.split(/\r?\n/).find((line) => line.trim() !== "")?.slice(0, STDERR_LINE_CAP) ?? "(nothing on stderr)";
