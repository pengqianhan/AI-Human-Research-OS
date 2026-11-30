import { spawn } from "node:child_process";
import { accessSync, constants, readFileSync, realpathSync, statSync } from "node:fs";
import { posix, resolve, win32 } from "node:path";
import type { RunResult, Runner } from "./types.ts";

export type Exists = (file: string) => boolean;

/** A regular file this process may execute (on Windows, any regular file). */
export const isExecutableFile: Exists = (file) => {
  try {
    if (!statSync(file).isFile()) return false;
    if (process.platform !== "win32") accessSync(file, constants.X_OK);
    return true;
  } catch {
    return false;
  }
};

/** A path with its links followed, or null when it cannot be resolved. */
export type RealPath = (file: string) => string | null;

export const realPath: RealPath = (file) => {
  try {
    return realpathSync.native(file);
  } catch {
    return null;
  }
};

/**
 * The macOS shim. On macOS 78 files in /usr/bin (git, python3, pip3, make,
 * clang, ...) are this one file, which runs the program an xcrun cache names:
 * a file in the per-user temporary folder, or the one the variable xcrun_db
 * names. A project agent that can write the temporary folders can write that
 * cache, so the shim is never run (the rule os-harness/git_state.py and
 * research-project-manager's project_git.py also hold).
 */
export const SHIM = "/usr/bin/git";

/** Whether a file is the shim; tests inject one. */
export type IsShim = (file: string) => boolean;

/**
 * The shim by identity: the same file as /usr/bin/git by device and inode,
 * so /usr/bin/python3, another spelling of either, and a link to them all are
 * it. A file that cannot be looked at is not.
 */
export const isMacShim: IsShim = (file) => {
  try {
    const found = statSync(file);
    const shim = statSync(SHIM);
    return found.dev === shim.dev && found.ino === shim.ino;
  } catch {
    return false;
  }
};

/** The shim test for `platform`: only macOS has the shim. */
export function shimFor(platform: NodeJS.Platform): IsShim {
  return platform === "darwin" ? isMacShim : () => false;
}

/**
 * A variable that decides which program runs behind a path a lookup accepted,
 * or one xcrun reads: DEVELOPER_DIR, SDKROOT, and TOOLCHAINS (which
 * xcode-select and xcrun follow), xcrun_* in any case (xcrun_db names the
 * cache that maps a tool to a program), and DYLD_* and LD_*, which make the
 * dynamic loader load code into it (git_state.chooses_the_program, the twin).
 */
export function choosesTheProgram(key: string): boolean {
  const upper = key.toUpperCase();
  return ["DEVELOPER_DIR", "SDKROOT", "TOOLCHAINS"].includes(upper) || /^(XCRUN_|DYLD_|LD_)/.test(upper);
}

/** `env` without the variables that choose the program (choosesTheProgram), for Git and the xcode-select probe. */
export function withoutProgramChoosers(env: NodeJS.ProcessEnv): NodeJS.ProcessEnv {
  const out: NodeJS.ProcessEnv = {};
  for (const [key, value] of Object.entries(env)) if (!choosesTheProgram(key)) out[key] = value;
  return out;
}

/**
 * Whether `file` (resolved) lies in `folder` (resolved); a path that cannot be
 * resolved counts as inside, so it is not used. Folded on Windows.
 */
export function liesWithin(file: string, folder: string | undefined, platform: NodeJS.Platform = process.platform, real: RealPath = realPath): boolean {
  if (folder === undefined) return false;
  const windows = platform === "win32";
  const path = windows ? win32 : posix;
  const root = real(folder) ?? folder;
  const fold = (p: string) => (windows ? p.toLowerCase() : p);
  const r = real(file);
  return r === null || fold(r) === fold(root) || fold(r).startsWith(fold(root.endsWith(path.sep) ? root : root + path.sep));
}

/** What a lookup found: the program, or null; and whether the shim stood where it was found (its path is never given). */
export interface Lookup {
  file: string | null;
  shim: boolean;
}

/**
 * Where `name` runs from, looked up only in the absolute entries of `env`'s
 * PATH, or null. spawn() would also try the working folder: on Windows
 * libuv checks it before PATH, and on POSIX an empty or relative PATH entry
 * means it, so a program planted in a workspace could run in place of the
 * one meant. An absolute name is taken as it is; a name with a folder in it
 * is refused. On Windows only <name>.com and <name>.exe count, which spawn
 * runs without a shell; a .bat or .cmd never does. With `outside`, an entry
 * or a program whose real path lies inside that folder is skipped too (a
 * workspace's node_modules/.bin, which `npm run` puts first on PATH, or a
 * link elsewhere that points into it), and an absolute name there is
 * refused; `exists` and `real` are the two looks at the disk, which tests
 * replace together. On macOS the shim (isShim) is never the answer: where it
 * is what would be found, the lookup finds nothing, and `shim` says so, for a
 * caller that has a program to run in its place (findGit). The client's
 * which() (client/src/main/python.ts) is the older copy of these rules,
 * which still accepts relative entries.
 */
export function lookupProgram(
  name: string,
  env: NodeJS.ProcessEnv,
  platform: NodeJS.Platform = process.platform,
  exists: Exists = isExecutableFile,
  outside?: string,
  real: RealPath = realPath,
  isShim: IsShim = shimFor(platform),
): Lookup {
  const found = (file: string | null): Lookup => (file !== null && isShim(file) ? { file: null, shim: true } : { file, shim: false });
  const windows = platform === "win32";
  const path = windows ? win32 : posix;
  const within = (p: string): boolean => liesWithin(p, outside, platform, real);
  if (path.isAbsolute(name)) return found(within(name) ? null : name);
  if (/[\\/]/.test(name)) return found(null);
  const key = Object.keys(env).find((k) => (windows ? k.toUpperCase() === "PATH" : k === "PATH"));
  const absolute = windows ? (dir: string) => /^(?:[A-Za-z]:[\\/]|\\\\[^\\])/.test(dir) : (dir: string) => dir.startsWith("/");
  const dirs = String((key && env[key]) ?? "")
    .split(windows ? ";" : ":")
    .map((dir) => (windows ? dir.replace(/^"(.*)"$/, "$1") : dir))
    .filter(absolute);
  const names = !windows ? [name] : /\.[^.]*$/.test(name) ? (/\.(?:com|exe)$/i.test(name) ? [name] : []) : [`${name}.com`, `${name}.exe`];
  for (const dir of dirs) {
    // A program in an entry inside `outside` lies inside itself, so checking the program covers the entry.
    for (const candidate of names) {
      const file = path.join(dir, candidate);
      if (exists(file) && !within(file)) return found(file);
    }
  }
  return found(null);
}

/** What `xcode-select -p` answered: its exit code and its stdout alone (stderr is never read as part of a path). */
export interface SelectAnswer {
  code: number;
  stdout: string;
}

/**
 * The Git to run in place of the shim: `<developer folder>/usr/bin/git`, for
 * the folder `xcode-select -p` printed on stdout, as its real path. Accepted
 * only for exit 0 and one line holding an absolute path, naming a regular
 * executable outside `dir` (the workspace) that is not the shim; null for
 * anything else, as on a Mac without the Command Line Tools (the twins'
 * os-harness/git_state.py developer_git and project_git.developer_git).
 */
export function developerGit(answer: SelectAnswer, rule: { dir?: string; platform: NodeJS.Platform; exists: Exists; real: RealPath; isShim: IsShim }): string | null {
  if (answer.code !== 0) return null;
  const out = answer.stdout;
  const lines = (out.endsWith("\n") ? out.slice(0, -1) : out).split("\n");
  if (lines.length !== 1 || !lines[0]!.startsWith("/") || /[\0\r]/.test(lines[0]!)) return null;
  const resolved = rule.real(`${lines[0]!.replace(/\/+$/, "")}/usr/bin/git`);
  if (resolved === null || resolved === SHIM || rule.isShim(resolved) || !rule.exists(resolved)) return null;
  return liesWithin(resolved, rule.dir, rule.platform, rule.real) ? null : resolved;
}

/** lookupProgram's program alone: never the macOS shim. */
export function findProgram(
  name: string,
  env: NodeJS.ProcessEnv,
  platform: NodeJS.Platform = process.platform,
  exists: Exists = isExecutableFile,
  outside?: string,
  real: RealPath = realPath,
  isShim: IsShim = shimFor(platform),
): string | null {
  return lookupProgram(name, env, platform, exists, outside, real, isShim).file;
}

/**
 * A Runner that spawns real processes with `env`, or with what `options.env`
 * makes of it. Output is collected as bytes and decoded as UTF-8 once, so a
 * character split across two chunks survives, and `input` goes to stdin (how
 * a prompt or a key value travels).
 *
 * windowsHide gives each child its own hidden console. Without it the child
 * inherits the server's console, and once the terminal that started a
 * long-running server is gone, uv and python die at startup with 0xC0000142
 * (STATUS_DLL_INIT_FAILED) and no stderr.
 */
export function processRunner(env: NodeJS.ProcessEnv = process.env): Runner {
  return (command, options) =>
    new Promise<RunResult>((done, fail) => {
      const [bin, ...args] = command;
      if (bin === undefined) {
        fail(new Error("empty command"));
        return;
      }
      const base = { ...env, PYTHONIOENCODING: "utf-8" };
      const childEnv = options.env ? options.env(base) : base;
      let program = bin;
      if (options.lookup === "path") {
        const found = findProgram(bin, childEnv, process.platform, isExecutableFile, options.lookupOutside);
        if (found === null) {
          fail(Object.assign(new Error(`spawn ${bin} ENOENT (looked in the absolute PATH entries only)`), { code: "ENOENT" }));
          return;
        }
        program = found;
      }
      const child = spawn(program, args, { cwd: options.cwd, env: childEnv, windowsHide: true });
      const out = { chunks: [] as Buffer[], bytes: 0 };
      const err = { chunks: [] as Buffer[], bytes: 0 };
      let timedOut = false;
      let truncated = false;
      /**
       * Kills the child and, once it has exited, lets go of its stdout and
       * stderr. 'close' waits for every holder of those pipes, and a killed
       * child can leave one running: Git for Windows' cmd\git.exe starts
       * mingw64\bin\git.exe on the same pipes and waits for it, and kill()
       * (TerminateProcess) ends the launcher alone. Without this the result
       * waited for that process, past timeoutMs; now its next write fails.
       */
      const stop = () => {
        child.kill();
        const letGo = () => {
          child.stdout.destroy();
          child.stderr.destroy();
        };
        if (child.exitCode !== null || child.signalCode !== null) letGo();
        else child.once("exit", letGo);
      };
      const timer =
        options.timeoutMs === undefined
          ? undefined
          : setTimeout(() => {
              timedOut = true;
              stop();
            }, options.timeoutMs);
      child.stdout.on("data", (d: Buffer) => {
        if (truncated) return;
        const cap = options.maxOutputBytes;
        if (cap !== undefined && out.bytes + d.length > cap) {
          out.chunks.push(d.subarray(0, cap - out.bytes));
          out.bytes = cap;
          truncated = true;
          child.stdout.destroy();
          stop();
          return;
        }
        out.chunks.push(d);
        out.bytes += d.length;
      });
      child.stderr.on("data", (d: Buffer) => {
        const room = options.maxErrorBytes === undefined ? d.length : Math.max(0, options.maxErrorBytes - err.bytes);
        if (room === 0) return;
        err.chunks.push(room < d.length ? d.subarray(0, room) : d);
        err.bytes += Math.min(room, d.length);
      });
      child.on("error", (error) => {
        clearTimeout(timer);
        fail(error);
      });
      child.on("close", (code) => {
        clearTimeout(timer);
        const stdout = Buffer.concat(out.chunks).toString("utf8");
        let stderr = Buffer.concat(err.chunks).toString("utf8");
        if (timedOut) stderr += `\n[timed out after ${Math.round(options.timeoutMs! / 1000)} s]`;
        done({ code: timedOut ? -1 : (code ?? -1), stdout, stderr, truncated, timedOut });
      });
      child.stdin.on("error", () => {}); // a child that exits without reading stdin is not an error
      child.stdin.end(options.input ?? "", "utf8");
    });
}

/** The repository-pinned interpreter through uv, with no project sync (as verify.sh runs it). */
export function uvPython(repoRoot: string, uv = "uv"): [string, ...string[]] {
  const version = readFileSync(resolve(repoRoot, ".python-version"), "utf8").trim();
  return [uv, "run", "--no-project", "--python", version, "--", "python"];
}

/** A failed child's own words, else its exit code: the text an endpoint reports. */
export function failureText(result: RunResult, limit = 500): string {
  const output = (result.stderr || result.stdout).trim();
  const exit = ` (exit ${result.code})`;
  return (output ? `${output}${exit}` : `process failed${exit}`).slice(-limit);
}

export function errorText(error: unknown, limit = 800): string {
  const err = error as { message?: string };
  return (err?.message ?? String(error)).slice(-limit);
}
