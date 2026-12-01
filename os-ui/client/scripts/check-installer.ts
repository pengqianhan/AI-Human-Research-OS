// The installer check: what scripts/build.mjs and electron-builder.yml can put into an
// installer. It guards the build script, the packaging config, and the template's
// manifest, on a clean checkout (CI's); it does not vouch for a local build from a
// checkout that holds untracked or ignored files, nor for a `-c.<key>=` override that
// a command line adds to electron-builder (README.md, "The installer check").
//
//   node scripts/check-installer.ts
//       out/ (as built), electron-builder.yml, package.json, and none of the folders
//       electron-builder reads beside them unnamed (resources/, app/, www/); exit 1 on
//       any problem
//   node scripts/check-installer.ts packaged <release>
//       the unpacked app's resources folder under <release> (after electron-builder)
//   node scripts/check-installer.ts installers <release> <scratch>
//       each installer this OS built under <release>, opened under <scratch> (absent or
//       empty), its resources folder held to the same rules
//
// The template's expected files come from the command's own reader: the pinned Python
// loads new_workspace.py and lists, through read_plan and read_source, every file it
// needs to build with and without the example, with its SHA-256 and executable bit. So
// the check reads neither the assembler's code nor its output to know what to expect.
import { spawnSync } from "node:child_process";
import { chmodSync, closeSync, existsSync, fstatSync, lstatSync, mkdirSync, openSync, readFileSync, readSync, readdirSync } from "node:fs";
import { basename, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { BUNDLED_IDS } from "../../frontend/plugins/bundled.ts";
import { which } from "../src/main/python.ts";
import { BuildError, CLIENT, REPO, TEMPLATE, digests, pinnedPython, readManifest, resourcesFolder, sha256, uvPython } from "./workspace-template.ts";

/** What the template folder must hold: each source path's SHA-256 and executable bit, and the bundle's path (the one file the map does not hold). */
export interface Expected {
  files: Record<string, [string, boolean]>;
  bundle: string;
}

/** The expected template, from new_workspace.py's own reader through the pinned Python (no bytecode, isolated). */
export function expectedTemplate(root: string = REPO): Expected {
  const probe = [
    "import hashlib, json, sys, types",
    "from pathlib import Path",
    "root, name = Path(sys.argv[1]), sys.argv[2]",
    `script = root / "${TEMPLATE}" / "new_workspace.py"`,
    "m = types.ModuleType('new_workspace_for_installer_check'); m.__file__ = str(script); sys.modules[m.__name__] = m",
    "exec(compile(script.read_bytes(), str(script), 'exec', dont_inherit=True), m.__dict__)",
    "try:",
    "    plans = [m.read_plan(script), m.read_plan(script, name)]",
    `    rels = {"${TEMPLATE}/new_workspace.py", "${TEMPLATE}/manifest.json"}`,
    "    for plan in plans:",
    "        rels |= set(plan.copies) | set(plan.stubs.values())",
    "    files = {}",
    "    for rel in sorted(rels):",
    "        data, executable = m.read_source(root, rel)",
    "        files[rel] = [hashlib.sha256(data).hexdigest(), executable]",
    "    print(json.dumps({'files': files, 'bundle': plans[1].example.bundle}))",
    "except m.Refused as refused:",
    "    print(json.dumps({'refused': refused.reason, **refused.detail}))",
  ].join("\n");
  const pin = pinnedPython(root);
  const python = uvPython(pin);
  // The probe goes in on stdin ("-"), so no OS quotes it as an argument.
  const done = spawnSync(python[0]!, [...python.slice(1), "-", root, readManifest(root).example.name], { cwd: root, encoding: "utf8", input: probe });
  let answer: Record<string, unknown>;
  try {
    answer = JSON.parse((done.stdout ?? "").trim().split("\n").at(-1) ?? "") as Record<string, unknown>;
  } catch {
    throw new BuildError(`installer check: new_workspace.py's reader gave no answer (exit ${done.status}): ${(done.stderr ?? "").trim().slice(-300)}`);
  }
  if (answer.refused !== undefined) throw new BuildError(`installer check: new_workspace.py's reader refused the source: ${JSON.stringify(answer)}`);
  return answer as unknown as Expected;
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
 * the bundle as a regular file, and nothing else; no link, nothing but files and folders. On Windows the executable
 * bit is not compared: neither Node nor Python reports one there for these files.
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

/** out/ as built: exactly OUT_TOP; renderer/ any files; plugins/ exactly the bundled ids, any files; the template as expected; no link anywhere. */
export function checkOut(out: string, expected: Expected, ids: readonly string[] = BUNDLED_IDS, platform: NodeJS.Platform = process.platform): string[] {
  if (!existsSync(out)) return [`${out}: missing (run the build first)`];
  const problems: string[] = [];
  const top = new Map(readdirSync(out).map((name) => [name, kindOf(join(out, name))]));
  for (const [name, kind] of top) {
    const want = OUT_TOP[name];
    if (want === undefined) problems.push(`out/${name}: not a name the build writes`);
    else if (kind !== want) problems.push(`out/${name}: a ${kind}, not a ${want}`);
  }
  for (const name of Object.keys(OUT_TOP)) if (!top.has(name)) problems.push(`out/${name}: missing`);
  for (const folder of ["renderer", "plugins"]) {
    if (top.get(folder) !== "dir") continue;
    for (const [rel, kind] of entries(join(out, folder))) {
      if (kind === "link" || kind === "other") problems.push(`out/${folder}/${rel}: a ${kind}`);
    }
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

export type Yaml = string | boolean | Yaml[] | { [key: string]: Yaml };

export class ConfigError extends Error {}

/** A scalar: a quoted string, a flow list of plain scalars, true/false, or a plain scalar that YAML would read as one. */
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

function shaped(value: Yaml, shape: Shape, where: string, problems: string[]): void {
  if (shape === "string" || shape === "boolean" || shape === "scalar") {
    const ok = shape === "scalar" ? !Array.isArray(value) && typeof value !== "object" : typeof value === shape;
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
  if (typeof value !== "object" || Array.isArray(value)) return void problems.push(`electron-builder.yml ${where}: not a mapping`);
  for (const [key, child] of Object.entries(value)) {
    const path = where === "" ? key : `${where}.${key}`;
    if (REFUSED_KEYS.includes(key)) problems.push(`electron-builder.yml ${path}: refused (it would change what the package holds)`);
    else if (!Object.hasOwn(shape, key)) problems.push(`electron-builder.yml ${path}: a key this check does not know`);
    else shaped(child, (shape as Record<string, Shape>)[key]!, path, problems);
  }
}

/**
 * Values this check pins: where the installers go; the folder electron-builder takes installer files from by name
 * (directories.buildResources: installer.nsh, entitlements, license files, Linux package scripts), which must not
 * exist (checkFolders); the icon; the asar; and no publish provider (one puts app-update.yml into the package).
 */
export const PINNED: Record<string, Yaml> = {
  "directories.output": "release",
  "directories.buildResources": "resources",
  icon: "out/icon.png",
  asar: true,
  publish: "null",
};

/**
 * Folders beside electron-builder.yml that electron-builder reads with no key naming them: the pinned build-resources
 * folder, and app/ or www/, either of which it packages in place of this folder when it holds a package.json
 * (app-builder-lib, computeDefaultAppDirectory). None may exist (lstat, so a link counts too).
 */
export const UNNAMED_FOLDERS: Record<string, string> = {
  resources: "a folder electron-builder takes installer files from by name (directories.buildResources)",
  app: "a folder electron-builder packages in place of this one when it holds a package.json",
  www: "a folder electron-builder packages in place of this one when it holds a package.json",
};

export function checkFolders(client: string): string[] {
  const problems: string[] = [];
  for (const [name, what] of Object.entries(UNNAMED_FOLDERS)) {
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

/**
 * Names electron-builder's folder walker drops wherever it copies a folder, extraResources included, whatever the
 * patterns say: electron-builder 26.15.3, builder-util/out/fs.js:68 (`if (name === ".DS_Store" || name === ".gitkeep")
 * return null`). A file named so reaches the package only as an extraResources entry of its own: a `from` that is one
 * file is copied directly (app-builder-lib/out/fileMatcher.js:276-283), with its mode and read bits added for all
 * (builder-util/out/fs.js:135-185). That copy and the folder's run together (Promise.all, fileMatcher.js:270), but
 * the folder copy never writes a dropped name and only makes folders (mkdir recursive, fs.js:252), so neither undoes
 * the other.
 */
export const WALKER_DROPS = [".DS_Store", ".gitkeep"];

export interface Resource {
  from: string;
  to: string;
}

/** extraResources as it must be: the template's folder, then one entry for each of its files whose name the walker drops. */
export function templateResources(expected: Expected): Resource[] {
  const dropped = [...Object.keys(expected.files), expected.bundle].filter((rel) => WALKER_DROPS.includes(rel.split("/").at(-1)!)).sort();
  return [
    { from: "out/workspace-template", to: "workspace-template" },
    ...dropped.map((rel) => ({ from: `out/workspace-template/${rel}`, to: `workspace-template/${rel}` })),
  ];
}

const shown = (entry: Resource) => `{from: ${entry.from}, to: ${entry.to}}`;

/** package.json keys through which electron-builder packs a project's dependencies (node_modules) into app.asar. */
const DEPENDENCY_KEYS = ["dependencies", "optionalDependencies", "peerDependencies", "bundleDependencies", "bundledDependencies"];

/**
 * electron-builder.yml and package.json against the accept-list: every key known, the sources only out/… (no `..`) and
 * package.json, the template out of the asar, extraResources exactly templateResources(expected); in package.json no
 * build key (it would replace this file), no dependencies, and neither package for which electron-builder extends the
 * configuration with a preset of its own (react-scripts, electron-webpack).
 */
export function checkConfig(configText: string, packageJson: string, expected: Expected): string[] {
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
    const value = path.split(".").reduce<Yaml | undefined>((node, key) => (typeof node === "object" && !Array.isArray(node) ? node[key] : undefined), config);
    if (value !== want) problems.push(`electron-builder.yml ${path}: not ${JSON.stringify(want)} (a value this check pins)`);
  }
  if (typeof config === "object" && !Array.isArray(config)) {
    const files = Array.isArray(config.files) ? config.files : [];
    for (const pattern of files) {
      if (typeof pattern !== "string") continue;
      const source = pattern.startsWith("!") ? pattern.slice(1) : pattern;
      const inOut = source.startsWith("out/") && !source.includes("\\") && !source.split("/").includes("..");
      if (!(inOut || source === "package.json")) problems.push(`electron-builder.yml files: ${pattern} is outside out/ and package.json`);
    }
    if (!files.includes("!out/workspace-template/**")) problems.push("electron-builder.yml files: the template is not kept out of app.asar (!out/workspace-template/**)");
    const extra = Array.isArray(config.extraResources) ? config.extraResources : [];
    const wanted = templateResources(expected).map(shown);
    const given = extra.map((item) => (typeof item === "object" && !Array.isArray(item) ? shown(item as unknown as Resource) : JSON.stringify(item)));
    const left = [...wanted];
    for (const entry of given) {
      const at = left.indexOf(entry);
      if (at >= 0) left.splice(at, 1);
      else problems.push(`electron-builder.yml extraResources: ${entry} is neither the template's folder nor a file of it the walker drops (or it is there twice)`);
    }
    for (const entry of left) {
      const name = entry.slice(entry.lastIndexOf("/") + 1, -1);
      problems.push(`electron-builder.yml extraResources: missing ${entry}${WALKER_DROPS.includes(name) ? ` (the folder's copy drops ${name})` : ""}`);
    }
  }
  let pkg: Record<string, unknown>;
  try {
    pkg = JSON.parse(packageJson) as Record<string, unknown>;
  } catch {
    return [...problems, "package.json: not JSON"];
  }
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
}

/**
 * What each OS's resources folder holds beside app.asar and workspace-template/, from the six desktop rows of PR 7's
 * commit A (the unpacked app's top level, the same on both rows of an OS). Anything else fails.
 */
export const PACKAGED_ENTRIES: Partial<Record<NodeJS.Platform, Accepted[]>> = {
  darwin: [
    { name: "icon.icns", kind: "file", what: "the app icon, which electron-builder makes from out/icon.png" },
    {
      name: /^[a-z]{2,3}(_[A-Z]{2}|_[0-9]{3})?\.lproj$/,
      kind: "dir",
      empty: true,
      what: "a locale folder of Electron's app bundle (af.lproj to zh_TW.lproj), by which macOS lists the languages the app offers; each is empty in Electron 44.4.5's own bundle",
    },
  ],
  linux: [{ name: "apparmor-profile", kind: "file", what: "the AppArmor profile electron-builder adds for Linux, which the .deb installs so that Chromium's sandbox works on Ubuntu 24.04" }],
  win32: [{ name: "elevate.exe", kind: "file", what: "electron-builder's helper for NSIS targets that starts a program with administrator rights (electron-updater runs an update's installer with it)" }],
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
 * An app's resources folder, unpacked or inside an installer: app.asar a file (holding no out/workspace-template),
 * workspace-template/ a folder as expected, and beside them only the entries the OS's table accepts, each of its kind
 * (a folder the table marks empty holding nothing); anything unread or unnamed fails.
 */
export function checkPackaged(resources: string, expected: Expected, platform: NodeJS.Platform, named: Accepted[] | undefined = PACKAGED_ENTRIES[platform]): string[] {
  if (named === undefined) return [`no accepted entries for ${platform}`];
  const problems: string[] = [];
  const present = new Map((existsSync(resources) ? readdirSync(resources) : []).map((name) => [name, kindOf(join(resources, name))]));
  for (const [name, kind] of present) {
    if (name === "app.asar" || name === "workspace-template") continue;
    const entry = named.find((accepted) => accepts(accepted, name));
    if (entry === undefined) problems.push(`resources/${name}: not an entry the package may hold`);
    else if (kind !== entry.kind) problems.push(`resources/${name}: a ${kind}, not a ${entry.kind}`);
    else if (entry.empty === true && readdirSync(join(resources, name)).length > 0) problems.push(`resources/${name}: not empty`);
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
  const found = path ?? which(name, process.env.PATH ?? "");
  if (found === null || !existsSync(found)) throw new BuildError(`${name} not found, so this installer cannot be opened here`);
  return found;
}

function run(file: string, args: string[], cwd: string): void {
  const done = spawnSync(file, args, { cwd, encoding: "utf8", stdio: ["ignore", "ignore", "pipe"], maxBuffer: 64 << 20, timeout: 10 * 60_000 });
  if (done.status !== 0) throw new BuildError(`${basename(file)} ${args[0]} exited ${done.error ? done.error.message : String(done.status ?? done.signal)}: ${(done.stderr ?? "").trim().slice(-300)}`);
}

function files(folder: string): string[] {
  return readdirSync(folder).flatMap((name) => {
    const path = join(folder, name);
    const kind = kindOf(path);
    return kind === "dir" ? files(path) : kind === "file" ? [path] : [];
  });
}

/** How each installer is opened, every extraction under `into`. */
export const OPENERS: Record<string, Opener> = {
  ".deb": (file, into) => {
    run(program("dpkg-deb"), ["-x", file, into], into);
    return { root: into };
  },
  ".AppImage": (file, into) => {
    chmodSync(file, 0o755);
    run(file, ["--appimage-extract"], into); // the AppImage's own runtime writes squashfs-root/ here; no FUSE needed
    return { root: join(into, "squashfs-root") };
  },
  ".dmg": (file, into) => {
    const hdiutil = program("hdiutil", "/usr/bin/hdiutil"); // by its full path, never a bare name on macOS
    const mount = join(into, "mount");
    mkdirSync(mount);
    run(hdiutil, ["attach", "-readonly", "-nobrowse", "-noautoopen", "-mountpoint", mount, file], into);
    return {
      root: mount,
      close: () => {
        try {
          run(hdiutil, ["detach", mount], into);
        } catch {
          run(hdiutil, ["detach", "-force", mount], into);
        }
      },
    };
  },
  ".exe": (file, into) => {
    // NSIS: the installer holds the app as one more 7-Zip archive, $PLUGINSDIR/app-<arch>.7z.
    const sevenZip = program("7z");
    const outer = join(into, "installer");
    run(sevenZip, ["x", "-y", `-o${outer}`, file], into);
    const packages = files(outer).filter((path) => /^app-[A-Za-z0-9]+\.7z$/.test(basename(path)));
    if (packages.length !== 1) throw new BuildError(`${packages.length} app packages (app-*.7z) in the NSIS installer, not one`);
    const app = join(into, "app");
    run(sevenZip, ["x", "-y", `-o${app}`, packages[0]!], into);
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
      throw new BuildError(`cannot list ${relative(root, dir).split("\\").join("/") || "."}: ${(error as NodeJS.ErrnoException).code ?? String(error)}`);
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
        problems.push(...checkPackaged(found[0]!, expected, platform).map((problem) => `${name}: ${problem}`));
      } catch (error) {
        if (!(error instanceof BuildError)) throw error;
        problems.push(`${name}: ${error.message}`);
      } finally {
        try {
          opened?.close?.();
        } catch (error) {
          if (!(error instanceof BuildError)) throw error;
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
        ...checkOut(join(CLIENT, "out"), expected),
        ...checkConfig(readFileSync(join(CLIENT, "electron-builder.yml"), "utf8"), readFileSync(join(CLIENT, "package.json"), "utf8"), expected),
        ...checkFolders(CLIENT),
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
    if (!(error instanceof BuildError)) throw error;
    console.error(error.message);
    process.exitCode = 1;
  }
}
