// scripts/check-installer.ts: one test per rule, on fixtures built in the temporary folder, and the expected map
// from new_workspace.py's own reader against the manifest.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { chmodSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, describe, test } from "node:test";
import type { TestContext } from "node:test";
import {
  INSTALLERS,
  PACKAGED_ENTRIES,
  WALKER_DROPS,
  asarPaths,
  checkConfig,
  checkFolders,
  checkInstallers,
  checkOut,
  checkPackaged,
  checkTemplate,
  describeResources,
  expectedTemplate,
  findResources,
  templateResources,
} from "../scripts/check-installer.ts";
import type { Accepted, Expected, Opened, Opener } from "../scripts/check-installer.ts";
import { BuildError, CLIENT, REPO, TEMPLATE, readManifest, sha256 } from "../scripts/workspace-template.ts";

const HOST = process.platform;
const roots: string[] = [];
after(() => {
  for (const root of roots) rmSync(root, { recursive: true, force: true });
});

function folder(): string {
  const root = mkdtempSync(join(tmpdir(), "installer-check-"));
  roots.push(root);
  return root;
}

function write(root: string, rel: string, data: string, mode = 0o644): void {
  const path = join(root, ...rel.split("/"));
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, data);
  chmodSync(path, mode);
}

/** A link at `path`, or the test skipped where this system makes none (Windows without the right). */
function link(t: TestContext, target: string, path: string): boolean {
  try {
    symlinkSync(target, path);
    return true;
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code !== "EPERM") throw error;
    t.skip("this system makes no links");
    return false;
  }
}

const hash = (data: string) => createHash("sha256").update(data).digest("hex");
const IDS = ["alpha", "beta"];
const TEMPLATE_FILES: Record<string, [string, number]> = {
  [`${TEMPLATE}/new_workspace.py`]: ["print('the command')\n", 0o644],
  [`${TEMPLATE}/manifest.json`]: ["{}\n", 0o644],
  "os-harness/harness.py": ["harness\n", 0o644],
  "tools/run.py": ["run\n", 0o755],
};
const BUNDLE = `${TEMPLATE}/example.bundle`;
// A Windows host reports no executable bit, so there the map expects none, as the reader's would; then a check run
// with another OS's rules (the tables' tests) still passes on that host.
const EXPECTED: Expected = {
  files: Object.fromEntries(Object.entries(TEMPLATE_FILES).map(([rel, [data, mode]]) => [rel, [hash(data), (mode & 0o100) !== 0 && HOST !== "win32"]])),
  bundle: BUNDLE,
};

/** A template folder holding exactly EXPECTED. */
function template(root: string): string {
  for (const [rel, [data, mode]] of Object.entries(TEMPLATE_FILES)) write(root, rel, data, mode);
  write(root, BUNDLE, "a bundle\n");
  return root;
}

/** An out/ as the build writes it, for IDS. */
function goodOut(): string {
  const out = folder();
  for (const name of ["main.cjs", "main.cjs.map", "preload.cjs", "preload.cjs.map", "icon.png"]) write(out, name, name);
  write(out, "renderer/index.html", "<html></html>");
  write(out, "renderer/assets/index.js", "js");
  for (const id of IDS) write(out, `plugins/${id}/plugin.json`, "{}");
  template(join(out, "workspace-template"));
  return out;
}

function has(problems: string[], words: string): void {
  assert.ok(problems.some((p) => p.includes(words)), `no problem says "${words}": ${JSON.stringify(problems)}`);
}

describe("the built out/", () => {
  test("a good out/ passes", () => {
    assert.deepEqual(checkOut(goodOut(), EXPECTED, IDS, HOST), []);
  });

  test("no out/ fails, naming the build", () => {
    has(checkOut(join(folder(), "out"), EXPECTED, IDS, HOST), "missing (run the build first)");
  });

  test("a name at the top the build does not write fails", () => {
    const out = goodOut();
    write(out, "planted.txt", "x");
    has(checkOut(out, EXPECTED, IDS, HOST), "out/planted.txt: not a name the build writes");
  });

  test("a name the build writes, missing, fails", () => {
    const out = goodOut();
    rmSync(join(out, "icon.png"));
    has(checkOut(out, EXPECTED, IDS, HOST), "out/icon.png: missing");
  });

  test("a top name of the wrong kind fails", () => {
    const out = goodOut();
    rmSync(join(out, "main.cjs"));
    mkdirSync(join(out, "main.cjs"));
    has(checkOut(out, EXPECTED, IDS, HOST), "out/main.cjs: a dir, not a file");
  });

  test("a link under renderer/ fails", (t) => {
    const out = goodOut();
    if (!link(t, join(out, "icon.png"), join(out, "renderer", "linked.png"))) return;
    has(checkOut(out, EXPECTED, IDS, HOST), "out/renderer/linked.png: a link");
  });

  test("a plugin folder that is not a bundled id fails", () => {
    const out = goodOut();
    write(out, "plugins/gamma/plugin.json", "{}");
    has(checkOut(out, EXPECTED, IDS, HOST), "out/plugins/gamma: not a bundled plugin");
  });

  test("a bundled plugin, missing, fails", () => {
    const out = goodOut();
    rmSync(join(out, "plugins", "beta"), { recursive: true });
    has(checkOut(out, EXPECTED, IDS, HOST), "out/plugins/beta: missing");
  });

  test("the template inside out/ is held to the expected map", () => {
    const out = goodOut();
    write(out, "workspace-template/planted.py", "x");
    has(checkOut(out, EXPECTED, IDS, HOST), "workspace-template/planted.py: not a file the template names");
  });
});

describe("the template folder", () => {
  test("exactly the expected files and the bundle pass", () => {
    assert.deepEqual(checkTemplate(template(folder()), EXPECTED, HOST), []);
  });

  test("a file the template does not name fails", () => {
    const root = template(folder());
    write(root, "os-harness/extra.py", "x");
    has(checkTemplate(root, EXPECTED, HOST), "workspace-template/os-harness/extra.py: not a file the template names");
  });

  test("a named file with other bytes fails", () => {
    const root = template(folder());
    write(root, "os-harness/harness.py", "harness, changed\n");
    has(checkTemplate(root, EXPECTED, HOST), "workspace-template/os-harness/harness.py: not the source's bytes");
  });

  test("a named file with another executable bit fails", { skip: HOST === "win32" ? "no executable bit here" : false }, () => {
    const root = template(folder());
    chmodSync(join(root, "tools", "run.py"), 0o644);
    has(checkTemplate(root, EXPECTED, HOST), "workspace-template/tools/run.py: not the source's executable bit");
  });

  test("on Windows the executable bit is not compared (neither Node nor Python reports one there)", () => {
    const root = template(folder());
    chmodSync(join(root, "tools", "run.py"), 0o644);
    assert.deepEqual(checkTemplate(root, EXPECTED, "win32"), []);
  });

  test("a named file, missing, fails", () => {
    const root = template(folder());
    rmSync(join(root, "os-harness", "harness.py"));
    has(checkTemplate(root, EXPECTED, HOST), "workspace-template/os-harness/harness.py: missing");
  });

  test("the bundle, missing, fails", () => {
    const root = template(folder());
    rmSync(join(root, ...BUNDLE.split("/")));
    has(checkTemplate(root, EXPECTED, HOST), `workspace-template/${BUNDLE}: missing`);
  });

  test("a link fails, even one at a named path with the right bytes behind it", (t) => {
    const root = template(folder());
    const elsewhere = folder();
    write(elsewhere, "harness.py", "harness\n");
    rmSync(join(root, "os-harness", "harness.py"));
    if (!link(t, join(elsewhere, "harness.py"), join(root, "os-harness", "harness.py"))) return;
    has(checkTemplate(root, EXPECTED, HOST), "workspace-template/os-harness/harness.py: a link");
  });
});

/** Every file the manifest implies the template holds besides the bundle, derived here, not from the reader or the assembler. */
function manifestFiles(): string[] {
  const m = readManifest();
  return [
    ...new Set([
      `${TEMPLATE}/new_workspace.py`,
      `${TEMPLATE}/manifest.json`,
      ...m.copies.files,
      ...m.example.copies,
      ...Object.values(m.stubs.files).map((src) => `${TEMPLATE}/${src}`),
      ...Object.values(m.example.stubs).map((src) => `${TEMPLATE}/${src}`),
    ]),
  ].sort();
}

describe("electron-builder.yml and package.json", () => {
  const raw = readFileSync(join(CLIENT, "electron-builder.yml"), "utf8");
  const CONFIG = raw.replace(/\r\n/g, "\n"); // a Windows checkout may have CRLF; the edits below are written with LF
  const PACKAGE = readFileSync(join(CLIENT, "package.json"), "utf8");
  const pkg = JSON.parse(PACKAGE) as Record<string, unknown>;
  // The template's files by the manifest (their hashes play no part in the config's rules).
  const MAP: Expected = { files: Object.fromEntries(manifestFiles().map((rel) => [rel, ["", false]])), bundle: readManifest().example.bundle };
  const edited = (from: string, to: string) => {
    assert.ok(CONFIG.includes(from), `electron-builder.yml no longer holds ${JSON.stringify(from)}`);
    return CONFIG.replace(from, to);
  };
  const config = (text: string) => checkConfig(text, PACKAGE, MAP);

  test("today's files pass, as checked out", () => {
    assert.deepEqual(checkConfig(raw, PACKAGE, MAP), []);
  });

  const gitkeep = (rel: string) => `  - from: out/workspace-template/${rel}\n    to: workspace-template/${rel}\n`;
  const FIGS = "projects-folder/templates/ai_research_template/Figs/.gitkeep";

  test("extraResources is the template's folder and one entry per file of it the walker drops, and nothing else", () => {
    assert.deepEqual(
      templateResources(MAP).map((entry) => entry.to),
      ["workspace-template", ...manifestFiles().filter((rel) => WALKER_DROPS.includes(rel.split("/").at(-1)!)).map((rel) => `workspace-template/${rel}`)],
    );
    has(config(edited(gitkeep(FIGS), "")), `extraResources: missing {from: out/workspace-template/${FIGS}, to: workspace-template/${FIGS}} (the folder's copy drops .gitkeep)`);
    has(config(edited("    to: workspace-template\n", "    to: elsewhere\n")), "extraResources: missing {from: out/workspace-template, to: workspace-template}");
    has(config(edited("    to: workspace-template\n", "    to: elsewhere\n")), "extraResources: {from: out/workspace-template, to: elsewhere} is neither");
    has(config(edited("    to: workspace-template\n", "    to: workspace-template\n  - from: out/../../../memory\n    to: memory\n")), "extraResources: {from: out/../../../memory, to: memory} is neither");
    has(config(edited(gitkeep(FIGS), gitkeep(FIGS) + gitkeep(FIGS))), `extraResources: {from: out/workspace-template/${FIGS}, to: workspace-template/${FIGS}} is neither the template's folder nor a file of it the walker drops (or it is there twice)`);
  });

  test("a template file with a name the walker drops fails until it has its own entry, for each such name", () => {
    assert.deepEqual(WALKER_DROPS, [".DS_Store", ".gitkeep"]);
    for (const name of WALKER_DROPS) {
      const rel = `os-harness/${name}`;
      const map: Expected = { ...MAP, files: { ...MAP.files, [rel]: ["", false] } };
      has(checkConfig(CONFIG, PACKAGE, map), `extraResources: missing {from: out/workspace-template/${rel}, to: workspace-template/${rel}} (the folder's copy drops ${name})`);
      assert.deepEqual(checkConfig(edited(gitkeep(FIGS), gitkeep(FIGS) + gitkeep(rel)), PACKAGE, map), []);
    }
  });

  test("a key this check does not know fails, at the top and below, one that names a prototype too", () => {
    has(config(`${CONFIG}compression: maximum\n`), "electron-builder.yml compression: a key this check does not know");
    has(config(`${CONFIG}constructor: x\n`), "electron-builder.yml constructor: a key this check does not know");
    has(config(edited('  identity: "-"\n', '  identity: "-"\n  entitlements: x.plist\n')), "electron-builder.yml mac.entitlements: a key this check does not know");
    has(config(edited("  hardenedRuntime: false\n", "  hardenedRuntime: false\n  files:\n    - out/**/*\n")), "electron-builder.yml mac.files: a key this check does not know");
  });

  test("a __proto__ key is an entry the accept-list sees, not a prototype that hides its keys", () => {
    const hidden = "  - __proto__:\n    from: out/workspace-template\n    to: workspace-template\n    filter: x\n";
    has(config(edited("  - from: out/workspace-template\n    to: workspace-template\n", hidden)), "electron-builder.yml extraResources[0].__proto__: a key this check does not know");
  });

  test("each pinned value, changed, fails", () => {
    has(config(edited("  output: release\n", "  output: elsewhere\n")), "directories.output: not \"release\"");
    has(config(edited("  buildResources: resources\n", "  buildResources: build\n")), "directories.buildResources: not \"resources\"");
    has(config(edited("icon: out/icon.png", "icon: out/renderer/icon.png")), "icon: not \"out/icon.png\"");
    has(config(edited("asar: true", "asar: false")), "asar: not true");
    has(config(edited("publish: null", "publish: github")), "publish: not \"null\"");
  });

  test("a folder electron-builder reads unnamed beside electron-builder.yml fails: resources/, app/, www/", () => {
    const client = folder();
    assert.deepEqual(checkFolders(client), []);
    write(client, "resources/installer.nsh", "!macro customInstall\n!macroend\n");
    write(client, "app/package.json", "{}");
    write(client, "www/package.json", "{}");
    const problems = checkFolders(client);
    has(problems, "resources: a folder electron-builder takes installer files from by name");
    has(problems, "app: a folder electron-builder packages in place of this one");
    has(problems, "www: a folder electron-builder packages in place of this one");
  });

  test("each key that would put more into the package is refused by name, wherever it is", () => {
    has(config(`${CONFIG}extraFiles:\n  - from: out/x\n    to: x\n`), "electron-builder.yml extraFiles: refused");
    has(config(`${CONFIG}asarUnpack:\n  - "**/*.py"\n`), "electron-builder.yml asarUnpack: refused");
    has(config(`${CONFIG}extends: other.yml\n`), "electron-builder.yml extends: refused");
    has(config(`${CONFIG}extraMetadata:\n  main: other.cjs\n`), "electron-builder.yml extraMetadata: refused");
    has(config(edited("  output: release\n", "  output: release\n  app: elsewhere\n")), "electron-builder.yml directories.app: refused");
    has(config(edited("win:\n", "win:\n  extraFiles:\n    - x\n")), "electron-builder.yml win.extraFiles: refused");
  });

  test("a value of the wrong type fails", () => {
    has(config(edited("asar: true", 'asar: "true"')), "electron-builder.yml asar: not a boolean");
    has(config(edited("icon: out/icon.png", "icon: [out/icon.png]")), "electron-builder.yml icon: not a string");
    has(config(edited("  - package.json\n", "  - package.json\n  - [out/x]\n")), "electron-builder.yml files: not a list of strings");
    has(config(edited("  target:\n    - target: dmg\n      arch: [arm64, x64]\n", "  target: dmg\n")), "electron-builder.yml mac.target: not a list");
    has(config(edited("    - target: nsis\n      arch: [x64, arm64]\n", "    - nsis\n")), "electron-builder.yml win.target[0]: not a mapping");
  });

  test("a files pattern outside out/ and package.json fails, a way up out of out/ too", () => {
    has(config(edited("  - package.json\n", "  - package.json\n  - node_modules/**\n")), "files: node_modules/** is outside out/ and package.json");
    has(config(edited("  - package.json\n", "  - package.json\n  - out/../../../memory/**\n")), "files: out/../../../memory/** is outside out/ and package.json");
    has(config(edited("  - package.json\n", "  - package.json\n  - out/..\\..\\..\\memory/**\n")), "is outside out/ and package.json");
  });

  test("files without the template's exclusion fails (it would be packed into app.asar too)", () => {
    has(config(edited('  - "!out/workspace-template/**"\n', "")), "the template is not kept out of app.asar");
  });

  test("YAML this reader does not read fails: an anchor, a tag, a flow mapping, a plain value it would split otherwise, an unclosed quote or list, a quoted key, a missing value, a duplicate key, a second document, odd indentation", () => {
    has(config(edited("appId: ", "appId: &id ")), "a value this reader does not read");
    has(config(edited("icon: out/icon.png", "icon: !!str out/icon.png")), "a value this reader does not read");
    has(config(edited("publish: null", "publish: {provider: github}")), "a value this reader does not read");
    has(config(edited("copyright: MIT License", "copyright: MIT: License")), "a value this reader does not read");
    has(config(edited("copyright: MIT License", "copyright: it's MIT # extraFiles")), "a value this reader does not read");
    has(config(edited("copyright: MIT License", "copyright: MIT:")), "a value this reader does not read");
    has(config(edited("arch: [arm64, x64]", "arch: [arm64, x64")), "a flow list this reader does not read");
    has(config(edited('identity: "-"', 'identity: "-')), "a double-quoted string this reader does not read");
    has(config(edited('identity: "-"', "identity: '-")), "a single-quoted string this reader does not read");
    has(config(edited("appId: ", '"appId": ')), "not a key this reader reads");
    has(config(`${CONFIG}compression:\n`), "compression has no value");
    has(config(edited("  - from: out/workspace-template\n    to: workspace-template\n", "  - from:\n")), "an empty value");
    has(config(edited("  - package.json\n", "  - package.json\n  -\n")), "an empty list item");
    has(config(`${CONFIG}asar: true\n`), "asar twice");
    has(config(edited("    to: workspace-template\n", "    to: workspace-template\n    to: other\n")), "to twice");
    has(config(`${CONFIG}---\nappId: x\n`), "a document marker");
    has(config(edited("icon: out/icon.png\n", "icon: out/icon.png\n   extraFiles: x\n")), "indentation this reader does not read");
  });

  test("a control character fails anywhere: a tab, and a lone carriage return (a line break to electron-builder), in a comment too", () => {
    has(config(edited("asar: true", "asar:\ttrue")), "a control character");
    has(config(edited("publish: null\n", "publish: null\rextraFiles:\r  - x\n")), "a control character");
    has(config(edited("# electron-builder configuration", "# electron-builder\rextraFiles:\r  - x\r# configuration")), "a control character");
  });

  test("a character other than printable ASCII outside a comment fails (inside one it is read past: line 2 holds one)", () => {
    has(config(edited("productName: SuperResearch OS", "productName: SuperResearch OS")), "a character other than printable ASCII outside a comment");
  });

  test("package.json with a build key fails (electron-builder reads it in place of electron-builder.yml)", () => {
    has(checkConfig(CONFIG, JSON.stringify({ ...pkg, build: { files: ["**/*"] } }), MAP), "package.json: a build key");
  });

  test("package.json with dependencies of any kind fails (they are packed into app.asar)", () => {
    for (const key of ["dependencies", "optionalDependencies", "peerDependencies", "bundleDependencies", "bundledDependencies"]) {
      has(checkConfig(CONFIG, JSON.stringify({ ...pkg, [key]: {} }), MAP), `package.json: ${key} (`);
    }
  });

  test("package.json naming react-scripts or electron-webpack fails (electron-builder then extends the configuration)", () => {
    const dev = pkg.devDependencies as Record<string, string>;
    has(checkConfig(CONFIG, JSON.stringify({ ...pkg, devDependencies: { ...dev, "electron-webpack": "2.8.2" } }), MAP), "package.json: electron-webpack");
    has(checkConfig(CONFIG, JSON.stringify({ ...pkg, devDependencies: { ...dev, "react-scripts": "5.0.1" } }), MAP), "package.json: react-scripts");
  });

  test("package.json that is not JSON fails", () => {
    has(checkConfig(CONFIG, "{", MAP), "package.json: not JSON");
  });
});

/** An asar archive whose header lists `paths` (files with no content; folders implied by the paths). */
function asar(file: string, paths: string[]): void {
  type Node = { files: Record<string, unknown> };
  const index: Node = { files: {} };
  for (const path of paths) {
    let node = index;
    const parts = path.split("/");
    parts.forEach((part, i) => {
      if (i === parts.length - 1) node.files[part] = { size: 0, offset: "0" };
      else node = (node.files[part] ??= { files: {} }) as Node;
    });
  }
  asarRaw(file, Buffer.from(JSON.stringify(index)));
}

/** An asar header around `json` as given (asar's pickle: payload size, string length, string, padding to 4). */
function asarRaw(file: string, json: Buffer, length = json.length): void {
  const padded = Math.ceil(json.length / 4) * 4;
  const header = Buffer.alloc(8 + padded);
  header.writeUInt32LE(4 + padded, 0);
  header.writeUInt32LE(length, 4);
  json.copy(header, 8);
  const size = Buffer.alloc(8);
  size.writeUInt32LE(4, 0);
  size.writeUInt32LE(header.length, 4);
  writeFileSync(file, Buffer.concat([size, header]));
}

/** A resources folder: app.asar, the template as EXPECTED, and `extra` files beside them. */
function resources(extra: string[] = [], root = folder()): string {
  mkdirSync(root, { recursive: true });
  asar(join(root, "app.asar"), ["out/main.cjs", "out/renderer/index.html", "package.json"]);
  template(join(root, "workspace-template"));
  for (const name of extra) write(root, name, "x");
  return root;
}

describe("the packaged app's resources folder", () => {
  const ICON: Accepted[] = [{ name: "icon.icns", kind: "file", what: "the app icon" }];

  test("app.asar, the template, and the named entries pass", () => {
    assert.deepEqual(checkPackaged(resources(["icon.icns"]), EXPECTED, HOST, ICON), []);
  });

  test("an entry beside app.asar that the table does not name fails", () => {
    has(checkPackaged(resources(["icon.icns"]), EXPECTED, HOST, []), "resources/icon.icns: not an entry the package may hold");
  });

  test("an OS with no table fails closed", () => {
    has(checkPackaged(resources(), EXPECTED, "aix"), "no accepted entries for aix");
  });

  test("a named entry of another kind fails", () => {
    const root = resources();
    mkdirSync(join(root, "icon.icns"));
    has(checkPackaged(root, EXPECTED, HOST, ICON), "resources/icon.icns: a dir, not a file");
  });

  test("each OS's table, as the desktop rows showed it, accepts what they listed, each entry with what it is", () => {
    assert.deepEqual(Object.keys(PACKAGED_ENTRIES).sort(), ["darwin", "linux", "win32"]);
    for (const entries of Object.values(PACKAGED_ENTRIES)) for (const entry of entries!) assert.ok(entry.what.length > 20, String(entry.name));
    assert.deepEqual(checkPackaged(resources(["apparmor-profile"]), EXPECTED, "linux"), []);
    assert.deepEqual(checkPackaged(resources(["elevate.exe"]), EXPECTED, "win32"), []);
    const mac = resources(["icon.icns"]);
    for (const name of ["af.lproj", "en_GB.lproj", "es_419.lproj", "fil.lproj", "zh_TW.lproj"]) mkdirSync(join(mac, name));
    assert.deepEqual(checkPackaged(mac, EXPECTED, "darwin"), []);
    has(checkPackaged(resources(["elevate.exe"]), EXPECTED, "linux"), "resources/elevate.exe: not an entry the package may hold");
    has(checkPackaged(resources(["apparmor-profile"]), EXPECTED, "darwin"), "resources/apparmor-profile: not an entry the package may hold");
    has(checkPackaged(resources(["elevate.exe.old"]), EXPECTED, "win32"), "resources/elevate.exe.old: not an entry the package may hold");
  });

  test("a locale folder on macOS must be a folder, named as Electron names them, and empty", () => {
    const mac = resources();
    mkdirSync(join(mac, "en.lproj"));
    write(mac, "en.lproj/InfoPlist.strings", "x");
    write(mac, "de.lproj", "x");
    mkdirSync(join(mac, "x.lproj"));
    mkdirSync(join(mac, "Xen.lproj"));
    mkdirSync(join(mac, "en.lproj.bak"));
    const problems = checkPackaged(mac, EXPECTED, "darwin");
    has(problems, "resources/en.lproj: not empty");
    has(problems, "resources/de.lproj: a file, not a dir");
    has(problems, "resources/x.lproj: not an entry the package may hold");
    has(problems, "resources/Xen.lproj: not an entry the package may hold");
    has(problems, "resources/en.lproj.bak: not an entry the package may hold");
  });

  test("what a row prints of a resources folder: its top level, the locale folders and what they hold, and the template's digests", () => {
    const mac = resources(["icon.icns"]);
    mkdirSync(join(mac, "af.lproj"));
    mkdirSync(join(mac, "zh_TW.lproj"));
    const lines = describeResources(mac);
    assert.equal(lines[0], "resources: app.asar icon.icns workspace-template");
    assert.equal(lines[1], "resources: 2 *.lproj (af.lproj to zh_TW.lproj); inside them: nothing");
    assert.match(lines[2]!, /^workspace-template: digest [0-9a-f]{64} entries=5; bytes [0-9a-f]{64}$/);
  });

  test("the template inside app.asar fails", () => {
    const root = resources();
    asar(join(root, "app.asar"), ["out/main.cjs", "out/workspace-template/os-ui/workspace-template/manifest.json"]);
    has(checkPackaged(root, EXPECTED, HOST, []), "resources/app.asar: holds out/workspace-template");
  });

  test("an asar header that cannot be read fails, each way", () => {
    const root = resources();
    const file = join(root, "app.asar");
    writeFileSync(file, "not an archive");
    has(checkPackaged(root, EXPECTED, HOST, []), "not an asar header");
    writeFileSync(file, Buffer.from([4, 0, 0, 0, 255, 255, 255, 0]));
    has(checkPackaged(root, EXPECTED, HOST, []), "an asar header of 16777215 bytes");
    asarRaw(file, Buffer.from('{"files":{}}'), 4096);
    has(checkPackaged(root, EXPECTED, HOST, []), "an asar index longer than its header");
    asarRaw(file, Buffer.from("{not json}"));
    has(checkPackaged(root, EXPECTED, HOST, []), "an asar index that is not JSON");
    asarRaw(file, Buffer.from('{"out":{}}'));
    has(checkPackaged(root, EXPECTED, HOST, []), "an asar index without files");
    asarRaw(file, Buffer.from("null"));
    has(checkPackaged(root, EXPECTED, HOST, []), "an asar index without files");
  });

  test("app.asar, missing, fails", () => {
    const root = resources();
    rmSync(join(root, "app.asar"));
    has(checkPackaged(root, EXPECTED, HOST, []), "resources/app.asar: missing");
  });

  test("an app.asar that is not a file fails", () => {
    const root = resources();
    rmSync(join(root, "app.asar"));
    mkdirSync(join(root, "app.asar"));
    has(checkPackaged(root, EXPECTED, HOST, []), "resources/app.asar: a dir, not a file");
  });

  test("a workspace-template that is a link fails, even to a good template", (t) => {
    const root = resources();
    rmSync(join(root, "workspace-template"), { recursive: true });
    if (!link(t, template(folder()), join(root, "workspace-template"))) return;
    has(checkPackaged(root, EXPECTED, HOST, []), "resources/workspace-template: a link, not a dir");
  });

  test("the template, missing, fails", () => {
    const root = resources();
    rmSync(join(root, "workspace-template"), { recursive: true });
    has(checkPackaged(root, EXPECTED, HOST, []), "resources/workspace-template: missing");
  });

  test("the packaged template is held to the expected map", () => {
    const root = resources();
    write(root, "workspace-template/planted.py", "x");
    has(checkPackaged(root, EXPECTED, HOST, []), "workspace-template/planted.py: not a file the template names");
  });

  test("the asar reader lists every path the header holds", () => {
    const file = join(folder(), "app.asar");
    asar(file, ["out/main.cjs", "out/plugins/a/plugin.json"]);
    assert.deepEqual(asarPaths(file).sort(), ["out", "out/main.cjs", "out/plugins", "out/plugins/a", "out/plugins/a/plugin.json"]);
  });
});

describe("the installers", () => {
  /** A release folder holding `names` (empty files), and openers that put a resources folder made by `make` where each installer opens. */
  function release(names: string[]): string {
    const root = folder();
    for (const name of names) write(root, name, "installer");
    return root;
  }
  const opening = (make: (root: string) => void = (root) => void resources(["apparmor-profile"], join(root, "opt", "SuperResearch OS", "resources"))): Record<string, Opener> =>
    Object.fromEntries([".deb", ".AppImage", ".dmg", ".exe"].map((ext) => [ext, (_file: string, into: string) => {
      make(join(into, "root"));
      return { root: join(into, "root") };
    }]));
  const LINUX = ["SuperResearch-OS-0.1.0-linux-amd64.deb", "SuperResearch-OS-0.1.0-linux-x86_64.AppImage"];
  const quiet = () => {};

  test("each installer of the OS, opened, its one resources folder checked, passes", () => {
    const lines: string[] = [];
    assert.deepEqual(checkInstallers(release(LINUX), join(folder(), "open"), EXPECTED, "linux", opening(), (line) => lines.push(line)), []);
    assert.ok(lines.includes(`${LINUX[0]}: opt/SuperResearch OS/resources`), JSON.stringify(lines));
    assert.ok(lines.some((line) => line.startsWith(`${LINUX[1]}: workspace-template: digest `)), JSON.stringify(lines));
  });

  test("each kind of installer the OS builds must be there; other files in release/ are not installers", () => {
    const root = release([LINUX[0]!, "SuperResearch-OS-0.1.0-linux-x86_64.AppImage.blockmap", "__uninstaller-nsis-x.AppImage", "builder-debug.yml"]);
    has(checkInstallers(root, join(folder(), "open"), EXPECTED, "linux", opening(), quiet), "release: no SuperResearch-OS-*.AppImage, the installer this OS builds");
    assert.deepEqual(INSTALLERS, { darwin: [".dmg"], linux: [".deb", ".AppImage"], win32: [".exe"] });
    has(checkInstallers(release([]), join(folder(), "open"), EXPECTED, "aix", opening(), quiet), "no installers known for aix");
  });

  test("an installer that cannot be opened fails, naming it", () => {
    const openers = { ...opening(), ".deb": () => { throw new BuildError("dpkg-deb -x exited 2: not a Debian archive"); } };
    has(checkInstallers(release(LINUX), join(folder(), "open"), EXPECTED, "linux", openers, quiet), `${LINUX[0]}: dpkg-deb -x exited 2: not a Debian archive`);
  });

  test("an installer holding no resources folder with app.asar, or two, fails", () => {
    has(checkInstallers(release(LINUX), join(folder(), "open"), EXPECTED, "linux", opening((root) => mkdirSync(root, { recursive: true })), quiet), `${LINUX[0]}: 0 resources folders holding app.asar, not one`);
    const two = opening((root) => {
      resources([], join(root, "a", "resources"));
      resources([], join(root, "b", "Resources"));
    });
    has(checkInstallers(release(LINUX), join(folder(), "open"), EXPECTED, "linux", two, quiet), `${LINUX[1]}: 2 resources folders holding app.asar, not one`);
  });

  test("an installer's resources folder is held to the same rules as the unpacked one", () => {
    const planted = opening((root) => {
      const at = resources([], join(root, "resources"));
      write(at, "workspace-template/planted.py", "x");
      write(at, "extra.bin", "x");
    });
    const problems = checkInstallers(release(LINUX), join(folder(), "open"), EXPECTED, "linux", planted, quiet);
    has(problems, `${LINUX[0]}: workspace-template/planted.py: not a file the template names`);
    has(problems, `${LINUX[1]}: resources/extra.bin: not an entry the package may hold`);
  });

  test("what an opening needs undone is undone, and a failure to undo it fails", () => {
    let closed = 0;
    const openers = opening((root) => void resources([], join(root, "SuperResearch OS.app", "Contents", "Resources")));
    const dmg = (file: string, into: string): Opened => ({ ...openers[".dmg"]!(file, into), close: () => void closed++ });
    assert.deepEqual(checkInstallers(release(["SuperResearch-OS-0.1.0-mac-arm64.dmg"]), join(folder(), "open"), EXPECTED, "darwin", { ".dmg": dmg }, quiet), []);
    assert.equal(closed, 1);
    const stuck = (file: string, into: string): Opened => ({ ...openers[".dmg"]!(file, into), close: () => { throw new BuildError("hdiutil detach exited 16: busy"); } });
    has(checkInstallers(release(["SuperResearch-OS-0.1.0-mac-arm64.dmg"]), join(folder(), "open"), EXPECTED, "darwin", { ".dmg": stuck }, quiet), "SuperResearch-OS-0.1.0-mac-arm64.dmg: hdiutil detach exited 16: busy");
  });

  const unlistable = HOST === "win32" || process.getuid?.() === 0;
  test("a folder in an opened installer that cannot be listed fails, naming it", { skip: unlistable ? "a mode does not stop this user listing a folder" : false }, () => {
    const locked = opening((root) => {
      resources([], join(root, "resources"));
      mkdirSync(join(root, "locked"));
      chmodSync(join(root, "locked"), 0);
    });
    try {
      has(checkInstallers(release(LINUX), join(folder(), "open"), EXPECTED, "linux", locked, quiet), `${LINUX[0]}: cannot list locked: EACCES`);
    } finally {
      for (const root of roots) for (const name of LINUX) {
        try {
          chmodSync(join(root, "open", name, "root", "locked"), 0o755);
        } catch {
          // not this folder
        }
      }
    }
  });

  test("the folder installers open into must be empty", () => {
    const scratch = folder();
    write(scratch, "left.txt", "x");
    has(checkInstallers(release(LINUX), scratch, EXPECTED, "linux", opening(), quiet), "not empty");
  });

  test("findResources: only a folder named resources or Resources holding app.asar as a file, links not followed", (t) => {
    const root = folder();
    resources([], join(root, "x", "Resources"));
    mkdirSync(join(root, "y", "resources", "app.asar"), { recursive: true });
    resources([], join(root, "z", "assets"));
    assert.deepEqual(findResources(root).map((path) => path.slice(root.length + 1).split("\\").join("/")), ["x/Resources"]);
    if (!link(t, join(root, "x"), join(root, "w"))) return;
    assert.equal(findResources(root).length, 1);
  });
});

describe("the expected map, from new_workspace.py's own reader", () => {
  test("it names each file the manifest implies, with the source's bytes and executable bit, and the bundle", () => {
    const m = readManifest();
    const expected = expectedTemplate();
    assert.deepEqual(Object.keys(expected.files).sort(), manifestFiles());
    assert.equal(expected.bundle, m.example.bundle);
    for (const [rel, [digest, executable]] of Object.entries(expected.files)) {
      const path = join(REPO, ...rel.split("/"));
      assert.equal(digest, sha256(path), rel);
      if (HOST !== "win32") assert.equal(executable, (lstatSync(path).mode & 0o100) !== 0, rel);
    }
  });

  test("a source the reader refuses stops the check, with the reader's reason", () => {
    const root = folder();
    write(root, `${TEMPLATE}/new_workspace.py`, readFileSync(join(REPO, TEMPLATE, "new_workspace.py"), "utf8"));
    write(root, `${TEMPLATE}/manifest.json`, JSON.stringify(readManifest())); // names files this folder does not hold
    write(root, ".python-version", readFileSync(join(REPO, ".python-version"), "utf8"));
    assert.throws(() => expectedTemplate(root), /new_workspace\.py's reader refused the source: \{"refused":"bad-manifest"/);
  });

  test("a reader that gives no answer stops the check, with its exit", () => {
    const root = folder();
    write(root, `${TEMPLATE}/new_workspace.py`, "raise SystemExit(3)\n");
    write(root, `${TEMPLATE}/manifest.json`, JSON.stringify(readManifest()));
    write(root, ".python-version", readFileSync(join(REPO, ".python-version"), "utf8"));
    assert.throws(() => expectedTemplate(root), /new_workspace\.py's reader gave no answer \(exit 3\)/);
  });
});
