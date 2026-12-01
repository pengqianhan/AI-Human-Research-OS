// The installer check: what scripts/build.mjs and electron-builder.yml can put into an
// installer. Bundles are held by place; every other file in out/ is a file Git tracks,
// byte for byte, or the example's bundle. A check against mistakes, not against code
// written to defeat it (README.md, "The installer check", says what that leaves open).
// Node starts uv and nothing else (the openers below, on the desktop rows, start the
// tools that open installers); what Git tracks comes through the check's Python, by
// project_git.py's guarded Git.
//
//   node scripts/check-installer.ts
//       out/ (as built), electron-builder.yml, package.json, and none of the entries
//       electron-builder reads beside them unnamed (resources/, app/, www/,
//       electron-builder.env); exit 1 on any problem
//   node scripts/check-installer.ts packaged <release>
//       the unpacked app's resources folder under <release> (after electron-builder)
//   node scripts/check-installer.ts installers <release> <scratch>
//       each installer this OS built under <release>, opened under <scratch> (absent or
//       empty), its resources folder held to the same rules
//
// The template's expected files come from the command's own reader: the pinned Python
// loads new_workspace.py and lists, through read_plan and read_source, every file it
// needs to build with and without the example, with its SHA-256 and executable bit. The
// check imports nothing from the assembler (scripts/workspace-template.ts): its hash, its
// lookup of uv and of the pin, and its paths are its own. Both it and the build run
// os-ui/frontend/plugins/bundled.ts and this checkout's new_workspace.py.
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { accessSync, chmodSync, closeSync, constants, existsSync, fstatSync, lstatSync, mkdirSync, mkdtempSync, openSync, readFileSync, readSync, readdirSync, readlinkSync, realpathSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import path, { basename, delimiter, dirname, isAbsolute, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { BUNDLED_IDS } from "../../frontend/plugins/bundled.ts";

export const CLIENT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const REPO = resolve(CLIENT, "../..");
const TEMPLATE = "os-ui/workspace-template";

/** Where out/'s files other than bundles come from, in the checkout. */
export interface Sources {
  /** os-ui/frontend in the checkout, whose public/ and plugins' site/ folders must hold no link (the build copies through one). */
  frontend: string;
}

export const SOURCES: Sources = { frontend: join(REPO, "os-ui", "frontend") };

/** The check stops with one of these: one line, no stack. */
export class CheckError extends Error {}

export function sha256(file: string): string {
  return createHash("sha256").update(readFileSync(file)).digest("hex");
}

/** A program on PATH by name, absolute PATH entries only (on Windows `<name>.exe` first): the check's own lookup. */
export function findProgram(name: string, path: string = process.env.PATH ?? "", platform: NodeJS.Platform = process.platform): string | null {
  for (const dir of path.split(platform === "win32" ? ";" : delimiter)) {
    if (dir === "" || !isAbsolute(dir)) continue;
    for (const candidate of platform === "win32" ? [`${name}.exe`, name] : [name]) {
      const file = join(dir, candidate);
      try {
        if (!statSync(file).isFile()) continue;
        if (platform !== "win32") accessSync(file, constants.X_OK);
        return file;
      } catch {
        // not here
      }
    }
  }
  return null;
}

/**
 * The pinned Python through uv (`.python-version` at the root), as the check starts it: no download, no uv
 * configuration file (--no-config), isolated, no bytecode. Started from an empty folder (fromEmptyFolder).
 */
export function pinnedUv(root: string = REPO): string[] {
  const pin = readFileSync(join(root, ".python-version"), "utf8").trim();
  const uv = findProgram("uv");
  if (uv === null) throw new CheckError(`installer check: uv not found on PATH (the expected template is read with uv and Python ${pin})`);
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
    if (liesInside(realpathSync.native(checkout), realpathSync.native(dir))) throw new CheckError(`installer check: the temporary folder ${dir} is inside the checkout; set TMPDIR elsewhere`);
    return run(dir);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

/** The environment uv is started with: this process's, without VIRTUAL_ENV and CONDA_PREFIX (either would name the Python uv runs); every UV_* is kept. */
export function uvEnvironment(env: NodeJS.ProcessEnv = process.env): NodeJS.ProcessEnv {
  return Object.fromEntries(Object.entries(env).filter(([key]) => key.toUpperCase() !== "VIRTUAL_ENV" && key.toUpperCase() !== "CONDA_PREFIX"));
}

/**
 * What the template folder must hold: each source path's SHA-256 and executable bit, and the bundle's path (the one
 * file the map does not hold); and what Git tracks, by path, of the files out/ is held to (mode and blob id): the
 * template's sources, docs/brand/app-icon.png, and everything under os-ui/frontend/public/ and os-ui/frontend/plugins/.
 */
export interface Expected {
  files: Record<string, [string, boolean]>;
  bundle: string;
  tracked: Record<string, [string, string]>;
}

/** Names directly under the checkout's os-ui/frontend/public/ that vite would copy into renderer/'s bundle places: none may exist. */
export const PUBLIC_BUNDLE_PLACES = ["assets", "index.html"];

/** The tracked paths out/ is held to beside the template's: the brand icon, the renderer's public files, the plugins' folders. */
export const TRACKED_SOURCES = { icon: "docs/brand/app-icon.png", public: "os-ui/frontend/public/", plugins: "os-ui/frontend/plugins/" };

/**
 * The expected template, from new_workspace.py's own reader through the pinned Python (no bytecode, isolated), and
 * what Git tracks, by project_git's guarded Git (`ls-files -s`, read-only), the way check_workspace.py's own-content
 * reads it. A source with no .git, or no Git by project_git's rule, stops the check: then nothing in out/ can be held
 * to a tracked file.
 */
export function expectedTemplate(root: string = REPO): Expected {
  const probe = [
    "import hashlib, json, os, subprocess, sys, types",
    "from pathlib import Path",
    "root, name = Path(sys.argv[1]), sys.argv[2]",
    "def load(path, as_name):",
    "    module = types.ModuleType(as_name); module.__file__ = str(path); sys.modules[as_name] = module",
    "    exec(compile(path.read_bytes(), str(path), 'exec', dont_inherit=True), module.__dict__)",
    "    return module",
    `script = root / "${TEMPLATE}" / "new_workspace.py"`,
    "m = load(script, 'new_workspace_for_installer_check')",
    "try:",
    "    plans = [m.read_plan(script)]",
    "    if not os.path.lexists(root / '.git'):",
    "        print(json.dumps({'git': 'the source is not a Git checkout'})); sys.exit(0)",
    "    pg = load(root / 'research-skills-hub/open-paper-skills/research-project-manager/scripts/project_git.py', 'project_git_for_installer_check')",
    "    command, reason = pg.locate(root)",
    "    if command is None:",
    "        print(json.dumps({'git': f\"no Git by project_git's rule ({reason})\"})); sys.exit(0)",
    "    listed = subprocess.run([*command, *pg.guard_args(root / '.git', root), 'ls-files', '-z', '--stage', '--', '.'], cwd=root,",
    "                            env=pg.git_env(), stdin=subprocess.DEVNULL, capture_output=True, timeout=pg.DEADLINE)",
    "    if listed.returncode != 0:",
    "        print(json.dumps({'git': 'git ls-files failed: ' + listed.stderr.decode(errors='replace')[:300]})); sys.exit(0)",
    "    plans.append(m.read_plan(script, name))",
    `    rels = {"${TEMPLATE}/new_workspace.py", "${TEMPLATE}/manifest.json"}`,
    "    for plan in plans:",
    "        rels |= set(plan.copies) | set(plan.stubs.values())",
    "    files = {}",
    "    for rel in sorted(rels):",
    "        data, executable = m.read_source(root, rel)",
    "        files[rel] = [hashlib.sha256(data).hexdigest(), executable]",
    "    tracked = {}",
    "    wanted = {rel.encode('utf-8') for rel in rels}",
    `    icon, prefixes = ${JSON.stringify(TRACKED_SOURCES.icon)}.encode(), (${JSON.stringify(TRACKED_SOURCES.public)}.encode(), ${JSON.stringify(TRACKED_SOURCES.plugins)}.encode())`,
    "    for record in listed.stdout.split(b'\\0'):",
    "        if record:",
    "            meta, path = record.split(b'\\t', 1)",
    "            if path in wanted or path == icon or path.startswith(prefixes):  # filtered as bytes: another path need not be UTF-8",
    "                mode, oid, _stage = meta.decode().split()",
    "                tracked[path.decode('utf-8', 'replace')] = [mode, oid]",
    "    print(json.dumps({'files': files, 'bundle': plans[1].example.bundle, 'tracked': tracked}))",
    "except m.Refused as refused:",
    "    print(json.dumps({'refused': refused.reason, **refused.detail}))",
  ].join("\n");
  const python = pinnedUv(root);
  const name = (JSON.parse(readFileSync(join(root, TEMPLATE, "manifest.json"), "utf8")) as { example: { name: string } }).example.name;
  // The probe goes in on stdin ("-"), so no OS quotes it as an argument; uv starts from an empty folder.
  const done = fromEmptyFolder((cwd) => spawnSync(python[0]!, [...python.slice(1), "-", resolve(root), name], { cwd, env: uvEnvironment(), encoding: "utf8", input: probe, maxBuffer: 64 << 20 }), root);
  let answer: Record<string, unknown>;
  try {
    answer = JSON.parse((done.stdout ?? "").trim().split("\n").at(-1) ?? "") as Record<string, unknown>;
  } catch {
    throw new CheckError(`installer check: new_workspace.py's reader gave no answer (exit ${done.status}): ${(done.stderr ?? "").trim().slice(-300)}`);
  }
  if (answer.refused !== undefined) throw new CheckError(`installer check: new_workspace.py's reader refused the source: ${JSON.stringify(answer)}`);
  if (answer.git !== undefined) throw new CheckError(`installer check: no file in out/ can be held to what Git tracks: ${String(answer.git)}`);
  return answer as unknown as Expected;
}

/** Git's id for a file's bytes (`git hash-object`), computed here. */
export function blobId(file: string): string {
  const data = readFileSync(file);
  return createHash("sha1").update(`blob ${data.length}\0`).update(data).digest("hex");
}

/** A tracked entry that is a regular file (not a link, not a submodule). */
const REGULAR = ["100644", "100755"];

/** A file of out/ held to the file Git tracks at `rel`, byte for byte: null, or the line that says why not. */
function heldToTracked(expected: Expected, file: string, outRel: string, rel: string): string | null {
  const entry = expected.tracked[rel];
  if (entry === undefined || !REGULAR.includes(entry[0])) return `out/${outRel}: no file Git tracks at ${rel} to come from`;
  return blobId(file) === entry[1] ? null : `out/${outRel}: not the bytes of the tracked ${rel}`;
}

/**
 * Names electron-builder's folder walker drops wherever it copies a folder, whatever the patterns say: electron-builder
 * 26.15.3, builder-util/out/fs.js:68 (`if (name === ".DS_Store" || name === ".gitkeep") return null`). Every folder
 * copy goes through it: extraResources, and the AppImage target's second copy of the whole app folder into its stage
 * (app-builder-lib/out/targets/appimage/appImageUtil.js:24 and :59), which no extraResources entry reaches. So no file
 * the installer carries may have one of these names.
 */
export const WALKER_DROPS = [".DS_Store", ".gitkeep"];

/** The expected map with no file named so: else no installer would carry it, and the line says what to do instead. */
export function checkDropped(expected: Expected): string[] {
  return [...Object.keys(expected.files), expected.bundle]
    .filter((rel) => WALKER_DROPS.includes(rel.split("/").at(-1)!))
    .map((rel) => `workspace-template/${rel}: electron-builder's folder copy drops a file named ${rel.split("/").at(-1)} (builder-util/out/fs.js:68), so no installer would carry it; deliver it as a stub under another name (manifest.json "stubs", as stubs/gitignore gives .gitignore)`);
}

type Kind = "file" | "dir" | "link" | "other";

/** What lstat says `path` is: a link is never followed. */
function kindOf(path: string): Kind {
  const info = lstatSync(path);
  return info.isSymbolicLink() ? "link" : info.isDirectory() ? "dir" : info.isFile() ? "file" : "other";
}

/** Every entry below `folder` with its kind, links never followed. */
function entries(folder: string): [string, Kind][] {
  const found: [string, Kind][] = [];
  const walk = (dir: string) => {
    for (const name of readdirSync(dir).sort()) {
      const path = join(dir, name);
      const rel = relative(folder, path).split("\\").join("/");
      const kind = kindOf(path);
      found.push([rel, kind]);
      if (kind === "dir") walk(path);
    }
  };
  walk(folder);
  return found;
}

/**
 * The template folder against the expected map: every file it names, with its bytes (SHA-256) and executable bit,
 * and the bytes Git tracks at its path; the bundle as a regular file, and nothing else; no link, nothing but files
 * and folders. On Windows the executable bit is not compared: neither Node nor Python reports one there for these files.
 */
export function checkTemplate(folder: string, expected: Expected, platform: NodeJS.Platform = process.platform): string[] {
  const problems: string[] = [];
  const seen = new Set<string>();
  for (const [rel, kind] of entries(folder)) {
    if (kind === "dir") continue;
    if (kind !== "file") {
      problems.push(`workspace-template/${rel}: a ${kind}`);
      continue;
    }
    seen.add(rel);
    if (rel === expected.bundle) continue;
    const want = expected.files[rel];
    if (want === undefined) {
      problems.push(`workspace-template/${rel}: not a file the template names`);
      continue;
    }
    const path = join(folder, ...rel.split("/"));
    if (sha256(path) !== want[0]) problems.push(`workspace-template/${rel}: not the source's bytes`);
    if (platform !== "win32" && Boolean(lstatSync(path).mode & 0o100) !== want[1]) problems.push(`workspace-template/${rel}: not the source's executable bit`);
    const tracked = expected.tracked[rel];
    if (tracked === undefined || !REGULAR.includes(tracked[0]) || blobId(path) !== tracked[1]) problems.push(`workspace-template/${rel}: not the file Git tracks at ${rel}, byte for byte`);
  }
  for (const rel of [...Object.keys(expected.files), expected.bundle]) {
    if (!seen.has(rel)) problems.push(`workspace-template/${rel}: missing`);
  }
  return problems;
}

/** The top of out/ as the build writes it: each name and its kind. */
export const OUT_TOP: Record<string, "file" | "dir"> = {
  "main.cjs": "file",
  "main.cjs.map": "file", // esbuild's source map; electron-builder.yml leaves it out of the package
  "preload.cjs": "file",
  "preload.cjs.map": "file", // likewise
  "icon.png": "file",
  renderer: "dir",
  plugins: "dir",
  "workspace-template": "dir",
};

/**
 * out/ as built. Bundles are held by place: main.cjs, preload.cjs (and their maps, which the package leaves out),
 * renderer/index.html and renderer/assets/**, and each plugin's site/main.js where Git tracks its site/main.ts.
 * Everything else is held to a file Git tracks, byte for byte (an untracked or ignored file on disk is no source):
 * icon.png to docs/brand/app-icon.png; every other file of renderer/ to os-ui/frontend/public/ at the same path; every
 * other file of plugins/<id>/ to os-ui/frontend/plugins/<id>/ at the same path; the template to the expected map.
 * Also: exactly OUT_TOP at the top; plugins/ exactly the bundled ids; no link or other kind; no file named as
 * WALKER_DROPS; no file with a second name (a hard link); and no link under the checkout's public/ or a plugin's site/.
 */
export function checkOut(out: string, expected: Expected, ids: readonly string[] = BUNDLED_IDS, platform: NodeJS.Platform = process.platform, sources: Sources = SOURCES): string[] {
  if (!existsSync(out)) return [`${out}: missing (run the build first)`];
  const problems: string[] = [];
  const top = new Map(readdirSync(out).map((name) => [name, kindOf(join(out, name))]));
  for (const [name, kind] of top) {
    const want = OUT_TOP[name];
    if (want === undefined) problems.push(`out/${name}: not a name the build writes`);
    else if (kind !== want) problems.push(`out/${name}: a ${kind}, not a ${want}`);
  }
  for (const name of Object.keys(OUT_TOP)) if (!top.has(name)) problems.push(`out/${name}: missing`);
  if (top.get("icon.png") === "file") {
    const problem = heldToTracked(expected, join(out, "icon.png"), "icon.png", TRACKED_SOURCES.icon);
    if (problem !== null) problems.push(problem);
  }
  for (const [rel, kind] of entries(out)) {
    const name = rel.split("/").at(-1)!;
    const path = join(out, ...rel.split("/"));
    if (kind === "file" && WALKER_DROPS.includes(name)) problems.push(`out/${rel}: a file named ${name}, which electron-builder's folder copy drops`);
    if (kind === "file" && lstatSync(path).nlink > 1) problems.push(`out/${rel}: a file with another name too (a hard link)`);
    if (kind === "link" || kind === "other") {
      if (rel.startsWith("renderer/") || rel.startsWith("plugins/")) problems.push(`out/${rel}: a ${kind}`);
      continue;
    }
    if (kind !== "file") continue;
    if (rel.startsWith("renderer/")) {
      const inner = rel.slice("renderer/".length);
      if (inner === "index.html" || inner.startsWith("assets/")) continue; // vite's bundle, held by place
      const problem = heldToTracked(expected, path, rel, `${TRACKED_SOURCES.public}${inner}`);
      if (problem !== null) problems.push(problem);
    } else if (rel.startsWith("plugins/")) {
      const [, id, ...rest] = rel.split("/");
      const inner = rest.join("/");
      if (inner === "site/main.js" && expected.tracked[`${TRACKED_SOURCES.plugins}${id}/site/main.ts`] !== undefined) continue; // esbuild's bundle, held by place
      const problem = heldToTracked(expected, path, rel, `${TRACKED_SOURCES.plugins}${id}/${inner}`);
      if (problem !== null) problems.push(problem);
    }
  }
  for (const folder of ["public", ...ids.map((id) => `plugins/${id}/site`)]) {
    const at = join(sources.frontend, ...folder.split("/"));
    let kind: Kind;
    try {
      kind = kindOf(at);
    } catch {
      continue; // no such folder: nothing is copied from it
    }
    if (kind !== "dir") {
      problems.push(`the frontend's ${folder}: a ${kind} in the checkout, which the build would copy through`);
      continue;
    }
    for (const [rel, kind] of entries(at)) {
      if (kind === "link" || kind === "other") problems.push(`the frontend's ${folder}/${rel}: a ${kind} in the checkout, which the build would copy through`);
    }
  }
  // vite copies public/ into renderer/: what it holds as assets or index.html would land in a bundle place, unread.
  for (const name of PUBLIC_BUNDLE_PLACES) {
    try {
      lstatSync(join(sources.frontend, "public", name));
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code === "ENOENT") continue;
      throw error;
    }
    problems.push(`the frontend's public/${name}: in the checkout, where the build would put its content in a bundle place (renderer/${name}), which the check does not read`);
  }
  if (top.get("plugins") === "dir") {
    const present = readdirSync(join(out, "plugins"));
    for (const id of present) if (!ids.includes(id)) problems.push(`out/plugins/${id}: not a bundled plugin`);
    for (const id of ids) if (!present.includes(id)) problems.push(`out/plugins/${id}: missing`);
  }
  if (top.get("workspace-template") === "dir") problems.push(...checkTemplate(join(out, "workspace-template"), expected, platform));
  return problems;
}

// --- electron-builder.yml: a strict reader of the YAML this file uses, and the accept-list -------------------------

export type Yaml = string | boolean | null | Yaml[] | { [key: string]: Yaml };

export class ConfigError extends Error {}

/** A plain scalar electron-builder's YAML reader (js-yaml's core schema) reads as null; quoted, each is a string. */
const NULLS = ["null", "Null", "NULL", "~"];

/** A scalar: a quoted string, a flow list of plain scalars, true/false, null, or a plain scalar that YAML would read as one. */
function scalar(text: string, where: number): Yaml {
  const fail = (why: string): never => {
    throw new ConfigError(`electron-builder.yml line ${where}: ${why}`);
  };
  if (text.startsWith('"')) {
    const match = /^"((?:[^"\\]|\\["\\])*)"$/.exec(text);
    if (!match) fail("a double-quoted string this reader does not read");
    return match![1]!.replace(/\\(["\\])/g, "$1");
  }
  if (text.startsWith("'")) {
    const match = /^'((?:[^']|'')*)'$/.exec(text);
    if (!match) fail("a single-quoted string this reader does not read");
    return match![1]!.replace(/''/g, "'");
  }
  if (text.startsWith("[")) {
    if (!text.endsWith("]")) fail("a flow list this reader does not read");
    const inner = text.slice(1, -1).trim();
    return inner === "" ? [] : inner.split(",").map((item) => scalar(item.trim(), where));
  }
  if (/^[&*!|>{%@`,\]#?-]/.test(text) || text.includes(": ") || text.includes(" #") || text.endsWith(":")) fail(`a value this reader does not read: ${text}`);
  if (text === "true") return true;
  if (text === "false") return false;
  if (NULLS.includes(text)) return null;
  return text;
}

interface Line {
  indent: number;
  text: string;
  number: number;
}

/** A mapping with no prototype: a key such as __proto__ or constructor is an entry like any other, which the accept-list then refuses. */
const mapping = (): Record<string, Yaml> => Object.create(null) as Record<string, Yaml>;

/**
 * The parsed file; ConfigError on anything this reader does not know (an anchor, a tag, a block scalar, a flow mapping,
 * a second document, a duplicate key), on a control character anywhere (a tab, or a lone carriage return, which
 * electron-builder's YAML reader takes as a line break, in a comment too, and this one would not), and on a character
 * other than printable ASCII outside a comment.
 */
export function parseConfig(source: string): Yaml {
  const lines: Line[] = [];
  source.split(/\r?\n/).forEach((raw, i) => {
    if (/[\x00-\x1f\x7f]/.test(raw)) throw new ConfigError(`electron-builder.yml line ${i + 1}: a control character`);
    let text = raw;
    let quote: string | null = null;
    for (let j = 0; j < text.length; j++) {
      const c = text[j]!;
      if (quote !== null) {
        if (c === quote) quote = null;
      } else if (c === '"' || c === "'") quote = c;
      else if (c === "#" && (j === 0 || text[j - 1] === " ")) {
        text = text.slice(0, j);
        break;
      }
    }
    text = text.trimEnd();
    if (/[^\x20-\x7e]/.test(text)) throw new ConfigError(`electron-builder.yml line ${i + 1}: a character other than printable ASCII outside a comment`);
    if (text.trim() === "") return;
    if (text.trim() === "---" || text.trim() === "...") throw new ConfigError(`electron-builder.yml line ${i + 1}: a document marker`);
    lines.push({ indent: text.length - text.trimStart().length, text: text.trim(), number: i + 1 });
  });
  let at = 0;
  const pair = (line: Line, text: string): [string, string] => {
    const match = /^([A-Za-z0-9_.-]+):(?: (.*))?$/.exec(text);
    if (!match) throw new ConfigError(`electron-builder.yml line ${line.number}: not a key this reader reads: ${text}`);
    return [match[1]!, (match[2] ?? "").trim()];
  };
  const block = (indent: number): Yaml => {
    const first = lines[at];
    if (first === undefined || first.indent !== indent) throw new ConfigError(`electron-builder.yml line ${first?.number ?? "end"}: an empty value`);
    if (first.text === "-" || first.text.startsWith("- ")) {
      const list: Yaml[] = [];
      while (lines[at]?.indent === indent && (lines[at]!.text === "-" || lines[at]!.text.startsWith("- "))) {
        const line = lines[at]!;
        const rest = line.text.slice(1).trim();
        at++;
        if (/^[A-Za-z0-9_.-]+:( |$)/.test(rest)) {
          const map = mapping();
          const [key, value] = pair(line, rest);
          map[key] = value === "" ? block(indent + 2) : scalar(value, line.number);
          while (lines[at]?.indent === indent + 2 && !lines[at]!.text.startsWith("- ")) {
            const next = lines[at]!;
            at++;
            const [k, v] = pair(next, next.text);
            if (k in map) throw new ConfigError(`electron-builder.yml line ${next.number}: ${k} twice`);
            map[k] = v === "" ? block(indent + 4) : scalar(v, next.number);
          }
          list.push(map);
        } else {
          if (rest === "") throw new ConfigError(`electron-builder.yml line ${line.number}: an empty list item`);
          list.push(scalar(rest, line.number));
        }
      }
      return list;
    }
    const map = mapping();
    while (lines[at]?.indent === indent && !lines[at]!.text.startsWith("- ")) {
      const line = lines[at]!;
      at++;
      const [key, value] = pair(line, line.text);
      if (key in map) throw new ConfigError(`electron-builder.yml line ${line.number}: ${key} twice`);
      if (value === "") {
        const next = lines[at];
        if (next === undefined || next.indent <= indent) throw new ConfigError(`electron-builder.yml line ${line.number}: ${key} has no value`);
        map[key] = block(next.indent);
      } else map[key] = scalar(value, line.number);
    }
    return map;
  };
  const top = block(0);
  if (at !== lines.length) throw new ConfigError(`electron-builder.yml line ${lines[at]!.number}: indentation this reader does not read`);
  return top;
}

type Shape = "string" | "boolean" | "scalar" | "strings" | { [key: string]: Shape } | { list: Shape };

const TARGETS: Shape = { list: { target: "string", arch: "strings" } };

/** Every key electron-builder.yml may hold, at every level, and what its value is; anything else is refused. */
export const CONFIG_SHAPE: { [key: string]: Shape } = {
  appId: "string",
  productName: "string",
  copyright: "string",
  artifactName: "string",
  directories: { output: "string", buildResources: "string" },
  files: "strings",
  extraResources: { list: { from: "string", to: "string" } },
  icon: "string",
  asar: "boolean",
  publish: "scalar",
  mac: { category: "string", target: TARGETS, identity: "string", hardenedRuntime: "boolean" },
  win: { target: TARGETS },
  nsis: { oneClick: "boolean", perMachine: "boolean", allowToChangeInstallationDirectory: "boolean", buildUniversalInstaller: "boolean", shortcutName: "string" },
  linux: { category: "string", synopsis: "string", executableName: "string", syncDesktopName: "boolean", maintainer: "string", target: TARGETS },
};

/** Keys that would put more into the package or change what goes where: refused by name, wherever they appear. */
export const REFUSED_KEYS = ["extraFiles", "asarUnpack", "extends", "extraMetadata", "app"];

const isMapping = (value: Yaml | undefined): value is { [key: string]: Yaml } => typeof value === "object" && value !== null && !Array.isArray(value);

function shaped(value: Yaml, shape: Shape, where: string, problems: string[]): void {
  if (shape === "string" || shape === "boolean" || shape === "scalar") {
    const ok = shape === "scalar" ? value === null || (!Array.isArray(value) && typeof value !== "object") : typeof value === shape;
    if (!ok) problems.push(`electron-builder.yml ${where}: not a ${shape}`);
    return;
  }
  if (shape === "strings") {
    if (!Array.isArray(value) || value.some((item) => typeof item !== "string")) problems.push(`electron-builder.yml ${where}: not a list of strings`);
    return;
  }
  if ("list" in shape && Object.keys(shape).length === 1) {
    if (!Array.isArray(value)) return void problems.push(`electron-builder.yml ${where}: not a list`);
    value.forEach((item, i) => shaped(item, shape.list as Shape, `${where}[${i}]`, problems));
    return;
  }
  if (!isMapping(value)) return void problems.push(`electron-builder.yml ${where}: not a mapping`);
  for (const [key, child] of Object.entries(value)) {
    const path = where === "" ? key : `${where}.${key}`;
    if (REFUSED_KEYS.includes(key)) problems.push(`electron-builder.yml ${path}: refused (it would change what the package holds)`);
    else if (!Object.hasOwn(shape, key)) problems.push(`electron-builder.yml ${path}: a key this check does not know`);
    else shaped(child, (shape as Record<string, Shape>)[key]!, path, problems);
  }
}

/**
 * Values this check pins: the installers' names (artifactName, the one string that may hold a `${` macro), where they
 * go; the folder electron-builder takes installer files from by name (directories.buildResources: installer.nsh,
 * entitlements, license files, Linux package scripts), which must not exist (checkBeside); the icon; the asar; and no
 * publish provider (one puts app-update.yml into the package): a plain null, not the string "null".
 */
export const PINNED: Record<string, Yaml> = {
  artifactName: "SuperResearch-OS-${version}-${os}-${arch}.${ext}",
  "directories.output": "release",
  "directories.buildResources": "resources",
  icon: "out/icon.png",
  asar: true,
  publish: null,
};

/**
 * Entries beside electron-builder.yml that electron-builder reads with no key naming them: the pinned build-resources
 * folder; app/ or www/, either of which it packages in place of this folder when it holds a package.json
 * (app-builder-lib, computeDefaultAppDirectory); and electron-builder.env, which its command line loads into the
 * environment of what it starts and into `${env.X}` in config strings. None may exist (lstat, so a link counts too).
 */
export const UNNAMED_BESIDE: Record<string, string> = {
  resources: "a folder electron-builder takes installer files from by name (directories.buildResources)",
  app: "a folder electron-builder packages in place of this one when it holds a package.json",
  www: "a folder electron-builder packages in place of this one when it holds a package.json",
  "electron-builder.env": "a file electron-builder's command line loads into the environment of what it starts, and into ${env.X} in config strings",
};

export function checkBeside(client: string): string[] {
  const problems: string[] = [];
  for (const [name, what] of Object.entries(UNNAMED_BESIDE)) {
    try {
      lstatSync(join(client, name));
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code === "ENOENT") continue;
      throw error;
    }
    problems.push(`${name}: ${what}; this build has none`);
  }
  return problems;
}

/** package.json's scripts, exactly: a new one (a `postbuild`, say) runs with the build and could write into out/. */
export const SCRIPTS: Record<string, string> = {
  build: "node scripts/build.mjs",
  start: "node scripts/build.mjs && electron .",
  typecheck: "tsc --noEmit",
  test: 'node --test --test-timeout=600000 --import ../frontend/server/testGuard.ts "test/**/*.test.ts"',
  "test:e2e": 'node --test --test-concurrency=1 "e2e/**/*.test.ts"',
  package: "node scripts/build.mjs && electron-builder --publish never",
  "package:dir": "node scripts/build.mjs && electron-builder --dir --publish never",
};

/** Every string of the parsed file with where it is. */
function strings(value: Yaml, where: string): [string, string][] {
  if (typeof value === "string") return [[where, value]];
  if (Array.isArray(value)) return value.flatMap((item, i) => strings(item, `${where}[${i}]`));
  if (isMapping(value)) return Object.entries(value).flatMap(([key, child]) => strings(child, where === "" ? key : `${where}.${key}`));
  return [];
}

/** package.json keys through which electron-builder packs a project's dependencies (node_modules) into app.asar. */
const DEPENDENCY_KEYS = ["dependencies", "optionalDependencies", "peerDependencies", "bundleDependencies", "bundledDependencies"];

/**
 * electron-builder.yml and package.json against the accept-list: every key known, the pinned values, no `${` macro but
 * artifactName's, the sources only out/… (no `..`) and package.json, the template out of the asar, extraResources
 * exactly the template's folder; in package.json the scripts exactly SCRIPTS, no build key (it would replace this
 * file), no dependencies, and neither package for which electron-builder extends the configuration with a preset of
 * its own (react-scripts, electron-webpack).
 */
export function checkConfig(configText: string, packageJson: string): string[] {
  const problems: string[] = [];
  let config: Yaml;
  try {
    config = parseConfig(configText);
  } catch (error) {
    if (error instanceof ConfigError) return [error.message];
    throw error;
  }
  shaped(config, CONFIG_SHAPE, "", problems);
  for (const [path, want] of Object.entries(PINNED)) {
    const value = path.split(".").reduce<Yaml | undefined>((node, key) => (isMapping(node) ? node[key] : undefined), config);
    if (value !== want) problems.push(`electron-builder.yml ${path}: not ${JSON.stringify(want)} (a value this check pins)`);
  }
  for (const [where, text] of strings(config, "")) {
    if (where !== "artifactName" && text.includes("${")) problems.push(`electron-builder.yml ${where}: a \${ macro (electron-builder expands it, \${env.X} from the environment)`);
  }
  if (isMapping(config)) {
    const files = Array.isArray(config.files) ? config.files : [];
    for (const pattern of files) {
      if (typeof pattern !== "string") continue;
      const source = pattern.startsWith("!") ? pattern.slice(1) : pattern;
      const inOut = source.startsWith("out/") && !source.includes("\\") && !source.split("/").includes("..");
      if (!(inOut || source === "package.json")) problems.push(`electron-builder.yml files: ${pattern} is outside out/ and package.json`);
    }
    if (!files.includes("!out/workspace-template/**")) problems.push("electron-builder.yml files: the template is not kept out of app.asar (!out/workspace-template/**)");
    const extra = Array.isArray(config.extraResources) ? config.extraResources : [];
    const folder = extra.filter((item) => isMapping(item) && item.from === "out/workspace-template" && item.to === "workspace-template");
    if (extra.length !== 1 || folder.length !== 1) problems.push("electron-builder.yml extraResources: not exactly the template's folder (from: out/workspace-template, to: workspace-template)");
  }
  let pkg: Record<string, unknown>;
  try {
    pkg = JSON.parse(packageJson) as Record<string, unknown>;
  } catch {
    return [...problems, "package.json: not JSON"];
  }
  const scripts = (typeof pkg.scripts === "object" && pkg.scripts !== null ? pkg.scripts : {}) as Record<string, unknown>;
  const sorted = (map: Record<string, unknown>) => JSON.stringify(Object.entries(map).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)));
  if (sorted(scripts) !== sorted(SCRIPTS)) problems.push("package.json: scripts are not exactly the ones this check pins (a new one runs with npm and could write into out/)");
  if ("build" in pkg) problems.push("package.json: a build key (electron-builder configuration outside electron-builder.yml)");
  for (const key of DEPENDENCY_KEYS) if (key in pkg) problems.push(`package.json: ${key} (electron-builder packs a project's dependencies into app.asar)`);
  const named = (key: string) => Object.keys((pkg[key] ?? {}) as object);
  for (const preset of ["react-scripts", "electron-webpack"]) {
    if (named("dependencies").includes(preset) || named("devDependencies").includes(preset)) problems.push(`package.json: ${preset} (electron-builder then extends this configuration with its preset)`);
  }
  return problems;
}

// --- The packaged app ------------------------------------------------------------------------------------------------

/** An entry an OS's resources folder may hold beside app.asar and workspace-template/: its name or a pattern of names, its kind, and what it is. */
export interface Accepted {
  name: string | RegExp;
  kind: Kind;
  what: string;
  /** A folder that must hold nothing. */
  empty?: boolean;
  /** Where it is held, and how: in the unpacked app ("unpacked") or an installer (by extension), required or optional. A name pattern that is required needs at least one entry. */
  forms: Record<string, "required" | "optional">;
}

/** Where a resources folder is read: the unpacked app, or inside an installer of this extension. */
export type Form = "unpacked" | ".deb" | ".AppImage" | ".dmg" | ".exe";

/**
 * What each OS's resources folder holds beside app.asar and workspace-template/, from the desktop rows of PR 7 (the
 * unpacked app, and each installer opened): required where every row showed it, optional only where the rows and
 * electron-builder's source show it may or may not be there. Anything else fails.
 */
export const PACKAGED_ENTRIES: Partial<Record<NodeJS.Platform, Accepted[]>> = {
  darwin: [
    { name: "icon.icns", kind: "file", what: "the app icon, which electron-builder makes from out/icon.png", forms: { unpacked: "required", ".dmg": "required" } },
    {
      name: /^[a-z]{2,3}(_[A-Z]{2}|_[0-9]{3})?\.lproj$/,
      kind: "dir",
      empty: true,
      what: "a locale folder of Electron's app bundle (af.lproj to zh_TW.lproj, 55 in the rows), by which macOS lists the languages the app offers; each is empty",
      forms: { unpacked: "required", ".dmg": "required" },
    },
  ],
  linux: [
    {
      name: "apparmor-profile",
      kind: "file",
      what: "the deb target's AppArmor profile, which the .deb installs so that Chromium's sandbox works on Ubuntu 24.04; written into the unpacked app by that target (app-builder-lib/out/targets/FpmTarget.js:145), so in an AppImage only when that target wrote it before the AppImage's copy (targets are built in parallel)",
      forms: { unpacked: "required", ".deb": "required", ".AppImage": "optional" },
    },
  ],
  win32: [
    {
      name: "elevate.exe",
      kind: "file",
      what: "electron-builder's helper for NSIS targets that starts a program with administrator rights (electron-updater runs an update's installer with it)",
      forms: { unpacked: "required", ".exe": "required" },
    },
  ],
};

const accepts = (entry: Accepted, name: string) => (typeof entry.name === "string" ? entry.name === name : entry.name.test(name));

/** Every path an asar archive holds, from its header (a pickled JSON index); ConfigError when the header cannot be read. */
export function asarPaths(file: string): string[] {
  const fd = openSync(file, "r");
  try {
    const size = fstatSync(fd).size;
    const head = Buffer.alloc(8);
    if (readSync(fd, head, 0, 8, 0) !== 8 || head.readUInt32LE(0) !== 4) throw new ConfigError(`${file}: not an asar header`);
    const headerSize = head.readUInt32LE(4);
    if (headerSize < 8 || headerSize > size - 8 || headerSize > 64 << 20) throw new ConfigError(`${file}: an asar header of ${headerSize} bytes`);
    const header = Buffer.alloc(headerSize); // a short read leaves zeros, which the checks below refuse
    readSync(fd, header, 0, headerSize, 8);
    const length = header.readUInt32LE(4);
    if (length > headerSize - 8) throw new ConfigError(`${file}: an asar index longer than its header`);
    let index: unknown;
    try {
      index = JSON.parse(header.toString("utf8", 8, 8 + length));
    } catch {
      throw new ConfigError(`${file}: an asar index that is not JSON`);
    }
    const paths: string[] = [];
    const walk = (node: unknown, prefix: string) => {
      const files = typeof node === "object" && node !== null ? (node as { files?: unknown }).files : undefined;
      if (typeof files !== "object" || files === null) throw new ConfigError(`${file}: an asar index without files at ${prefix || "/"}`);
      for (const [name, child] of Object.entries(files)) {
        const path = prefix === "" ? name : `${prefix}/${name}`;
        paths.push(path);
        if (typeof child === "object" && child !== null && "files" in child) walk(child, path);
      }
    };
    walk(index, "");
    return paths;
  } finally {
    closeSync(fd);
  }
}

/**
 * An app's resources folder, unpacked or inside an installer (`form`): app.asar a file (holding no
 * out/workspace-template), workspace-template/ a folder as expected, and beside them only the entries the OS's table
 * holds for this form, each of its kind (a folder the table marks empty holding nothing), each required one there;
 * anything unread or unnamed fails.
 */
export function checkPackaged(resources: string, expected: Expected, platform: NodeJS.Platform, form: Form = "unpacked", named: Accepted[] | undefined = PACKAGED_ENTRIES[platform]): string[] {
  if (named === undefined) return [`no accepted entries for ${platform}`];
  const here = named.filter((entry) => entry.forms[form] !== undefined);
  const problems: string[] = [];
  const present = new Map((existsSync(resources) ? readdirSync(resources) : []).map((name) => [name, kindOf(join(resources, name))]));
  for (const [name, kind] of present) {
    if (name === "app.asar" || name === "workspace-template") continue;
    const entry = here.find((accepted) => accepts(accepted, name));
    if (entry === undefined) problems.push(`resources/${name}: not an entry the package may hold`);
    else if (kind !== entry.kind) problems.push(`resources/${name}: a ${kind}, not a ${entry.kind}`);
    else if (entry.empty === true && readdirSync(join(resources, name)).length > 0) problems.push(`resources/${name}: not empty`);
  }
  for (const entry of here) {
    if (entry.forms[form] === "required" && ![...present.keys()].some((name) => accepts(entry, name))) problems.push(`resources/${String(entry.name)}: missing (${entry.what.split(",")[0]})`);
  }
  const asar = present.get("app.asar");
  if (asar === undefined) problems.push("resources/app.asar: missing");
  else if (asar !== "file") problems.push(`resources/app.asar: a ${asar}, not a file`);
  else {
    try {
      const inside = asarPaths(join(resources, "app.asar")).filter((path) => path === "out/workspace-template" || path.startsWith("out/workspace-template/"));
      if (inside.length > 0) problems.push(`resources/app.asar: holds ${inside[0]}`);
    } catch (error) {
      if (!(error instanceof ConfigError)) throw error;
      problems.push(error.message);
    }
  }
  const template = present.get("workspace-template");
  if (template === undefined) problems.push("resources/workspace-template: missing");
  else if (template !== "dir") problems.push(`resources/workspace-template: a ${template}, not a dir`);
  else problems.push(...checkTemplate(join(resources, "workspace-template"), expected, platform));
  return problems;
}

/** The folder's two digests, as the assembled step prints them: of its sorted lines with the executable bit, and bytes only. */
export function digests(folder: string): string {
  const lines: [string, string][] = entries(folder)
    .filter(([, kind]) => kind !== "dir")
    .map(([rel, kind]) => {
      const path = join(folder, ...rel.split("/"));
      if (kind === "file") return [`${rel} ${lstatSync(path).mode & 0o100 ? "x" : "-"} ${sha256(path)}`, `${rel} ${sha256(path)}`];
      return kind === "link" ? [`${rel} l ${readlinkSync(path)}`, `${rel} l ${readlinkSync(path)}`] : [`${rel} ? -`, `${rel} ? -`];
    });
  const hash = (text: string[]) => createHash("sha256").update(text.sort().join("\n")).digest("hex");
  return `digest ${hash(lines.map(([withBit]) => withBit))} entries=${lines.length}; bytes ${hash(lines.map(([, bytes]) => bytes))}`;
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

/** What a row prints of a resources folder, for reading the rows against one another: its top level, what the *.lproj folders hold, and the template's digests. */
export function describeResources(resources: string): string[] {
  const names = readdirSync(resources).sort();
  const lines = [`resources: ${names.filter((name) => !name.endsWith(".lproj")).join(" ")}`];
  const locales = names.filter((name) => name.endsWith(".lproj"));
  if (locales.length > 0) {
    const inside = locales.flatMap((name) => (kindOf(join(resources, name)) === "dir" ? readdirSync(join(resources, name)).sort().map((child) => `${name}/${child}`) : []));
    lines.push(`resources: ${locales.length} *.lproj (${locales[0]} to ${locales.at(-1)}); inside them: ${inside.length === 0 ? "nothing" : inside.join(" ")}`);
  }
  if (names.includes("workspace-template") && kindOf(join(resources, "workspace-template")) === "dir") lines.push(`workspace-template: ${digests(join(resources, "workspace-template"))}`);
  return lines;
}

// --- The installers ----------------------------------------------------------------------------------------------------

/** The installers each OS's desktop row builds (its targets in desktop.yml), by extension. */
export const INSTALLERS: Partial<Record<NodeJS.Platform, string[]>> = { darwin: [".dmg"], linux: [".deb", ".AppImage"], win32: [".exe"] };

/** The start of every installer's name (artifactName in electron-builder.yml); other files in release/ are not installers. */
export const ARTIFACT_PREFIX = "SuperResearch-OS-";

/** An installer opened: a folder to search for the app's resources, and what undoes the opening (a disk image's detach). */
export interface Opened {
  root: string;
  close?: () => void;
}

export type Opener = (installer: string, into: string) => Opened;

function program(name: string, path?: string): string {
  const found = path ?? findProgram(name);
  if (found === null || !existsSync(found)) throw new CheckError(`${name} not found, so this installer cannot be opened here`);
  return found;
}

/**
 * A tool the openers start, with a deadline: anything but exit 0 fails, an exit with no status included (killed by a
 * signal, or past the deadline), with what it said last on stderr.
 */
export function runTool(file: string, args: string[], cwd: string, timeout = 10 * 60_000): void {
  const done = spawnSync(file, args, { cwd, encoding: "utf8", stdio: ["ignore", "ignore", "pipe"], maxBuffer: 64 << 20, timeout });
  if (done.status === 0) return;
  const how = done.error ? done.error.message : done.status === null ? `on ${done.signal ?? "no status"}` : String(done.status);
  throw new CheckError(`${basename(file)} ${args[0]} exited ${how}: ${(done.stderr ?? "").trim().slice(-300)}`);
}

function files(folder: string): string[] {
  return readdirSync(folder).flatMap((name) => {
    const path = join(folder, name);
    const kind = kindOf(path);
    return kind === "dir" ? files(path) : kind === "file" ? [path] : [];
  });
}

/** How each installer is opened, every extraction under `into`. */
/** A disk image's mount, detached; forced when a plain detach fails. */
function detach(hdiutil: string, mount: string, cwd: string): void {
  try {
    runTool(hdiutil, ["detach", mount], cwd);
  } catch {
    runTool(hdiutil, ["detach", "-force", mount], cwd);
  }
}

/**
 * A disk image attached read-only at a mount point this check names, under `into`: an attach that fails or runs out
 * of time after mounting is still detached there, by that name, before its failure is reported.
 */
export function openDmg(hdiutil: string, timeout?: number): Opener {
  return (file, into) => {
    const mount = join(into, "mount");
    mkdirSync(mount);
    try {
      runTool(hdiutil, ["attach", "-readonly", "-nobrowse", "-noautoopen", "-mountpoint", mount, file], into, timeout);
    } catch (error) {
      try {
        detach(hdiutil, mount, into);
      } catch {
        // nothing was mounted there, or the detach failed too: the attach's failure is the one reported
      }
      throw error;
    }
    return { root: mount, close: () => detach(hdiutil, mount, into) };
  };
}

/** How each installer is opened, every extraction under `into`. */
export const OPENERS: Record<string, Opener> = {
  ".deb": (file, into) => {
    runTool(program("dpkg-deb"), ["-x", file, into], into);
    return { root: into };
  },
  ".AppImage": (file, into) => {
    chmodSync(file, 0o755);
    runTool(file, ["--appimage-extract"], into); // the AppImage's own runtime writes squashfs-root/ here; no FUSE needed
    return { root: join(into, "squashfs-root") };
  },
  ".dmg": (file, into) => openDmg(program("hdiutil", "/usr/bin/hdiutil"))(file, into), // by its full path, never a bare name on macOS
  ".exe": (file, into) => {
    // NSIS: the installer holds the app as one more 7-Zip archive, $PLUGINSDIR/app-<arch>.7z.
    const sevenZip = program("7z");
    const outer = join(into, "installer");
    runTool(sevenZip, ["x", "-y", `-o${outer}`, file], into);
    const packages = files(outer).filter((path) => /^app-[A-Za-z0-9]+\.7z$/.test(basename(path)));
    if (packages.length !== 1) throw new CheckError(`${packages.length} app packages (app-*.7z) in the NSIS installer, not one`);
    const app = join(into, "app");
    runTool(sevenZip, ["x", "-y", `-o${app}`, packages[0]!], into);
    return { root: app };
  },
};

/** Every folder named resources or Resources below `root` (links not followed) that holds app.asar as a file; a folder it cannot list fails. */
export function findResources(root: string, depth = 8): string[] {
  const found: string[] = [];
  const walk = (dir: string, level: number) => {
    let names: string[];
    try {
      names = readdirSync(dir).sort();
    } catch (error) {
      throw new CheckError(`cannot list ${relative(root, dir).split("\\").join("/") || "."}: ${(error as NodeJS.ErrnoException).code ?? String(error)}`);
    }
    if ((basename(dir) === "resources" || basename(dir) === "Resources") && names.includes("app.asar") && kindOf(join(dir, "app.asar")) === "file") found.push(dir);
    if (level === depth) return;
    for (const name of names) if (kindOf(join(dir, name)) === "dir") walk(join(dir, name), level + 1);
  };
  if (existsSync(root)) walk(root, 0);
  return found;
}

/**
 * Each installer of this OS under `release` (at least one of each kind it builds), opened under `scratch` (absent or
 * empty), its one resources folder held to checkPackaged. An installer that cannot be opened, or holds no resources
 * folder or more than one, fails.
 */
export function checkInstallers(release: string, scratch: string, expected: Expected, platform: NodeJS.Platform, openers: Record<string, Opener> = OPENERS, log: (line: string) => void = console.log): string[] {
  const kinds = INSTALLERS[platform];
  if (kinds === undefined) return [`no installers known for ${platform}`];
  if (existsSync(scratch) && readdirSync(scratch).length > 0) return [`${scratch}: not empty`];
  const problems: string[] = [];
  const names = existsSync(release) ? readdirSync(release).sort() : [];
  for (const ext of kinds) {
    const installers = names.filter((name) => name.startsWith(ARTIFACT_PREFIX) && name.endsWith(ext) && kindOf(join(release, name)) === "file");
    if (installers.length === 0) problems.push(`release: no ${ARTIFACT_PREFIX}*${ext}, the installer this OS builds`);
    for (const name of installers) {
      const into = join(scratch, name);
      mkdirSync(into, { recursive: true });
      let opened: Opened | undefined;
      try {
        opened = openers[ext]!(join(release, name), into);
        const found = findResources(opened.root);
        if (found.length !== 1) {
          problems.push(`${name}: ${found.length} resources folders holding app.asar, not one`);
          continue;
        }
        log(`${name}: ${relative(opened.root, found[0]!).split("\\").join("/")}`);
        for (const line of describeResources(found[0]!)) log(`${name}: ${line}`);
        problems.push(...checkPackaged(found[0]!, expected, platform, ext as Form).map((problem) => `${name}: ${problem}`));
      } catch (error) {
        if (!(error instanceof CheckError)) throw error;
        problems.push(`${name}: ${error.message}`);
      } finally {
        try {
          opened?.close?.();
        } catch (error) {
          if (!(error instanceof CheckError)) throw error;
          problems.push(`${name}: ${error.message}`);
        }
      }
    }
  }
  return problems;
}

function report(problems: string[], passed: string): number {
  for (const problem of problems) console.log(`installer check: ${problem}`);
  console.log(problems.length === 0 ? `installer check: passed (${passed})` : `installer check: FAILED (${problems.length})`);
  return problems.length === 0 ? 0 : 1;
}

function main(argv: string[]): number {
  const [command, ...rest] = argv;
  if (command === undefined) {
    const expected = expectedTemplate();
    return report(
      [
        ...checkDropped(expected),
        ...checkOut(join(CLIENT, "out"), expected),
        ...checkConfig(readFileSync(join(CLIENT, "electron-builder.yml"), "utf8"), readFileSync(join(CLIENT, "package.json"), "utf8")),
        ...checkBeside(CLIENT),
      ],
      `out/ with ${Object.keys(expected.files).length} template files and the bundle; electron-builder.yml; package.json`,
    );
  }
  if (command === "packaged" && rest[0]) {
    const expected = expectedTemplate();
    const resources = existsSync(resolve(rest[0])) ? resourcesFolder(resolve(rest[0])) : null;
    if (resources === null) return report(["release: no unpacked app with app.asar"], "");
    console.log(`installer check: packaged: ${relative(resolve(rest[0]), resources).split("\\").join("/")}`);
    for (const line of describeResources(resources)) console.log(`installer check: packaged: ${line}`);
    return report(checkPackaged(resources, expected, process.platform), `the unpacked app's resources on ${process.platform}`);
  }
  if (command === "installers" && rest[0] && rest[1]) {
    const expected = expectedTemplate();
    const problems = checkInstallers(resolve(rest[0]), resolve(rest[1]), expected, process.platform, OPENERS, (line) => console.log(`installer check: ${line}`));
    return report(problems, `each ${(INSTALLERS[process.platform] ?? []).join(" and ")} installer on ${process.platform}`);
  }
  console.log("usage: node scripts/check-installer.ts [packaged <release> | installers <release> <scratch>]");
  return 2;
}

if (process.argv[1] !== undefined && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    process.exitCode = main(process.argv.slice(2));
  } catch (error) {
    if (!(error instanceof CheckError)) throw error;
    console.error(error.message);
    process.exitCode = 1;
  }
}
