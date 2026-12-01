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
//
// The template's expected files come from the command's own reader: the pinned Python
// loads new_workspace.py and lists, through read_plan and read_source, every file it
// needs to build with and without the example, with its SHA-256 and executable bit. So
// the check reads neither the assembler's code nor its output to know what to expect.
import { spawnSync } from "node:child_process";
import { closeSync, existsSync, fstatSync, lstatSync, openSync, readFileSync, readSync, readdirSync } from "node:fs";
import { join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { BUNDLED_IDS } from "../../frontend/plugins/bundled.ts";
import { BuildError, CLIENT, REPO, TEMPLATE, pinnedPython, readManifest, sha256, uvPython } from "./workspace-template.ts";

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

/** package.json keys through which electron-builder packs a project's dependencies (node_modules) into app.asar. */
const DEPENDENCY_KEYS = ["dependencies", "optionalDependencies", "peerDependencies", "bundleDependencies", "bundledDependencies"];

/**
 * electron-builder.yml and package.json against the accept-list: every key known, the sources only out/… (no `..`) and
 * package.json, the template out of the asar, extraResources exactly the template's entry; in package.json no build
 * key (it would replace this file), no dependencies, and neither package for which electron-builder extends the
 * configuration with a preset of its own (react-scripts, electron-webpack).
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
    const template = extra.some((item) => typeof item === "object" && !Array.isArray(item) && item.from === "out/workspace-template" && item.to === "workspace-template");
    if (extra.length !== 1 || !template) problems.push("electron-builder.yml extraResources: not exactly the template's entry (from: out/workspace-template, to: workspace-template)");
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

/**
 * Entries an OS's unpacked resources folder holds beside app.asar and workspace-template/, each with what it is.
 * TO BE FILLED FROM THE DESKTOP ROWS (PR 7): what each row's packaged step lists, each entry named. Until then the
 * packaged check accepts nothing more, and it is not wired into desktop.yml.
 */
export const PACKAGED_ENTRIES: Partial<Record<NodeJS.Platform, Record<string, string>>> = {
  darwin: {},
  linux: {},
  win32: {},
};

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
 * The unpacked app's resources folder: app.asar a file (holding no out/workspace-template), workspace-template/ a
 * folder as expected, and only the named entries beside them; anything unread or unnamed fails.
 */
export function checkPackaged(resources: string, expected: Expected, platform: NodeJS.Platform, named: Record<string, string> | undefined = PACKAGED_ENTRIES[platform]): string[] {
  if (named === undefined) return [`no accepted entries for ${platform}`];
  const problems: string[] = [];
  const present = new Map((existsSync(resources) ? readdirSync(resources) : []).map((name) => [name, kindOf(join(resources, name))]));
  for (const name of present.keys()) {
    if (name !== "app.asar" && name !== "workspace-template" && !(name in named)) problems.push(`resources/${name}: not an entry the package may hold`);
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

function main(): number {
  const expected = expectedTemplate();
  const problems = [
    ...checkOut(join(CLIENT, "out"), expected),
    ...checkConfig(readFileSync(join(CLIENT, "electron-builder.yml"), "utf8"), readFileSync(join(CLIENT, "package.json"), "utf8")),
    ...checkFolders(CLIENT),
  ];
  for (const problem of problems) console.log(`installer check: ${problem}`);
  console.log(
    problems.length === 0
      ? `installer check: passed (out/ with ${Object.keys(expected.files).length} template files and the bundle; electron-builder.yml; package.json)`
      : `installer check: FAILED (${problems.length})`,
  );
  return problems.length === 0 ? 0 : 1;
}

if (process.argv[1] !== undefined && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    process.exitCode = main();
  } catch (error) {
    if (!(error instanceof BuildError)) throw error;
    console.error(error.message);
    process.exitCode = 1;
  }
}
