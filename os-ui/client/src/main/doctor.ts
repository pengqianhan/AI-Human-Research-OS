import { mkdtempSync, realpathSync, rmSync } from "node:fs";
import { join } from "node:path";
import type { CheckState, DoctorCheck, DoctorReport } from "../../../frontend/src/lib/desktop.ts";
import { gitEnv } from "../../../frontend/server/codeGit.ts";
import { choosesTheProgram } from "../../../frontend/server/process.ts";
import type { RunOptions, RunResult } from "../../../frontend/server/types.ts";
import { atLeast, GIT_FLOOR, isReady, newWorkspaceBlocker, WORDS } from "../../../frontend/src/lib/prerequisites.ts";
import type { PythonChoice } from "./python.ts";

export type Exec = (command: readonly string[], options: RunOptions) => Promise<RunResult>;

const HELP = {
  uv: "https://docs.astral.sh/uv/getting-started/installation/",
  git: "https://git-scm.com/downloads",
  claude: "https://docs.claude.com/en/docs/claude-code/setup",
  codex: "https://developers.openai.com/codex/cli",
};

/** How long one read of the Git name or email may take (an include that is a FIFO would block it). */
export const IDENTITY_TIMEOUT_MS = 10_000;
/** A name or an email is shown up to this many characters. */
const IDENTITY_CAP = 200;
/** What is kept of one read's output, and of its stderr: a value past it is cut there, and its start shown. */
export const IDENTITY_OUTPUT_CAP = 4096;

/** The first dotted version number in `text`, e.g. "uv 0.11.32 (x86_64)" → "0.11.32". */
export function parseVersion(text: string): string | null {
  return /\d+\.\d+(?:\.\d+)?/.exec(text)?.[0] ?? null;
}

export interface AgentLine {
  state: CheckState;
  version: string | null;
  detail: string;
}

/**
 * `harness.py check` prints one line per agent: `name: <version> | <login>`,
 * or `name: <why it cannot run>` when the CLI is missing.
 */
export function parseHarnessCheck(stdout: string): Partial<Record<"claude" | "codex", AgentLine>> {
  const out: Partial<Record<"claude" | "codex", AgentLine>> = {};
  for (const line of stdout.split(/\r?\n/)) {
    const match = /^(claude|codex):\s*(.*)$/.exec(line.trim());
    if (match === null) continue;
    const name = match[1] as "claude" | "codex";
    const rest = match[2]!;
    const bar = rest.lastIndexOf(" | ");
    if (bar === -1) {
      out[name] = { state: /not found/i.test(rest) ? "missing" : "error", version: null, detail: rest };
      continue;
    }
    const version = parseVersion(rest.slice(0, bar));
    const login = rest.slice(bar + 3).trim();
    const loggedOut = login === "" || /not logged in/i.test(login);
    out[name] = { state: loggedOut ? "warn" : "ok", version, detail: loggedOut ? "installed, not logged in" : `logged in: ${login}` };
  }
  return out;
}

function check(id: DoctorCheck["id"], label: string, required: boolean, state: CheckState, version: string | null, detail: string, help: string | null, path?: string | null): DoctorCheck {
  return path === undefined ? { id, label, state, required, version, detail, help } : { id, label, state, required, version, detail, help, path };
}

/**
 * The environment the name and email are read with: the children's, without
 * any GIT_* variable or one that chooses the program (as the Code view's Git
 * gets it), so the person's own global configuration is read where Git keeps
 * it (HOME, XDG_CONFIG_HOME); no system configuration; Git's trace2 targets,
 * which a global configuration can name, switched off (the variables win over
 * the configuration); and `ceiling` (the app's own folder, by real path) as
 * Git's ceiling, so the read, which runs in a new empty folder made inside it,
 * finds no repository: not one in the app's folder itself, nor above it.
 */
export function identityEnv(ceiling: string): (base: NodeJS.ProcessEnv) => NodeJS.ProcessEnv {
  return (base) => {
    const env: NodeJS.ProcessEnv = {};
    for (const [key, value] of Object.entries(base)) {
      if (!/^git_/i.test(key) && !choosesTheProgram(key)) env[key] = value;
    }
    env.GIT_CONFIG_NOSYSTEM = "1";
    env.GIT_TRACE2 = "0";
    env.GIT_TRACE2_EVENT = "0";
    env.GIT_TRACE2_PERF = "0";
    env.GIT_CEILING_DIRECTORIES = ceiling;
    return env;
  };
}

/** The read's own folder, made inside the app's folder for it and removed after it (`git-identity-<random>`). */
export const IDENTITY_FOLDER_PREFIX = "git-identity-";

/**
 * C0 and C1 controls (U+0000 to U+001F, U+007F to U+009F) and the bidirectional controls (U+061C, U+200E, U+200F,
 * U+202A to U+202E, U+2066 to U+2069): removed from a value before it leaves this process.
 */
const CONTROLS = /[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/g;

/** A value Git printed, as one short line without controls; "" when nothing else is left. */
export function oneLine(text: string): string {
  return text.replace(CONTROLS, "").trim().slice(0, IDENTITY_CAP);
}

/** Every prerequisite the client and the scripts it runs depend on, probed in parallel. */
export async function runDoctor(deps: {
  workspace: string | null;
  workspaceProblem: string | null;
  python: PythonChoice;
  uvPath: string | null;
  gitPath: string | null;
  exec: Exec;
  /** The app's template for new workspaces is whole and its pin a version (newWorkspace.ts readTemplate). */
  template: boolean;
  /** A folder that is no repository's, where the name and email are read: the app's own userData. */
  identityCwd: string;
  now?: () => Date;
}): Promise<DoctorReport> {
  const { workspace, python } = deps;
  const cwd = workspace ?? process.cwd();
  // A probe that cannot even start (a vanished binary) is a failed probe, not a failed report.
  const exec: Exec = (command, options) =>
    deps.exec(command, options).catch((error: unknown) => ({ code: -1, stdout: "", stderr: String((error as Error).message ?? error) }));

  // Before a workspace is open there is no Folder row (design §6 S1).
  const workspaceCheck = workspace !== null ? check("workspace", "Research OS folder", true, "ok", null, workspace, null) : null;

  const uvCheck = (async () => {
    if (deps.uvPath === null) return check("uv", "uv", false, "warn", null, "Not found; a system Python is used instead.", HELP.uv);
    const result = await exec([deps.uvPath, "--version"], { cwd, timeoutMs: 30_000 });
    return result.code === 0
      ? check("uv", "uv", false, "ok", parseVersion(result.stdout), deps.uvPath, HELP.uv)
      : check("uv", "uv", false, "error", null, (result.stderr || result.stdout).trim().slice(-300), HELP.uv);
  })();

  const pythonCheck = (async () => {
    // The link goes to uv's installation page, not python.org (design §6 S1).
    if (python.prefix === null) return check("python", "Python ≥ 3.11", true, "missing", null, python.detail, HELP.uv);
    // Before a workspace is open, uv answers for the template's pinned Python without running it: the check
    // downloads nothing, and uv fetches the pin only when Create runs.
    if (workspace === null && python.kind === "uv") return check("python", "Python ≥ 3.11", true, "ok", null, python.detail, HELP.uv);
    // uv may download the pinned interpreter on first use, hence the long timeout.
    const result = await exec([...python.prefix, "--version"], { cwd, timeoutMs: 120_000 });
    const version = parseVersion(result.stdout + result.stderr);
    if (result.code !== 0 || version === null) {
      return check("python", "Python ≥ 3.11", true, "error", null, (result.stderr || result.stdout).trim().slice(-300) || python.detail, HELP.uv);
    }
    return atLeast(version, [3, 11])
      ? check("python", "Python ≥ 3.11", true, "ok", version, python.detail, HELP.uv)
      : check("python", "Python ≥ 3.11", true, "error", version, `${python.detail}: the generator needs 3.11 or newer`, HELP.uv);
  })();

  // Git is required, 2.45 or later (design §6 S4; project_git.py's floor), for the Git the app's own rule finds: below
  // the floor, or with a version it will not say, the row is an error. Its row's text holds in every state.
  const gitCheck = (async () => {
    if (deps.gitPath === null) return check("git", "Git", true, "missing", null, WORDS.gitRow, HELP.git);
    // The Code view's Git environment (gitEnv): no GIT_* and none of the variables that choose the program.
    const result = await exec([deps.gitPath, "--version"], { cwd, timeoutMs: 30_000, env: gitEnv });
    const version = parseVersion(result.stdout);
    const usable = result.code === 0 && atLeast(version, GIT_FLOOR);
    return check("git", "Git", true, usable ? "ok" : "error", version, WORDS.gitRow, HELP.git, deps.gitPath);
  })();

  // The Git name and email: read from the global configuration, never written (the app never sets them).
  const identCheck = (async () => {
    if (deps.gitPath === null) return check("ident", WORDS.identLabel, false, "needsgit", null, WORDS.identNeedsGit, null);
    // A new empty folder inside the app's own folder, for this read alone, with the app's folder as Git's ceiling: no
    // repository is found, not even one in the app's folder itself. Removed afterwards, whatever the read did.
    let folder: string;
    let ceiling: string;
    try {
      ceiling = realpathSync.native(deps.identityCwd);
      folder = mkdtempSync(join(ceiling, IDENTITY_FOLDER_PREFIX));
    } catch (error) {
      return check("ident", WORDS.identLabel, false, "error", null, String((error as Error).message ?? error).slice(-300), null);
    }
    const read = (key: string) =>
      exec([deps.gitPath!, "--no-pager", "config", "--get", key], {
        cwd: folder,
        timeoutMs: IDENTITY_TIMEOUT_MS,
        maxOutputBytes: IDENTITY_OUTPUT_CAP,
        maxErrorBytes: IDENTITY_OUTPUT_CAP,
        env: identityEnv(ceiling),
      });
    let name: RunResult;
    let email: RunResult;
    try {
      [name, email] = await Promise.all([read("user.name"), read("user.email")]);
    } finally {
      rmSync(folder, { recursive: true, force: true });
    }
    // Exit 0 with the value; exit 1 when the key is not set; a value past the cap is cut, the read stopped;
    // anything else is a failed read.
    for (const result of [name, email]) {
      if (result.code !== 0 && result.code !== 1 && !result.truncated) {
        return check("ident", WORDS.identLabel, false, "error", null, result.stderr.trim().slice(-300) || `exit ${result.code}`, null);
      }
    }
    const values = [name, email].map((result) => (result.code === 0 || result.truncated ? oneLine(result.stdout) : ""));
    return values.every((value) => value !== "")
      ? check("ident", WORDS.identLabel, false, "ok", null, values.join("\n"), null)
      : check("ident", WORDS.identLabel, false, "notset", null, "", null);
  })();

  const agentChecks = (async (): Promise<DoctorCheck[]> => {
    const labels = { claude: "Claude Code", codex: "Codex" } as const;
    const each = (state: CheckState, detail: string) => (["claude", "codex"] as const).map((id) => check(id, labels[id], false, state, null, detail, HELP[id]));
    // Before a workspace is open the agents are not checked: a neutral state, not an error (design §6 S1).
    if (workspace === null) return each("later", "");
    if (python.prefix === null) return each("error", "Needs a Research OS folder and Python to check.");
    // `check` asks each CLI for its version and login in turn; a slow CLI can take a while.
    const result = await exec([...python.prefix, "os-harness/harness.py", "check"], { cwd: workspace, timeoutMs: 150_000 });
    const lines = parseHarnessCheck(result.stdout);
    return (["claude", "codex"] as const).map((id) => {
      const line = lines[id];
      if (line === undefined) {
        return check(id, labels[id], false, "error", null, (result.stderr || result.stdout).trim().slice(-300) || "harness check printed nothing", HELP[id]);
      }
      return check(id, labels[id], false, line.state, line.version, line.detail, HELP[id]);
    });
  })();

  const [uv, py, git, ident, agents] = await Promise.all([uvCheck, pythonCheck, gitCheck, identCheck, agentChecks]);
  const checks = [...(workspaceCheck ? [workspaceCheck] : []), uv, py, git, ident, ...agents];
  const blocker = newWorkspaceBlocker({
    uv: deps.uvPath !== null,
    pythonVersion: deps.uvPath !== null ? null : py.version,
    git: deps.gitPath !== null,
    gitVersion: git.version,
    template: deps.template,
  });
  return {
    at: (deps.now ?? (() => new Date()))().toISOString(),
    ready: isReady(checks, workspace !== null),
    checks,
    newWorkspace: { ready: blocker === null, blocker, gitVersion: git.version },
  };
}
