import { accessSync, constants, readFileSync, statSync } from "node:fs";
import { join, posix, win32 } from "node:path";
import { shimFor } from "../../../frontend/server/process.ts";
import type { IsShim } from "../../../frontend/server/process.ts";
import type { Runner } from "../../../frontend/server/types.ts";

export type Exists = (file: string) => boolean;

export const isExecutableFile: Exists = (file) => {
  try {
    if (!statSync(file).isFile()) return false;
    if (process.platform !== "win32") accessSync(file, constants.X_OK);
    return true;
  } catch {
    return false;
  }
};

/**
 * `which`: the first executable called `name` on `path`. On Windows only .com
 * and .exe count: the client spawns what it finds without a shell, and
 * spawn() refuses .bat and .cmd files, so a shim such as pyenv-win's uv.bat
 * must not hide a real uv.exe later on PATH. On macOS the /usr/bin shim
 * (isShim: /usr/bin/python3 is the same file as /usr/bin/git) is never the
 * answer: where it is the first match, there is no such program.
 */
export function which(
  name: string,
  path: string,
  platform: NodeJS.Platform = process.platform,
  exists: Exists = isExecutableFile,
  pathext = ".COM;.EXE",
  isShim: IsShim = shimFor(platform),
): string | null {
  const windows = platform === "win32";
  const dirs = path.split(windows ? ";" : ":").filter(Boolean);
  const exts = windows && !/\.[A-Za-z0-9]+$/.test(name) ? pathext.split(";").filter(Boolean) : [""];
  for (const dir of dirs) {
    for (const ext of exts) {
      const candidate = windows ? win32.join(dir, name + ext.toLowerCase()) : posix.join(dir, name);
      if (exists(candidate)) return isShim(candidate) ? null : candidate;
    }
  }
  return null;
}

/** The Microsoft Store's python.exe stubs open the Store instead of running Python. */
export function isStoreAlias(file: string): boolean {
  return /[\\/]WindowsApps[\\/]/i.test(file);
}

export interface PythonChoice {
  kind: "uv" | "python" | "none";
  /** Command prefix that runs a Python script; null when nothing usable is installed. */
  prefix: [string, ...string[]] | null;
  detail: string;
}

export function pinnedVersion(repoRoot: string): string | null {
  try {
    return readFileSync(join(repoRoot, ".python-version"), "utf8").trim() || null;
  } catch {
    return null;
  }
}

/** What a probe answers: the exit code, stdout and stderr combined, and stdout alone (what xcode-select -p prints). */
export interface ProbeResult {
  code: number;
  output: string;
  stdout: string;
}

/** How a probe runs: `env` edits the environment it would get (withoutProgramChoosers, for xcode-select). */
export interface ProbeOptions {
  env?: (base: NodeJS.ProcessEnv) => NodeJS.ProcessEnv;
}

/** Runs a short command and resolves to what it answered. */
export type Probe = (command: string[], options?: ProbeOptions) => Promise<ProbeResult>;

/** The probe the client runs: `run` in `cwd` for at most 15 s, with options.env applied; never rejects. */
export function runnerProbe(run: Runner, cwd: string): Probe {
  return (command, options) =>
    run(command, { cwd, timeoutMs: 15_000, env: options?.env }).then(
      (r) => ({ code: r.code, output: r.stdout + r.stderr, stdout: r.stdout }),
      (error: unknown) => ({ code: -1, output: String((error as Error).message ?? error), stdout: "" }),
    );
}

/** "Python 3.12.4" → true when at least `floor` (by default 3.11, what the generator needs). */
export function isRecentPython(output: string, floor: readonly [number, number] = [3, 11]): boolean {
  const match = /Python (\d+)\.(\d+)/.exec(output);
  if (match === null) return false;
  const major = Number(match[1]);
  const minor = Number(match[2]);
  return major > floor[0] || (major === floor[0] && minor >= floor[1]);
}

/**
 * On a Mac without the Command Line Tools, /usr/bin/python3 and /usr/bin/git
 * are stubs that pop an install dialog when run; ask xcode-select first. A
 * second layer now: on macOS both are the shim, which which() never returns.
 */
export async function isXcodeStub(bin: string, platform: NodeJS.Platform, probe: Probe): Promise<boolean> {
  if (platform !== "darwin" || !bin.startsWith("/usr/bin/")) return false;
  const tools = await probe(["/usr/bin/xcode-select", "-p"]);
  return tools.code !== 0;
}

/**
 * uv with the repository's pinned interpreter, as start.sh and verify.sh use
 * it; otherwise the first system Python that runs and is at least 3.11 (every
 * script the client calls is standard-library only). On macOS the
 * /usr/bin/python3 shim is never a candidate, nor probed: which() passes it
 * over, and nothing is put in its place (the developer folder's python3 is
 * 3.9, below the floor).
 */
export async function choosePython(options: {
  repoRoot: string;
  path: string;
  probe: Probe;
  platform?: NodeJS.Platform;
  exists?: Exists;
  version?: string | null;
  isShim?: IsShim;
  /** The oldest system Python accepted when uv is not found (default 3.11). */
  floor?: readonly [number, number];
}): Promise<PythonChoice> {
  const platform = options.platform ?? process.platform;
  const floor = options.floor ?? [3, 11];
  const find = (name: string) => which(name, options.path, platform, options.exists, undefined, options.isShim ?? shimFor(platform));
  const version = options.version !== undefined ? options.version : pinnedVersion(options.repoRoot);

  const uv = find("uv");
  if (uv !== null) {
    const pin = version ? ["--python", version] : [];
    return {
      kind: "uv",
      prefix: [uv, "run", "--no-project", ...pin, "--", "python"],
      detail: version ? `uv with Python ${version} (.python-version)` : "uv with its default Python",
    };
  }
  const candidates: [string, string[]][] =
    platform === "win32" ? [["py", ["-3"]], ["python", []], ["python3", []]] : [["python3", []], ["python", []]];
  const tried: string[] = [];
  for (const [name, args] of candidates) {
    const bin = find(name);
    if (bin === null || isStoreAlias(bin) || (await isXcodeStub(bin, platform, options.probe))) continue;
    const result = await options.probe([bin, ...args, "--version"]);
    if (result.code === 0 && isRecentPython(result.output, floor)) {
      return { kind: "python", prefix: [bin, ...args], detail: `${bin} ${args.join(" ")}`.trim() + " (uv not found)" };
    }
    tried.push(`${bin}: ${result.output.trim() || `exit ${result.code}`}`);
  }
  const why = tried.length > 0 ? `; tried ${tried.join(", ")}` : "";
  return { kind: "none", prefix: null, detail: `uv not found and no Python ${floor[0]}.${floor[1]}+ on PATH${why}` };
}
