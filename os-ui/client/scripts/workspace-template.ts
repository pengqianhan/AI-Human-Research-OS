// The workspace template the installer carries (os-ui/workspace-template/manifest.json):
// the folder scripts/build.mjs assembles as out/workspace-template/, a source root that
// new_workspace.py runs from with no .git (its bundle route), and the probes the desktop
// workflow prints so that its rows can be read against one another.
//
//   node scripts/workspace-template.ts sources
//       the folder's files besides the bundle, as source paths, one per line
//   node scripts/workspace-template.ts digest <folder> [--list]
//       the folder's digests: SHA-256 of its sorted lines (path, executable bit, SHA-256),
//       and of the same lines without the bit (bytes only, equal across OSes)
//   node scripts/workspace-template.ts copy <folder> <to>
//       the folder copied to <to> (absent), each file with its mode; a link is refused
//   node scripts/workspace-template.ts compare <folder> <scratch>
//       a workspace without and with the example, built from <folder> (the bundle route)
//       and from this checkout (the repository route), each under <scratch>, compared
//       file for file (bytes, executable bit, link targets, both .git folders included)
//   node scripts/workspace-template.ts packaged <release> <scratch>
//       the unpacked app's resources folder under <release>: its top level, the packaged
//       template's digests, and the same comparison from it (each file against the
//       expected map is the installer check's: scripts/check-installer.ts)
//
// Every workspace is built under <scratch>, which must be absent or empty; Python is the
// pinned one, through uv (as the client runs it), and no program is the macOS shim.
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { chmodSync, copyFileSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, readlinkSync, realpathSync, rmSync } from "node:fs";
import type { Stats } from "node:fs";
import { tmpdir } from "node:os";
import path, { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { which } from "../src/main/python.ts";

export const CLIENT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const REPO = resolve(CLIENT, "../..");
export const TEMPLATE = "os-ui/workspace-template";

interface Manifest {
  copies: { files: string[] };
  stubs: { files: Record<string, string> };
  example: { name: string; bundle: string; copies: Record<string, string>; stubs: Record<string, string> };
}

/** A build stops with one of these: one line, no stack. */
export class BuildError extends Error {}

export function readManifest(root: string = REPO): Manifest {
  return JSON.parse(readFileSync(join(root, TEMPLATE, "manifest.json"), "utf8")) as Manifest;
}

export function pinnedPython(root: string = REPO): string {
  return readFileSync(join(root, ".python-version"), "utf8").trim();
}

/** Every file the folder holds besides the example's bundle, as source paths: what new_workspace.py opens to build with and without the example. */
export function templateSources(manifest: Manifest): string[] {
  const stub = (src: string) => `${TEMPLATE}/${src}`;
  return [
    ...new Set([
      `${TEMPLATE}/new_workspace.py`,
      `${TEMPLATE}/manifest.json`,
      ...manifest.copies.files,
      ...Object.values(manifest.stubs.files).map(stub),
      ...Object.values(manifest.example.copies).map(stub),
      ...Object.values(manifest.example.stubs).map(stub),
    ]),
  ].sort();
}

/** Whether `rel` below `root` is a regular file reached with no link at it or at a folder on the way (lstat at each name). */
function plainFile(root: string, rel: string): Stats | null {
  const parts = rel.split("/");
  try {
    for (let i = 1; i < parts.length; i++) {
      if (!lstatSync(join(root, ...parts.slice(0, i))).isDirectory()) return null;
    }
    const info = lstatSync(join(root, ...parts));
    return info.isFile() ? info : null;
  } catch {
    return null;
  }
}

const NAME = /^[A-Za-z0-9._-]+$/;
const DEVICES = new Set(["con", "prn", "aux", "nul", ...Array.from({ length: 10 }, (_, i) => `com${i}`), ...Array.from({ length: 10 }, (_, i) => `lpt${i}`)]);

/** Why `rel` is not a relative POSIX path of manifest names, or null: new_workspace.py's path_problem, the same rule in the same order. */
export function pathProblem(rel: unknown): string | null {
  if (typeof rel !== "string" || rel === "" || rel.includes("\0") || rel.includes("\\")) return "not-a-path";
  if (rel.startsWith("/") || /^[A-Za-z]:/.test(rel)) return "absolute";
  const parts = rel.split("/");
  if (parts.includes("..")) return "dotdot";
  if (parts.some((part) => part === "" || part === ".")) return "not-a-path";
  if (parts.some((part) => !NAME.test(part) || part.endsWith(".") || DEVICES.has(part.split(".")[0]!.toLowerCase()))) return "not-a-name";
  if (parts.some((part) => part.toLowerCase() === ".git")) return "git-path";
  return null;
}

/**
 * Copies each source file to `dest` at the same relative path with its mode. Every path is first held to the
 * manifest's path rules (pathProblem), all of them before anything is copied; a source that is a link, sits below
 * one, or is not a regular file is refused.
 */
export function assemble(root: string, dest: string, manifest: Manifest = readManifest(root)): string[] {
  const files = templateSources(manifest);
  for (const rel of files) {
    const problem = pathProblem(rel);
    if (problem !== null) throw new BuildError(`build: the workspace template's source ${JSON.stringify(rel)} is not a path the manifest may name (${problem})`);
  }
  for (const rel of files) {
    const info = plainFile(root, rel);
    if (info === null) throw new BuildError(`build: the workspace template's source ${rel} is missing, a link, or not a regular file`);
    const to = join(dest, ...rel.split("/"));
    mkdirSync(dirname(to), { recursive: true });
    copyFileSync(join(root, ...rel.split("/")), to);
    chmodSync(to, info.mode & 0o777);
  }
  return files;
}

/**
 * The pinned Python through uv, found as the client finds it (never the macOS shim): the command prefix, with -I -B.
 * No download, and no uv configuration file read (--no-config); started from an empty folder (fromEmptyFolder).
 */
export function uvPython(pin: string): string[] {
  const uv = which("uv", process.env.PATH ?? "");
  if (uv === null) throw new BuildError(`build: uv not found on PATH (the workspace template's bundle is built with uv and Python ${pin})`);
  return [uv, "run", "--no-config", "--no-project", "--no-python-downloads", "--python", pin, "--", "python", "-I", "-B"];
}

/** Whether `dir` is `checkout` or lies inside it, by `paths`' rules (a folder on another drive gives an absolute relative path: outside). */
export function liesInside(checkout: string, dir: string, paths: path.PlatformPath = path): boolean {
  const rel = paths.relative(checkout, dir);
  return rel === "" || !(rel === ".." || rel.startsWith(`..${paths.sep}`) || paths.isAbsolute(rel));
}

/**
 * `run` with a new empty folder outside the checkout, removed after: the folder uv is started from, so a .venv or uv
 * configuration in the checkout is not the one uv finds from where it starts. Inside or outside is decided on real
 * paths (a temporary folder spelled through a link can lie inside), and every path given to what runs there is
 * absolute. uv can still choose another Python of the pinned version (a .venv in a parent of this folder, or
 * UV_PYTHON_PREFERENCE); the README says what that leaves.
 */
export function fromEmptyFolder<T>(run: (cwd: string) => T, checkout: string = REPO): T {
  const dir = mkdtempSync(join(tmpdir(), "uv-start-"));
  try {
    if (liesInside(realpathSync.native(checkout), realpathSync.native(dir))) throw new BuildError(`build: the temporary folder ${dir} is inside the checkout; set TMPDIR elsewhere`);
    return run(dir);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

/** The environment uv is started with: this process's, without VIRTUAL_ENV and CONDA_PREFIX (either would name the Python uv runs); every UV_* is kept. */
export function uvEnvironment(env: NodeJS.ProcessEnv = process.env): NodeJS.ProcessEnv {
  return Object.fromEntries(Object.entries(env).filter(([key]) => key.toUpperCase() !== "VIRTUAL_ENV" && key.toUpperCase() !== "CONDA_PREFIX"));
}

export interface CommandRun {
  code: number | null;
  failure: string;
  events: Record<string, unknown>[];
}

/** new_workspace.py through `python` with --json, started from an empty folder: its exit and events. Its stderr (a log for people) passes through. */
export function runCommand(python: string[], script: string, args: string[]): CommandRun {
  const done = fromEmptyFolder((cwd) =>
    spawnSync(python[0]!, [...python.slice(1), resolve(script), ...args, "--json"], {
      cwd,
      env: uvEnvironment(),
      encoding: "utf8",
      stdio: ["ignore", "pipe", "inherit"],
      maxBuffer: 64 << 20,
    }),
  );
  const events: Record<string, unknown>[] = [];
  for (const line of (done.stdout ?? "").split("\n")) {
    if (line.trim() === "") continue;
    try {
      events.push(JSON.parse(line) as Record<string, unknown>);
    } catch {
      // not an event
    }
  }
  const failure = done.error ? done.error.message : `status ${done.status ?? done.signal}`;
  return { code: done.status, failure, events };
}

function tokens(event: Record<string, unknown>): string {
  return Object.entries(event)
    .filter(([key]) => key !== "event" && key !== "reason")
    .map(([key, value]) => `${key}=${typeof value === "string" ? value : JSON.stringify(value)}`)
    .join(" ");
}

/** The example's bundle, built by the checkout's new_workspace.py into `out`; the done event. */
export function buildBundle(root: string, out: string, python: string[], pin: string): Record<string, unknown> {
  const run = runCommand(python, join(root, TEMPLATE, "new_workspace.py"), ["--build-example-bundle", resolve(out)]);
  const last = run.events.at(-1);
  if (last?.event === "done") return last;
  if (last?.event === "failed") throw new BuildError(`build: the example's bundle: ${String(last.reason)} ${tokens(last)}`.trimEnd());
  throw new BuildError(`build: uv exited (${run.failure}) before the example's bundle began; if Python ${pin} is not installed: uv python install ${pin}`);
}

export function sha256(file: string): string {
  return createHash("sha256").update(readFileSync(file)).digest("hex");
}

/**
 * Every entry under `folder`, sorted, links not followed: "path x|- sha256" for a file, "path l target" for a link,
 * "path ? -" for anything else. With `modes` false a file is "path sha256": bytes only, so a row that reports no
 * executable bit (Windows) reads as equal to the others when the bytes are.
 */
export function listing(folder: string, modes = true): string[] {
  const lines: string[] = [];
  const walk = (dir: string) => {
    for (const name of readdirSync(dir).sort()) {
      const path = join(dir, name);
      const rel = relative(folder, path).split("\\").join("/");
      const info = lstatSync(path);
      if (info.isDirectory()) walk(path);
      else if (info.isFile()) lines.push(modes ? `${rel} ${info.mode & 0o100 ? "x" : "-"} ${sha256(path)}` : `${rel} ${sha256(path)}`);
      else if (info.isSymbolicLink()) lines.push(`${rel} l ${readlinkSync(path)}`);
      else lines.push(`${rel} ? -`);
    }
  };
  walk(folder);
  return lines.sort();
}

export function digest(lines: string[]): string {
  return createHash("sha256").update(lines.join("\n")).digest("hex");
}

/** The folder's two digests in one line: with modes (as commit A's rows printed it), and bytes only. */
export function digests(folder: string): string {
  const lines = listing(folder);
  return `digest ${digest(lines)} entries=${lines.length}; bytes ${digest(listing(folder, false))}`;
}

/** The Python and the Git new_workspace.py uses here: uv's pinned Python, and project_git's choice of Git. */
export function tools(python: string[], root: string = REPO): string[] {
  const probe = [
    "import subprocess, sys, types",
    "p = sys.argv[1]",
    "m = types.ModuleType('project_git_probe'); m.__file__ = p; sys.modules[m.__name__] = m",
    "exec(compile(open(p, 'rb').read(), p, 'exec'), m.__dict__)",
    "git = m.find_git(m.git_env())",
    "version = subprocess.run([git, '--version'], env=m.git_env(), capture_output=True, text=True).stdout.strip() if git else ''",
    "print('python', sys.version.split()[0], sys.executable)",
    "print('git (project_git)', git, version)",
  ].join("\n");
  const pg = join(root, "research-skills-hub/open-paper-skills/research-project-manager/scripts/project_git.py");
  const done = fromEmptyFolder((cwd) => spawnSync(python[0]!, [...python.slice(1), "-c", probe, resolve(pg)], { cwd, env: uvEnvironment(), encoding: "utf8" }));
  return [`uv ${python[0]}`, ...(done.stdout ?? "").trim().split("\n"), ...(done.status === 0 ? [] : [`probe failed: ${done.stderr}`])];
}

function emptyFolder(path: string): void {
  if (existsSync(path) && readdirSync(path).length > 0) throw new BuildError(`${path} is not empty`);
  mkdirSync(path, { recursive: true });
}

/**
 * A workspace without and with the example from `folder` (no .git there: the bundle route) and from `root` (the
 * repository route), each under `scratch`; prints each done event and the comparison, and returns whether the
 * workspaces are file for file and commit for commit the same. Left out: times, the done events' `target`, and the
 * example's `from` (bundle against repository, by design).
 */
export function compareBuilds(folder: string, scratch: string, root: string = REPO): boolean {
  const pin = pinnedPython(root);
  const python = uvPython(pin);
  const name = readManifest(root).example.name;
  emptyFolder(scratch);
  for (const line of tools(python, root)) console.log(`template: ${line}`);
  console.log(`template: .git in the folder: ${existsSync(join(folder, ".git")) ? "yes" : "no"}`);
  const bundle = join(folder, ...readManifest(folder).example.bundle.split("/"));
  console.log(`template: bundle sha256 ${existsSync(bundle) ? sha256(bundle) : "(none)"}`);
  let same = true;
  for (const [mode, extra] of [["plain", []], ["example", ["--example", name]]] as const) {
    const done: Record<string, Record<string, unknown>> = {};
    for (const [from, source] of [["template", folder], ["checkout", root]] as const) {
      const target = join(scratch, `${from}-${mode}`);
      const run = runCommand(python, join(source, TEMPLATE, "new_workspace.py"), [resolve(target), ...extra]);
      const last = run.events.at(-1) ?? {};
      console.log(`template: ${mode} from the ${from}: ${JSON.stringify(last)}`);
      if (last.event !== "done") return false;
      done[from] = last;
    }
    const strip = (event: Record<string, unknown>) => {
      const { target: _target, ...rest } = event;
      const example = rest.example as Record<string, unknown> | undefined;
      if (example) {
        const { from: _from, ...kept } = example;
        rest.example = kept;
      }
      return JSON.stringify(rest);
    };
    if (strip(done.template!) !== strip(done.checkout!)) {
      console.log(`template: ${mode}: the done events differ`);
      same = false;
    }
    const a = listing(join(scratch, `template-${mode}`));
    const b = listing(join(scratch, `checkout-${mode}`));
    const only = (x: string[], y: string[]) => x.filter((line) => !y.includes(line));
    const [left, right] = [only(a, b), only(b, a)];
    if (left.length > 0 || right.length > 0) {
      same = false;
      for (const line of left.slice(0, 20)) console.log(`template: ${mode}: from the folder only: ${line}`);
      for (const line of right.slice(0, 20)) console.log(`template: ${mode}: from the checkout only: ${line}`);
    }
    const example = done.template!.example as Record<string, unknown> | undefined;
    console.log(`template: ${mode}: ${a.length} entries, digest ${digest(a)}, ${left.length + right.length} differences` +
      (example ? `; example ${String(example.commit)} from ${String(example.from)}` : ""));
  }
  console.log(`template: the builds from the folder and from the checkout are ${same ? "the same" : "NOT the same"}`);
  return same;
}

/** The unpacked app's resources folder under electron-builder's `release` folder: the one holding app.asar. */
export function resourcesFolder(release: string): string | null {
  for (const entry of readdirSync(release).sort()) {
    for (const candidate of [join(release, entry, "resources"), join(release, entry, "SuperResearch OS.app", "Contents", "Resources")]) {
      if (existsSync(join(candidate, "app.asar"))) return candidate;
    }
  }
  return null;
}

function main(argv: string[]): number {
  const [command, ...rest] = argv;
  if (command === "sources") {
    for (const rel of templateSources(readManifest())) console.log(rel);
    return 0;
  }
  if (command === "digest" && rest[0]) {
    if (rest[1] === "--list") for (const line of listing(resolve(rest[0]))) console.log(line);
    console.log(digests(resolve(rest[0])));
    return 0;
  }
  if (command === "copy" && rest[0] && rest[1]) {
    const [from, to] = [resolve(rest[0]), resolve(rest[1])];
    if (existsSync(to)) throw new BuildError(`${to} exists`);
    for (const line of listing(from)) {
      const [rel, kind] = line.split(" ");
      if (kind !== "x" && kind !== "-") throw new BuildError(`${rel} is not a regular file`);
      const target = join(to, ...rel!.split("/"));
      mkdirSync(dirname(target), { recursive: true });
      copyFileSync(join(from, ...rel!.split("/")), target);
      chmodSync(target, lstatSync(join(from, ...rel!.split("/"))).mode & 0o777);
    }
    return 0;
  }
  if (command === "compare" && rest[0] && rest[1]) {
    return compareBuilds(resolve(rest[0]), resolve(rest[1])) ? 0 : 1;
  }
  if (command === "packaged" && rest[0] && rest[1]) {
    const resources = resourcesFolder(resolve(rest[0]));
    if (resources === null) {
      console.log("packaged: no unpacked app with app.asar under the release folder");
      return 1;
    }
    console.log(`packaged: ${relative(resolve(rest[0]), resources)}: ${readdirSync(resources).sort().join(" ")}`);
    const folder = join(resources, "workspace-template");
    if (!existsSync(folder)) {
      console.log("packaged: workspace-template/ is not there");
      return 1;
    }
    // Each file against the expected map is the installer check's (scripts/check-installer.ts); here, the digests.
    console.log(`packaged: ${digests(folder)}`);
    return compareBuilds(folder, resolve(rest[1])) ? 0 : 1;
  }
  console.log("usage: node scripts/workspace-template.ts sources | digest <folder> [--list] | copy <folder> <to> | compare <folder> <scratch> | packaged <release> <scratch>");
  return 2;
}

if (process.argv[1] !== undefined && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    process.exitCode = main(process.argv.slice(2));
  } catch (error) {
    if (!(error instanceof BuildError)) throw error;
    console.error(error.message);
    process.exitCode = 1;
  }
}
