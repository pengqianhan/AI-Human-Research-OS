/** Shared helpers for the server tests (node --test); not loaded by the app. */
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, isAbsolute, join } from "node:path";
import { developerGit, isExecutableFile, isMacShim, lookupProgram, realPath, shimFor, withoutProgramChoosers } from "./process.ts";
import type { ApiContext, ApiRequest, RunResult } from "./types.ts";

/**
 * What a test runs for `name` (a Python, by name or path): on macOS each match in an absolute PATH entry that is
 * not the /usr/bin shim (isMacShim: /usr/bin/python3 is the same file as /usr/bin/git), in order, so no test runs
 * the shim; elsewhere the name itself, as before.
 */
export function programsPastTheShim(name: string, env: NodeJS.ProcessEnv = process.env): string[] {
  if (process.platform !== "darwin") return [name];
  if (isAbsolute(name)) return isMacShim(name) ? [] : [name];
  const dirs = (env.PATH ?? "").split(":").filter((dir) => dir.startsWith("/"));
  return dirs.map((dir) => join(dir, name)).filter((file) => isExecutableFile(file) && !isMacShim(file));
}

/**
 * A name no program has: on macOS, where the rule finds no Git, the tests run this, so each that needs Git fails
 * (the minimum-version test first: "the git these tests run is at least the minimum") and none runs `git` by
 * name, which with PATH unset is /usr/bin/git, the shim.
 */
export const NO_GIT_ON_MACOS = "git-not-found-the-macos-shim-is-never-run";

/**
 * The Git the tests run, by the desktop client's rule (findGit): the first in an absolute PATH entry, and on
 * macOS, where that is the /usr/bin/git shim, the developer folder's Git that xcode-select names, so no test
 * runs the shim. Where there is none: on macOS NO_GIT_ON_MACOS; elsewhere "git" by name, so a test that needs
 * Git fails as it did.
 */
export function testGit(env: NodeJS.ProcessEnv = process.env, platform: NodeJS.Platform = process.platform): string {
  const found = lookupProgram("git", env, platform);
  if (!found.shim) return found.file ?? (platform === "darwin" ? NO_GIT_ON_MACOS : "git");
  const select = spawnSync("/usr/bin/xcode-select", ["-p"], { env: withoutProgramChoosers(env), encoding: "utf8" });
  const answer = { code: select.status ?? -1, stdout: select.stdout ?? "" };
  return developerGit(answer, { platform, exists: isExecutableFile, real: realPath, isShim: shimFor(platform) }) ?? NO_GIT_ON_MACOS;
}

export const TEST_GIT: string = testGit();

export interface Call {
  command: string[];
  cwd: string;
  input?: string;
}

/** A Runner that records each call and answers with `answer(call)`. */
export function fakeRunner(answer: (call: Call) => RunResult | Promise<RunResult> = () => ok("")) {
  const calls: Call[] = [];
  const run = async (command: readonly string[], options: { cwd: string; input?: string }) => {
    const call = { command: [...command], cwd: options.cwd, input: options.input };
    calls.push(call);
    return answer(call);
  };
  return { run, calls };
}

export function ok(stdout: string): RunResult {
  return { code: 0, stdout, stderr: "" };
}

export function fail(code: number, stderr: string, stdout = ""): RunResult {
  return { code, stdout, stderr };
}

/** A temporary directory with the given files (path → content). */
export function tempTree(files: Record<string, string> = {}): string {
  const root = mkdtempSync(join(tmpdir(), "os-ui-server-"));
  for (const [path, content] of Object.entries(files)) {
    const full = join(root, path);
    mkdirSync(dirname(full), { recursive: true });
    writeFileSync(full, content);
  }
  return root;
}

export function context(repoRoot: string, overrides: Partial<ApiContext> = {}): ApiContext {
  return {
    repoRoot,
    python: () => ["py"],
    run: fakeRunner().run,
    sessionsDir: join(repoRoot, "os-harness/sessions"),
    publicWikiDir: null,
    regenerate: async () => null,
    ...overrides,
  };
}

export function request(method: string, path: string, body?: unknown, query = ""): ApiRequest {
  return {
    method,
    path,
    query: new URLSearchParams(query),
    json: async () => (typeof body === "string" ? (JSON.parse(body) as unknown) : (body ?? {})),
  };
}

/** One JSONL trace in os-harness's format: a header, then records. */
export function writeTrace(sessionsDir: string, id: string, meta: Record<string, unknown>, events: Record<string, unknown>[]) {
  mkdirSync(sessionsDir, { recursive: true });
  const lines = [{ id, ...meta }, ...events].map((r) => JSON.stringify(r));
  writeFileSync(join(sessionsDir, `${id}.jsonl`), lines.join("\n") + "\n");
}
