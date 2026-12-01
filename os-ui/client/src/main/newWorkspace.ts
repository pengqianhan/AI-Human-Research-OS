/**
 * New workspace in the main process (os-build/step3-split-and-git.md §6 S2;
 * README.md, "New workspace"): the app runs the installed template's
 * new_workspace.py (os-ui/workspace-template/README.md) into the folder its own
 * chooser returned, and opens the result without the trust question.
 *
 * - The template is the installer's `workspace-template/` beside app.asar, or
 *   `out/workspace-template/` in a development run (scripts/build.mjs).
 * - The Python is uv's, with the template's pin, `--no-config`, and `-I -B`;
 *   without uv, a system Python of 3.12 or later. It starts in a new empty
 *   folder under the app's own `userData`, never inside a workspace, the
 *   checkout, or the system's temporary folder, with no `VIRTUAL_ENV` or
 *   `CONDA_PREFIX` in its environment, so neither a `.venv` there nor an
 *   activated environment chooses it.
 * - The chosen folder's facts carry F's rule (C, a warning only): the folder that
 *   will hold it lies in a workspace or in a temporary folder, where other
 *   programs can write. It never refuses: the command decides.
 * - Before anything starts: one run at a time; a folder the chooser returned;
 *   the template whole and its pin a version; a Python; Git 2.45 or later; and
 *   the command's own refusals of the folder as it is now (`no-parent`,
 *   `not-a-folder`, `not-empty`), never stricter than the command.
 * - The command's events are read as they come, each line capped. The outcome
 *   is its last `done` or `failed`: a `done` counts only with exit status 0 and
 *   a target that is the chosen folder; with no terminal event the program did
 *   not start (or was stopped).
 * - Only the `done.target` this process received is opened, and it then joins
 *   Open Recent, so its trust question is skipped (design §5.8 f).
 * - On quit during a run: wait for it, then SIGTERM, then wait more than the
 *   command's Git deadline before SIGKILL (the template's README, "Git").
 *
 * Electron-free: index.ts gives it the dialog, the opener, and the log.
 */
import { spawn as nodeSpawn } from "node:child_process";
import type { ChildProcess, SpawnOptions } from "node:child_process";
import { lstatSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, isAbsolute, join, sep } from "node:path";
import { gitEnv, parseGitVersion } from "../../../frontend/server/codeGit.ts";
import { processRunner } from "../../../frontend/server/process.ts";
import type {
  CreateFailure,
  CreateOutcome,
  CreateProgress,
  CreateRequest,
  FolderChoice,
  FolderFacts,
  FolderRule,
} from "../../../frontend/src/lib/desktop.ts";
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

/**
 * The facts of a chosen folder, and the command's own code for refusing it as it is now (never stricter). With
 * `places`, F's rule fills `rule`; it never makes a refusal.
 */
export function lookAtFolder(path: string, places: Places | null = null): { facts: FolderFacts; refusal: string | null } {
  const parent = dirname(path);
  let parentMissing = basename(path) === "";
  if (!parentMissing) {
    try {
      parentMissing = !statSync(parent).isDirectory();
    } catch {
      parentMissing = true;
    }
  }
  let kind: FolderFacts["kind"] = "other";
  let looked = false;
  try {
    const info = lstatSync(path);
    looked = true;
    kind = info.isSymbolicLink() ? "link" : info.isDirectory() ? "folder" : info.isFile() ? "file" : "other";
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") {
      kind = "missing";
      looked = true;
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
  const facts: FolderFacts = {
    path,
    kind,
    empty,
    parentMissing,
    enclosingRepository: parentMissing ? null : enclosingRepository(real),
    // F's seam (design §6, F): C's rule, a warning only, when the caller asks for it.
    rule: parentMissing || places === null ? null : placeRule(real, places.tempRoots, places.platform),
  };
  // The command's codes for what it would refuse at check-target; a look the OS refused is left to the command.
  const refusal = parentMissing
    ? "no-parent"
    : looked && kind !== "missing" && kind !== "folder"
      ? "not-a-folder"
      : kind === "folder" && empty === false
        ? "not-empty"
        : null;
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

/** Whether two existing folders are the same one, by their real paths. */
function sameFolder(a: string, b: string): boolean {
  try {
    return realpathSync.native(a) === realpathSync.native(b);
  } catch {
    return false;
  }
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
  /** Overrides for tests. */
  spawn?: Spawn;
  findGit?: (env: NodeJS.ProcessEnv, probe: Probe) => Promise<string | null>;
  gitVersion?: (git: string, cwd: string, env: NodeJS.ProcessEnv) => Promise<string | null>;
  probe?: (cwd: string, env: NodeJS.ProcessEnv) => Probe;
  exists?: Exists;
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

/** New workspace for one window: the chosen folder, one run at a time, the stop on quit. */
export class NewWorkspace {
  private chosen: string | null = null;
  private active: ActiveRun | null = null;
  private busy = false;
  /** Set by stop(): a run still in its checks then starts nothing. */
  private quitting = false;
  private readonly timers: Timers;
  private readonly deps: NewWorkspaceDeps;

  constructor(deps: NewWorkspaceDeps) {
    this.deps = deps;
    this.timers = deps.timers ?? { setTimeout: (fn, ms) => setTimeout(fn, ms), clearTimeout: (h) => clearTimeout(h as NodeJS.Timeout) };
  }

  get running(): boolean {
    return this.busy;
  }

  /** The app's chooser; its answer is kept for Create and its facts returned. The renderer never sends a path. */
  async choose(): Promise<FolderChoice> {
    const picked = await this.deps.chooseFolder();
    if (picked === null || picked === "" || !isAbsolute(picked) || picked.includes("\0")) return { canceled: true };
    this.chosen = picked;
    const places: Places = { tempRoots: temporaryRoots(this.deps.env(), this.deps.platform), platform: this.deps.platform };
    return { canceled: false, folder: lookAtFolder(picked, places).facts };
  }

  /** Makes a workspace in the chosen folder and opens it. `request` is the renderer's, checked here. */
  async create(request: unknown, progress: (event: CreateProgress) => void): Promise<CreateOutcome> {
    const { platform } = this.deps;
    if (!isCreateRequest(request)) throw new Error("New workspace takes { example: boolean } only");
    if (this.busy) return failure("busy", platform);
    const target = this.chosen;
    if (target === null) return failure("no-folder", platform);
    this.busy = true;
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

      const prefix = await this.python(template.pin, env, probe);
      if (prefix === null) return failure("no-python", platform);

      const git = await (this.deps.findGit ?? ((e, p) => findGit({ env: e, probe: p })))(env, probe);
      if (git === null) return failure("no-git", platform);
      const version = await (this.deps.gitVersion ?? realGitVersion)(git, start, env);
      const parsed = version === null ? null : parseGitVersion(version);
      if (parsed !== null && (parsed[0] < GIT_FLOOR[0] || (parsed[0] === GIT_FLOOR[0] && parsed[1] < GIT_FLOOR[1]))) {
        return failure("git-too-old", platform, { gitVersion: parsed.join(".") });
      }

      const { refusal } = lookAtFolder(target);
      if (refusal !== null) return failure(refusal, platform);
      if (this.quitting) return failure("stopped", platform);

      const argv = commandLine(prefix, template.script, target, request.example);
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
      // Only the target this process received, and only when it is the chosen folder.
      if (made === null || !sameFolder(made, target)) {
        this.deps.log(`new workspace: the command's target ${made} is not the chosen folder ${target}; not opened`);
        return failure("unexpected-target", platform, { started: true, step: record.lastStep, made });
      }
      progress({ kind: "opening" });
      const problem = await this.deps.open(made);
      if (problem !== null) return failure("not-opened", platform, { started: true, step: record.lastStep, made, problem });
      this.chosen = null;
      const example = typeof done.example === "object" && done.example !== null ? (done.example as Record<string, unknown>) : null;
      return {
        ok: true,
        workspace: made,
        example: example ? { name: text(example.name) ?? "", commit: text(example.commit) ?? "" } : null,
      };
    } finally {
      if (start !== null) rmSync(start, { recursive: true, force: true });
      this.busy = false;
    }
  }

  /** uv with the pin, or a system Python of 3.12 or later; each with -I -B. */
  private async python(pin: string, env: NodeJS.ProcessEnv, probe: Probe): Promise<string[] | null> {
    const { platform } = this.deps;
    const uv = which("uv", env.PATH ?? env.Path ?? "", platform, this.deps.exists ?? isExecutableFile);
    if (uv !== null) return [uv, "run", "--no-project", "--no-config", "--python", pin, "--", "python", "-I", "-B"];
    const choice = await choosePython({ repoRoot: this.deps.template, path: env.PATH ?? env.Path ?? "", probe, platform, exists: this.deps.exists, version: pin, floor: PYTHON_FLOOR });
    return choice.kind === "python" && choice.prefix !== null ? [...choice.prefix, "-I", "-B"] : null;
  }

  /** Starts the command and reads it to the end. */
  private run(argv: string[], cwd: string, env: NodeJS.ProcessEnv, progress: (event: CreateProgress) => void): Promise<RunRecord> {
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
    progress({ kind: "started" });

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
    const logStderr = (line: string) => {
      if (stderrLines < STDERR_LINES) this.deps.log(`new workspace: stderr: ${line.slice(0, STDERR_LINE_CAP)}`);
      else if (stderrLines === STDERR_LINES) this.deps.log("new workspace: stderr: (the rest is not logged)");
      stderrLines++;
    };
    child.stdout?.on("data", (chunk: Buffer) => {
      take(reader.push(chunk));
      if (reader.overflow && !record.overflow) {
        record.overflow = true;
        this.deps.log("new workspace: stdout passed its cap; stopping the command");
        this.signal("SIGTERM");
      }
    });
    child.stderr?.on("data", (chunk: Buffer) => {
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
   * For quitting: wait for the run to end (QUIT_WAIT_MS); then SIGTERM, which the command turns into its own cleanup
   * after any Git run within its 10 s deadline, and wait TERM_WAIT_MS; then SIGKILL. uv passes SIGTERM on to the
   * Python it started (seen with uv 0.12.13), so the program itself is signalled, not its process group.
   */
  async stop(): Promise<void> {
    this.quitting = true;
    const run = this.active;
    if (run === null) return;
    run.record.stopped = true;
    if (await this.within(run, QUIT_WAIT_MS)) return;
    this.deps.log("new workspace: still running at quit; sending SIGTERM");
    this.signal("SIGTERM");
    if (await this.within(run, TERM_WAIT_MS)) return;
    this.deps.log("new workspace: still running; sending SIGKILL (its build folder may stay beside the chosen one)");
    this.signal("SIGKILL");
    await this.within(run, CLOSE_WAIT_MS);
  }
}
