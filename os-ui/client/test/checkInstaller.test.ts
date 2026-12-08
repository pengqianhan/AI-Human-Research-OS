// scripts/check-installer.ts: one test per rule, on fixtures built in the temporary folder, and the expected map
// from new_workspace.py's own reader against the manifest. Like the check, it imports nothing from the assembler
// (scripts/workspace-template.ts).
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { chmodSync, existsSync, linkSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, posix, win32 } from "node:path";
import { after, describe, test } from "node:test";
import type { TestContext } from "node:test";
import {
  CLIENT,
  CheckError,
  INSTALLERS,
  PACKAGED_ENTRIES,
  REPO,
  SCRIPTS,
  WALKER_DROPS,
  asarPaths,
  blobId,
  checkBeside,
  checkConfig,
  checkDropped,
  checkInstallers,
  checkOut,
  checkPackaged,
  checkTemplate,
  describeResources,
  expectedTemplate,
  findProgram,
  findResources,
  fromEmptyFolder,
  liesInside,
  openDmg,
  pinnedUv,
  runTool,
  uvEnvironment,
  sha256,
} from "../scripts/check-installer.ts";
import type { Accepted, Expected, Opened, Opener, Sources } from "../scripts/check-installer.ts";

const HOST = process.platform;
const TEMPLATE = "os-ui/workspace-template";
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
/** Git's blob id of `data`, as `git hash-object` gives it. */
const blob = (data: string) => createHash("sha1").update(`blob ${Buffer.byteLength(data)}\0`).update(data).digest("hex");
/** The files the fixtures' sources hold as Git tracks them: the template's, the brand icon, and a frontend's public/ and plugins/. */
const TRACKED_FILES: Record<string, string> = {
  "docs/brand/app-icon.png": "the icon",
  "os-ui/frontend/public/favicon.svg": "<svg/>",
  "os-ui/frontend/plugins/alpha/plugin.json": '{"id":"alpha"}',
  "os-ui/frontend/plugins/alpha/site/index.html": "<html>alpha</html>",
  "os-ui/frontend/plugins/alpha/site/main.ts": "export {};",
  "os-ui/frontend/plugins/beta/plugin.json": '{"id":"beta"}',
};
const EXPECTED: Expected = {
  files: Object.fromEntries(Object.entries(TEMPLATE_FILES).map(([rel, [data, mode]]) => [rel, [hash(data), (mode & 0o100) !== 0 && HOST !== "win32"]])),
  bundle: BUNDLE,
  tracked: Object.fromEntries([
    ...Object.entries(TEMPLATE_FILES).map(([rel, [data, mode]]) => [rel, [mode & 0o100 ? "100755" : "100644", blob(data)]]),
    ...Object.entries(TRACKED_FILES).map(([rel, data]) => [rel, ["100644", blob(data)]]),
  ]),
};
/** EXPECTED with what Git tracks at `rel` set to `entry`, or removed. */
const tracking = (rel: string, entry?: [string, string]): Expected => {
  const tracked = { ...EXPECTED.tracked };
  if (entry === undefined) delete tracked[rel];
  else tracked[rel] = entry;
  return { ...EXPECTED, tracked };
};

/** A template folder holding exactly EXPECTED. */
function template(root: string): string {
  for (const [rel, [data, mode]] of Object.entries(TEMPLATE_FILES)) write(root, rel, data, mode);
  write(root, BUNDLE, "a bundle\n");
  return root;
}

/**
 * A checkout's frontend on disk (public/ and the plugins' folders, as TRACKED_FILES has them, and the dev server's
 * ignored state.json), and an out/ as the build writes it from them, for IDS.
 */
function goodBuild(): { out: string; sources: Sources } {
  const root = folder();
  const frontend = join(root, "frontend");
  for (const [rel, data] of Object.entries(TRACKED_FILES)) if (rel.startsWith("os-ui/frontend/")) write(frontend, rel.slice("os-ui/frontend/".length), data);
  write(frontend, "public/state.json", "{}"); // the dev server's cache: ignored by Git, removed from out/ by the build
  const out = join(root, "out");
  for (const name of ["main.cjs", "main.cjs.map", "preload.cjs", "preload.cjs.map"]) write(out, name, name);
  write(out, "icon.png", "the icon");
  write(out, "renderer/index.html", "<html></html>");
  write(out, "renderer/assets/index.js", "js");
  write(out, "renderer/favicon.svg", "<svg/>");
  write(out, "plugins/alpha/plugin.json", '{"id":"alpha"}');
  write(out, "plugins/alpha/site/index.html", "<html>alpha</html>");
  write(out, "plugins/alpha/site/main.js", "(() => {})();");
  write(out, "plugins/beta/plugin.json", '{"id":"beta"}');
  template(join(out, "workspace-template"));
  return { out, sources: { frontend } };
}

function has(problems: string[], words: string): void {
  assert.ok(problems.some((p) => p.includes(words)), `no problem says "${words}": ${JSON.stringify(problems)}`);
}

/** `run` with the temporary folder (TMPDIR, and TMP and TEMP, which Windows reads) set to `dir`, restored after. */
function withTemp(dir: string, run: () => void): void {
  const before = { TMPDIR: process.env.TMPDIR, TMP: process.env.TMP, TEMP: process.env.TEMP };
  for (const key of Object.keys(before)) process.env[key] = dir;
  try {
    assert.equal(tmpdir(), dir);
    run();
  } finally {
    for (const [key, value] of Object.entries(before)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  }
}

describe("the check shares no code with the assembler", () => {
  test("neither the check nor its tests import scripts/workspace-template.ts", () => {
    for (const file of [join(CLIENT, "scripts", "check-installer.ts"), join(CLIENT, "test", "checkInstaller.test.ts")]) {
      const imports = readFileSync(file, "utf8").match(/^import[^;]*from\s+"[^"]+";/gms) ?? [];
      assert.ok(imports.length > 0, file);
      assert.deepEqual(imports.filter((line) => /workspace-template(\.ts)?"/.test(line)), [], file);
    }
  });

  test("its own lookup of a program: absolute PATH entries only, a file it may run", () => {
    const dir = folder();
    write(dir, "tool", "#!/bin/sh\n", 0o755);
    write(dir, "plain", "x", 0o644);
    const sep = HOST === "win32" ? ";" : ":";
    if (HOST !== "win32") {
      assert.equal(findProgram("tool", `relative${sep}${dir}`), join(dir, "tool"));
      assert.equal(findProgram("plain", dir), null);
    }
    assert.equal(findProgram("tool", "relative-only"), null);
    assert.equal(findProgram("missing", dir), null);
    const here = process.cwd();
    process.chdir(dir);
    try {
      assert.equal(findProgram("tool", "."), null, "a relative PATH entry names the folder the check runs in");
    } finally {
      process.chdir(here);
    }
  });
});

describe("the built out/", () => {
  test("a good out/ passes", () => {
    const { out, sources } = goodBuild();
    assert.deepEqual(checkOut(out, EXPECTED, IDS, HOST, sources), []);
  });

  test("no out/ fails, naming the build", () => {
    has(checkOut(join(folder(), "out"), EXPECTED, IDS, HOST), "missing (run the build first)");
  });

  test("a name at the top the build does not write fails", () => {
    const { out, sources } = goodBuild();
    write(out, "planted.txt", "x");
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/planted.txt: not a name the build writes");
  });

  test("a name the build writes, missing, fails", () => {
    const { out, sources } = goodBuild();
    rmSync(join(out, "icon.png"));
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/icon.png: missing");
  });

  test("a top name of the wrong kind fails", () => {
    const { out, sources } = goodBuild();
    rmSync(join(out, "main.cjs"));
    mkdirSync(join(out, "main.cjs"));
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/main.cjs: a dir, not a file");
  });

  test("out/icon.png is held to the tracked docs/brand/app-icon.png (the reviewer wrote another file there)", () => {
    const { out, sources } = goodBuild();
    write(out, "icon.png", "another file");
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/icon.png: not the bytes of the tracked docs/brand/app-icon.png");
  });

  test("a file of renderer/ other than the bundle is held to the tracked public/ (the reviewer's cpSync line in build.mjs)", () => {
    const { out, sources } = goodBuild();
    write(out, "renderer/planted.txt", "a file the build script copied in");
    write(out, "renderer/favicon.svg", "<svg>changed</svg>");
    const problems = checkOut(out, EXPECTED, IDS, HOST, sources);
    has(problems, "out/renderer/planted.txt: no file Git tracks at os-ui/frontend/public/planted.txt to come from");
    has(problems, "out/renderer/favicon.svg: not the bytes of the tracked os-ui/frontend/public/favicon.svg");
  });

  test("an ignored file on disk is no source: the dev server's public/state.json in out/renderer/ fails (the reviewer's deleted rmSync line)", () => {
    const { out, sources } = goodBuild();
    write(out, "renderer/state.json", "{}"); // the same bytes as the ignored file on disk
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/renderer/state.json: no file Git tracks at os-ui/frontend/public/state.json to come from");
  });

  test("an untracked file on disk is no source, in public/ or in a plugin's folder", () => {
    const { out, sources } = goodBuild();
    for (const rel of ["public/notes.txt", "plugins/alpha/site/extra.css"]) write(sources.frontend, rel, "untracked");
    write(out, "renderer/notes.txt", "untracked");
    write(out, "plugins/alpha/site/extra.css", "untracked");
    const problems = checkOut(out, EXPECTED, IDS, HOST, sources);
    has(problems, "out/renderer/notes.txt: no file Git tracks at os-ui/frontend/public/notes.txt to come from");
    has(problems, "out/plugins/alpha/site/extra.css: no file Git tracks at os-ui/frontend/plugins/alpha/site/extra.css to come from");
  });

  test("public/assets or public/index.html in the checkout fails: vite would put its content in a bundle place, unread (the reviewer's public/assets/notes.md)", () => {
    const { out, sources } = goodBuild();
    assert.deepEqual(checkOut(out, EXPECTED, IDS, HOST, sources), [], "the ignored public/state.json alone is no problem");
    write(sources.frontend, "public/assets/notes.md", "the owner's notes");
    write(out, "renderer/assets/notes.md", "the owner's notes");
    write(sources.frontend, "public/index.html", "<html>another page</html>");
    const problems = checkOut(out, EXPECTED, IDS, HOST, sources);
    has(problems, "the frontend's public/assets: in the checkout, where the build would put its content in a bundle place (renderer/assets)");
    has(problems, "the frontend's public/index.html: in the checkout");
    assert.equal(problems.length, 2, JSON.stringify(problems));
  });

  test("a tracked file changed on disk and not staged fails: out/ holds the disk's bytes, not the tracked ones", () => {
    const { out, sources } = goodBuild();
    write(sources.frontend, "public/favicon.svg", "<svg>edited, not staged</svg>");
    write(out, "renderer/favicon.svg", "<svg>edited, not staged</svg>");
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/renderer/favicon.svg: not the bytes of the tracked os-ui/frontend/public/favicon.svg");
  });

  test("a tracked entry that is not a regular file (a link, mode 120000) is no source", () => {
    const { out, sources } = goodBuild();
    const linked = tracking("os-ui/frontend/public/favicon.svg", ["120000", blob("<svg/>")]);
    has(checkOut(out, linked, IDS, HOST, sources), "out/renderer/favicon.svg: no file Git tracks at os-ui/frontend/public/favicon.svg to come from");
  });

  test("renderer/index.html and renderer/assets/ are bundles, held by place only", () => {
    const { out, sources } = goodBuild();
    write(out, "renderer/assets/other.js", "anything");
    write(out, "renderer/index.html", "<html>anything</html>");
    assert.deepEqual(checkOut(out, EXPECTED, IDS, HOST, sources), []);
  });

  test("the bundle places are exact: assets/ with its slash (U4), and index.html alone, not any .html (U6)", () => {
    const { out, sources } = goodBuild();
    write(out, "renderer/assets-x.js", "not under assets/");
    write(out, "renderer/other.html", "<html>not the bundle</html>");
    const problems = checkOut(out, EXPECTED, IDS, HOST, sources);
    has(problems, "out/renderer/assets-x.js: no file Git tracks at os-ui/frontend/public/assets-x.js");
    has(problems, "out/renderer/other.html: no file Git tracks at os-ui/frontend/public/other.html");
  });

  test("a file of a plugin's folder is held to the tracked plugin folder, but for site/main.js where Git tracks site/main.ts", () => {
    const { out, sources } = goodBuild();
    write(out, "plugins/alpha/site/planted.js", "x");
    write(out, "plugins/alpha/plugin.json", '{"id":"alpha","extra":1}');
    write(out, "plugins/beta/site/main.js", "a bundle with no main.ts behind it");
    const problems = checkOut(out, EXPECTED, IDS, HOST, sources);
    has(problems, "out/plugins/alpha/site/planted.js: no file Git tracks at os-ui/frontend/plugins/alpha/site/planted.js to come from");
    has(problems, "out/plugins/alpha/plugin.json: not the bytes of the tracked os-ui/frontend/plugins/alpha/plugin.json");
    has(problems, "out/plugins/beta/site/main.js: no file Git tracks at os-ui/frontend/plugins/beta/site/main.js to come from");
    assert.ok(!problems.some((p) => p.includes("plugins/alpha/site/main.js")), JSON.stringify(problems));
    write(sources.frontend, "plugins/beta/site/main.ts", "export {}; // on disk, not tracked");
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/plugins/beta/site/main.js: no file Git tracks");
  });

  test("a link in the checkout's public/ or a plugin's site/ fails, the folder itself too (the reviewer's public/x -> ../../../memory)", (t) => {
    const { out, sources } = goodBuild();
    const elsewhere = folder();
    write(elsewhere, "memory/MEMORY.md", "the owner's notes");
    if (!link(t, join(elsewhere, "memory"), join(sources.frontend, "public", "x"))) return;
    if (!link(t, join(elsewhere, "memory", "MEMORY.md"), join(sources.frontend, "plugins", "alpha", "site", "notes.md"))) return;
    const problems = checkOut(out, EXPECTED, IDS, HOST, sources);
    has(problems, "the frontend's public/x: a link in the checkout, which the build would copy through");
    has(problems, "the frontend's plugins/alpha/site/notes.md: a link in the checkout");
    rmSync(join(sources.frontend, "public"), { recursive: true });
    if (!link(t, elsewhere, join(sources.frontend, "public"))) return;
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "the frontend's public: a link in the checkout");
  });

  test("a renderer file reached through a link in public/ is no tracked file", (t) => {
    const { out, sources } = goodBuild();
    const elsewhere = folder();
    write(elsewhere, "MEMORY.md", "the owner's notes");
    if (!link(t, elsewhere, join(sources.frontend, "public", "x"))) return;
    write(out, "renderer/x/MEMORY.md", "the owner's notes");
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/renderer/x/MEMORY.md: no file Git tracks at os-ui/frontend/public/x/MEMORY.md to come from");
  });

  test("a file with a second name (a hard link) fails, under renderer/assets/ too (the reviewer's hard link)", () => {
    const { out, sources } = goodBuild();
    const elsewhere = folder();
    write(elsewhere, "secret.txt", "not the app's");
    linkSync(join(elsewhere, "secret.txt"), join(out, "renderer", "assets", "secret.txt"));
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/renderer/assets/secret.txt: a file with another name too (a hard link)");
  });

  test("the hard-link rule holds outside renderer/ too: a plugin's file and a template file (U10)", () => {
    const { out, sources } = goodBuild();
    const elsewhere = folder();
    linkSync(join(out, "plugins", "alpha", "plugin.json"), join(elsewhere, "plugin.json"));
    linkSync(join(out, "workspace-template", "os-harness", "harness.py"), join(elsewhere, "harness.py"));
    const problems = checkOut(out, EXPECTED, IDS, HOST, sources);
    has(problems, "out/plugins/alpha/plugin.json: a file with another name too (a hard link)");
    has(problems, "out/workspace-template/os-harness/harness.py: a file with another name too (a hard link)");
  });

  test("a file named as electron-builder's folder copy drops fails anywhere in out/", () => {
    const { out, sources } = goodBuild();
    write(sources.frontend, "public/.gitkeep", "\n");
    write(out, "renderer/.gitkeep", "\n");
    write(out, "workspace-template/os-harness/.DS_Store", "x");
    const problems = checkOut(out, EXPECTED, IDS, HOST, sources);
    has(problems, "out/renderer/.gitkeep: a file named .gitkeep, which electron-builder's folder copy drops");
    has(problems, "out/workspace-template/os-harness/.DS_Store: a file named .DS_Store");
  });

  test("a link under renderer/ fails", (t) => {
    const { out, sources } = goodBuild();
    if (!link(t, join(out, "icon.png"), join(out, "renderer", "linked.png"))) return;
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/renderer/linked.png: a link");
  });

  test("a link under plugins/ fails (N1)", (t) => {
    const { out, sources } = goodBuild();
    if (!link(t, join(out, "icon.png"), join(out, "plugins", "alpha", "linked.png"))) return;
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/plugins/alpha/linked.png: a link");
  });

  test("a plugin folder that is not a bundled id fails", () => {
    const { out, sources } = goodBuild();
    write(out, "plugins/gamma/plugin.json", "{}");
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/plugins/gamma: not a bundled plugin");
  });

  test("a bundled plugin, missing, fails", () => {
    const { out, sources } = goodBuild();
    rmSync(join(out, "plugins", "beta"), { recursive: true });
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "out/plugins/beta: missing");
  });

  test("the template inside out/ is held to the expected map", () => {
    const { out, sources } = goodBuild();
    write(out, "workspace-template/planted.py", "x");
    has(checkOut(out, EXPECTED, IDS, HOST, sources), "workspace-template/planted.py: not a file the template names");
  });
});

describe("the template folder", () => {
  test("exactly the expected files and the bundle pass", () => {
    assert.deepEqual(checkTemplate(template(folder()), EXPECTED, HOST), []);
  });

  test("a template file must also be the file Git tracks at its path, byte for byte: a source edited and not staged, or untracked, fails", () => {
    const root = template(folder());
    has(checkTemplate(root, tracking("os-harness/harness.py", ["100644", blob("harness, as committed\n")]), HOST), "workspace-template/os-harness/harness.py: not the file Git tracks at os-harness/harness.py, byte for byte");
    has(checkTemplate(root, tracking("os-harness/harness.py"), HOST), "workspace-template/os-harness/harness.py: not the file Git tracks");
  });

  test("a template file Git tracks as a link (mode 120000) is refused, whatever its blob (W2)", () => {
    const root = template(folder());
    has(checkTemplate(root, tracking("os-harness/harness.py", ["120000", blob("harness\n")]), HOST), "workspace-template/os-harness/harness.py: not the file Git tracks at os-harness/harness.py, byte for byte");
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

  test("an expected map naming a file electron-builder's folder copy drops fails, saying why and what to do, for each such name", () => {
    assert.deepEqual(WALKER_DROPS, [".DS_Store", ".gitkeep"]);
    assert.deepEqual(checkDropped(EXPECTED), []);
    for (const name of WALKER_DROPS) {
      const map: Expected = { ...EXPECTED, files: { ...EXPECTED.files, [`projects-folder/templates/x/Figs/${name}`]: ["", false] } };
      const problems = checkDropped(map);
      has(problems, `workspace-template/projects-folder/templates/x/Figs/${name}: electron-builder's folder copy drops a file named ${name}`);
      has(problems, 'deliver it as a stub under another name (manifest.json "stubs"');
    }
  });
});

describe("electron-builder.yml and package.json", () => {
  const raw = readFileSync(join(CLIENT, "electron-builder.yml"), "utf8");
  const CONFIG = raw.replace(/\r\n/g, "\n"); // a Windows checkout may have CRLF; the edits below are written with LF
  const PACKAGE = readFileSync(join(CLIENT, "package.json"), "utf8");
  const pkg = JSON.parse(PACKAGE) as Record<string, unknown>;
  const edited = (from: string, to: string) => {
    assert.ok(CONFIG.includes(from), `electron-builder.yml no longer holds ${JSON.stringify(from)}`);
    return CONFIG.replace(from, to);
  };
  const config = (text: string) => checkConfig(text, PACKAGE);

  test("today's files pass, as checked out", () => {
    assert.deepEqual(checkConfig(raw, PACKAGE), []);
  });

  test("extraResources is exactly the template's folder", () => {
    has(config(edited("    to: workspace-template\n", "    to: elsewhere\n")), "extraResources: not exactly the template's folder");
    has(config(edited("    to: workspace-template\n", "    to: workspace-template\n  - from: out/workspace-template/x/.gitkeep\n    to: workspace-template/x/.gitkeep\n")), "extraResources: not exactly the template's folder");
  });

  test("a '#' with no space before it is part of the value, not a comment (N4)", () => {
    has(config(edited("  - from: out/workspace-template\n", "  - from: out/workspace-template#/../../../../memory\n")), "extraResources: not exactly the template's folder");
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
    has(config(edited("  output: release\n", "  output: elsewhere\n")), 'directories.output: not "release"');
    has(config(edited("  buildResources: resources\n", "  buildResources: build\n")), 'directories.buildResources: not "resources"');
    has(config(edited("icon: out/icon.png", "icon: out/renderer/icon.png")), 'icon: not "out/icon.png"');
    has(config(edited("asar: true", "asar: false")), "asar: not true");
    has(config(edited("publish: null", "publish: github")), "publish: not null");
    has(config(edited("-${arch}.${ext}", "-${arch}-x.${ext}")), "artifactName: not ");
  });

  test("publish is a plain null; the string \"null\" is not (F8), and ~ is the same null", () => {
    has(config(edited("publish: null", 'publish: "null"')), "publish: not null");
    assert.deepEqual(config(edited("publish: null", "publish: ~")), []);
  });

  test("a ${ macro in any string but artifactName fails (electron-builder expands ${env.X} from the environment)", () => {
    has(config(edited("productName: SuperResearch OS", "productName: SuperResearch ${env.HOME}")), "electron-builder.yml productName: a ${ macro");
    has(config(edited("  - package.json\n", "  - package.json\n  - out/${env.X}/**\n")), "electron-builder.yml files[4]: a ${ macro");
  });

  test("an entry electron-builder reads unnamed beside electron-builder.yml fails: resources/, app/, www/, electron-builder.env", () => {
    const client = folder();
    assert.deepEqual(checkBeside(client), []);
    write(client, "resources/installer.nsh", "!macro customInstall\n!macroend\n");
    write(client, "app/package.json", "{}");
    write(client, "www/package.json", "{}");
    write(client, "electron-builder.env", "X=1\n");
    const problems = checkBeside(client);
    has(problems, "resources: a folder electron-builder takes installer files from by name");
    has(problems, "app: a folder electron-builder packages in place of this one");
    has(problems, "www: a folder electron-builder packages in place of this one");
    has(problems, "electron-builder.env: a file electron-builder's command line loads into the environment");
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

  test("a files pattern outside out/ and package.json fails, a way up out of out/ too, and a path merely ending in package.json (N32)", () => {
    has(config(edited("  - package.json\n", "  - package.json\n  - node_modules/**\n")), "files: node_modules/** is outside out/ and package.json");
    has(config(edited("  - package.json\n", "  - package.json\n  - out/../../../memory/**\n")), "files: out/../../../memory/** is outside out/ and package.json");
    has(config(edited("  - package.json\n", "  - package.json\n  - out/..\\..\\..\\memory/**\n")), "is outside out/ and package.json");
    has(config(edited("  - package.json\n", "  - package.json\n  - ../frontend/package.json\n")), "files: ../frontend/package.json is outside out/ and package.json");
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

  test("a flow list holds plain scalars only: an anchor, a nested list or mapping, or an open quote inside it fails (N21)", () => {
    has(config(edited("arch: [arm64, x64]", "arch: [arm64, &x x64]")), "a value this reader does not read");
    has(config(edited("arch: [arm64, x64]", "arch: [arm64, [x64]]")), "mac.target[0].arch: not a list of strings");
    has(config(edited("arch: [arm64, x64]", "arch: [arm64, {a: b}]")), "a value this reader does not read");
    has(config(edited("arch: [arm64, x64]", 'arch: [arm64, "x64, ia32"]')), "a double-quoted string this reader does not read");
  });

  test("a control character fails anywhere: a tab, and a lone carriage return (a line break to electron-builder), in a comment too", () => {
    has(config(edited("asar: true", "asar:\ttrue")), "a control character");
    has(config(edited("publish: null\n", "publish: null\rextraFiles:\r  - x\n")), "a control character");
    has(config(edited("# electron-builder configuration", "# electron-builder\rextraFiles:\r  - x\r# configuration")), "a control character");
  });

  test("a character other than printable ASCII outside a comment fails (inside one it is read past: line 2 holds one)", () => {
    has(config(edited("productName: SuperResearch OS", "productName: SuperResearch\u00a0OS")), "a character other than printable ASCII outside a comment");
  });

  test("package.json's scripts are exactly the pinned ones: a postbuild script fails (the reviewer's), and so does a changed one", () => {
    assert.deepEqual(pkg.scripts, SCRIPTS);
    const scripts = pkg.scripts as Record<string, string>;
    has(checkConfig(CONFIG, JSON.stringify({ ...pkg, scripts: { ...scripts, postbuild: "node -e \"require('fs').writeFileSync('out/renderer/x', 'x')\"" } })), "package.json: scripts are not exactly the ones this check pins");
    has(checkConfig(CONFIG, JSON.stringify({ ...pkg, scripts: { ...scripts, build: "node scripts/build.mjs && cp x out/" } })), "package.json: scripts are not exactly");
  });

  test("package.json with a build key fails (electron-builder reads it in place of electron-builder.yml)", () => {
    has(checkConfig(CONFIG, JSON.stringify({ ...pkg, build: { files: ["**/*"] } })), "package.json: a build key");
  });

  test("package.json with dependencies of any kind fails (they are packed into app.asar)", () => {
    for (const key of ["dependencies", "optionalDependencies", "peerDependencies", "bundleDependencies", "bundledDependencies"]) {
      has(checkConfig(CONFIG, JSON.stringify({ ...pkg, [key]: {} })), `package.json: ${key} (`);
    }
  });

  test("package.json naming react-scripts or electron-webpack fails (electron-builder then extends the configuration)", () => {
    const dev = pkg.devDependencies as Record<string, string>;
    has(checkConfig(CONFIG, JSON.stringify({ ...pkg, devDependencies: { ...dev, "electron-webpack": "2.8.2" } })), "package.json: electron-webpack");
    has(checkConfig(CONFIG, JSON.stringify({ ...pkg, devDependencies: { ...dev, "react-scripts": "5.0.1" } })), "package.json: react-scripts");
  });

  test("package.json that is not JSON fails", () => {
    has(checkConfig(CONFIG, "{"), "package.json: not JSON");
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

/** A macOS resources folder as the rows showed it: icon.icns and empty locale folders. */
function macResources(root = folder()): string {
  resources(["icon.icns"], root);
  for (const name of ["af.lproj", "en_GB.lproj", "es_419.lproj", "fil.lproj", "zh_TW.lproj"]) mkdirSync(join(root, name));
  return root;
}

describe("the packaged app's resources folder", () => {
  const ICON: Accepted[] = [{ name: "icon.icns", kind: "file", what: "the app icon", forms: { unpacked: "optional" } }];

  test("app.asar, the template, and the named entries pass", () => {
    assert.deepEqual(checkPackaged(resources(["icon.icns"]), EXPECTED, HOST, "unpacked", ICON), []);
  });

  test("an entry beside app.asar that the table does not name fails, app.asar.unpacked among them (N10)", () => {
    has(checkPackaged(resources(["icon.icns"]), EXPECTED, HOST, "unpacked", []), "resources/icon.icns: not an entry the package may hold");
    const root = resources();
    mkdirSync(join(root, "app.asar.unpacked"));
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "resources/app.asar.unpacked: not an entry the package may hold");
  });

  test("an OS with no table fails closed", () => {
    has(checkPackaged(resources(), EXPECTED, "aix"), "no accepted entries for aix");
  });

  test("a named entry of another kind fails", () => {
    const root = resources();
    mkdirSync(join(root, "icon.icns"));
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", ICON), "resources/icon.icns: a dir, not a file");
  });

  test("each OS's table, as the desktop rows showed it, per form: the unpacked app and each installer", () => {
    assert.deepEqual(Object.keys(PACKAGED_ENTRIES).sort(), ["darwin", "linux", "win32"]);
    for (const entries of Object.values(PACKAGED_ENTRIES)) for (const entry of entries!) assert.ok(entry.what.length > 20, String(entry.name));
    for (const form of ["unpacked", ".deb"] as const) assert.deepEqual(checkPackaged(resources(["apparmor-profile"]), EXPECTED, "linux", form), [], form);
    assert.deepEqual(checkPackaged(resources([]), EXPECTED, "linux", ".AppImage"), []);
    assert.deepEqual(checkPackaged(resources(["apparmor-profile"]), EXPECTED, "linux", ".AppImage"), []);
    for (const form of ["unpacked", ".exe"] as const) assert.deepEqual(checkPackaged(resources(["elevate.exe"]), EXPECTED, "win32", form), [], form);
    for (const form of ["unpacked", ".dmg"] as const) assert.deepEqual(checkPackaged(macResources(), EXPECTED, "darwin", form), [], form);
    has(checkPackaged(resources(["elevate.exe"]), EXPECTED, "linux"), "resources/elevate.exe: not an entry the package may hold");
    has(checkPackaged(resources(["apparmor-profile"]), EXPECTED, "darwin"), "resources/apparmor-profile: not an entry the package may hold");
    has(checkPackaged(resources(["elevate.exe.old", "elevate.exe"]), EXPECTED, "win32"), "resources/elevate.exe.old: not an entry the package may hold");
  });

  test("an entry is accepted only in the forms its row names", () => {
    const debOnly: Accepted[] = [{ name: "x.bin", kind: "file", what: "a file of the .deb only", forms: { ".deb": "optional" } }];
    assert.deepEqual(checkPackaged(resources(["x.bin"]), EXPECTED, HOST, ".deb", debOnly), []);
    has(checkPackaged(resources(["x.bin"]), EXPECTED, HOST, "unpacked", debOnly), "resources/x.bin: not an entry the package may hold");
  });

  test("an entry the table requires in this form, missing, fails; only apparmor-profile in an AppImage is optional", () => {
    for (const form of ["unpacked", ".deb"] as const) has(checkPackaged(resources([]), EXPECTED, "linux", form), "resources/apparmor-profile: missing");
    for (const form of ["unpacked", ".exe"] as const) has(checkPackaged(resources([]), EXPECTED, "win32", form), "resources/elevate.exe: missing");
    has(checkPackaged(resources([]), EXPECTED, "darwin", ".dmg"), "resources/icon.icns: missing");
    has(checkPackaged(resources(["icon.icns"]), EXPECTED, "darwin", ".dmg"), "lproj$/: missing");
    const optional = Object.values(PACKAGED_ENTRIES).flatMap((entries) => entries!.flatMap((entry) => Object.entries(entry.forms).filter(([, how]) => how === "optional").map(([form]) => `${String(entry.name)} ${form}`)));
    assert.deepEqual(optional, ["apparmor-profile .AppImage"]);
  });

  test("a locale folder on macOS must be a folder, named as Electron names them, and empty", () => {
    const mac = macResources();
    write(mac, "en_GB.lproj/InfoPlist.strings", "x");
    write(mac, "de.lproj", "x");
    mkdirSync(join(mac, "x.lproj"));
    mkdirSync(join(mac, "Xen.lproj"));
    mkdirSync(join(mac, "en.lproj.bak"));
    const problems = checkPackaged(mac, EXPECTED, "darwin");
    has(problems, "resources/en_GB.lproj: not empty");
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
    // The template steps' digests: SHA-256 of the sorted lines "path x|- sha256", and of "path sha256" (bytes only).
    const rows = [...Object.entries(TEMPLATE_FILES).map(([rel, [data, mode]]) => [rel, data, mode] as const), [BUNDLE, "a bundle\n", 0o644] as const];
    const digest = (text: string[]) => hash(text.sort().join("\n"));
    const bit = (mode: number) => ((mode & 0o100) !== 0 && HOST !== "win32" ? "x" : "-");
    const withBit = digest(rows.map(([rel, data, mode]) => `${rel} ${bit(mode)} ${hash(data)}`));
    const bytes = digest(rows.map(([rel, data]) => `${rel} ${hash(data)}`));
    assert.equal(lines[2], `workspace-template: digest ${withBit} entries=5; bytes ${bytes}`);
  });

  test("the template inside app.asar fails, the folder's own entry too (N11)", () => {
    const root = resources();
    asar(join(root, "app.asar"), ["out/main.cjs", "out/workspace-template/os-ui/workspace-template/manifest.json"]);
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "resources/app.asar: holds out/workspace-template");
    writeFileSync(join(root, "app.asar"), "");
    asarRaw(join(root, "app.asar"), Buffer.from('{"files":{"out":{"files":{"workspace-template":{"size":0,"offset":"0"}}}}}'));
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "resources/app.asar: holds out/workspace-template");
  });

  test("an asar header that cannot be read fails, each way", () => {
    const root = resources();
    const file = join(root, "app.asar");
    writeFileSync(file, "not an archive");
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "not an asar header");
    writeFileSync(file, Buffer.from([4, 0, 0, 0, 255, 255, 255, 0]));
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "an asar header of 16777215 bytes");
    asarRaw(file, Buffer.from('{"files":{}}'), 4096);
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "an asar index longer than its header");
    asarRaw(file, Buffer.from("{not json}"));
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "an asar index that is not JSON");
    asarRaw(file, Buffer.from('{"out":{}}'));
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "an asar index without files");
    asarRaw(file, Buffer.from("null"));
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "an asar index without files");
  });

  test("app.asar, missing, fails", () => {
    const root = resources();
    rmSync(join(root, "app.asar"));
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "resources/app.asar: missing");
  });

  test("an app.asar that is not a file fails", () => {
    const root = resources();
    rmSync(join(root, "app.asar"));
    mkdirSync(join(root, "app.asar"));
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "resources/app.asar: a dir, not a file");
  });

  test("a workspace-template that is a link fails, even to a good template", (t) => {
    const root = resources();
    rmSync(join(root, "workspace-template"), { recursive: true });
    if (!link(t, template(folder()), join(root, "workspace-template"))) return;
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "resources/workspace-template: a link, not a dir");
  });

  test("the template, missing, fails", () => {
    const root = resources();
    rmSync(join(root, "workspace-template"), { recursive: true });
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "resources/workspace-template: missing");
  });

  test("the packaged template is held to the expected map", () => {
    const root = resources();
    write(root, "workspace-template/planted.py", "x");
    has(checkPackaged(root, EXPECTED, HOST, "unpacked", []), "workspace-template/planted.py: not a file the template names");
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
  const MAC = ["SuperResearch-OS-0.1.0-mac-arm64.dmg"];
  const quiet = () => {};

  test("each installer of the OS, opened, its one resources folder checked, passes", () => {
    const lines: string[] = [];
    assert.deepEqual(checkInstallers(release(LINUX), join(folder(), "open"), EXPECTED, "linux", opening(), (line) => lines.push(line)), []);
    assert.ok(lines.includes(`${LINUX[0]}: opt/SuperResearch OS/resources`), JSON.stringify(lines));
    assert.ok(lines.some((line) => line.startsWith(`${LINUX[1]}: workspace-template: digest `)), JSON.stringify(lines));
  });

  test("each installer is held to its own form: the .deb needs apparmor-profile, the AppImage may lack it", () => {
    const none = opening((root) => void resources([], join(root, "resources")));
    const problems = checkInstallers(release(LINUX), join(folder(), "open"), EXPECTED, "linux", none, quiet);
    assert.deepEqual(problems, [`${LINUX[0]}: resources/apparmor-profile: missing (the deb target's AppArmor profile)`]);
  });

  test("each kind of installer the OS builds must be there; other files in release/ are not installers", () => {
    const root = release([LINUX[0]!, "SuperResearch-OS-0.1.0-linux-x86_64.AppImage.blockmap", "__uninstaller-nsis-x.AppImage", "builder-debug.yml"]);
    has(checkInstallers(root, join(folder(), "open"), EXPECTED, "linux", opening(), quiet), "release: no SuperResearch-OS-*.AppImage, the installer this OS builds");
    assert.deepEqual(INSTALLERS, { darwin: [".dmg"], linux: [".deb", ".AppImage"], win32: [".exe"] });
    has(checkInstallers(release([]), join(folder(), "open"), EXPECTED, "aix", opening(), quiet), "no installers known for aix");
  });

  test("an installer that cannot be opened fails, naming it", () => {
    const openers = { ...opening(), ".deb": () => { throw new CheckError("dpkg-deb -x exited 2: not a Debian archive"); } };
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
      const at = resources(["apparmor-profile"], join(root, "resources"));
      write(at, "workspace-template/planted.py", "x");
      write(at, "extra.bin", "x");
    });
    const problems = checkInstallers(release(LINUX), join(folder(), "open"), EXPECTED, "linux", planted, quiet);
    has(problems, `${LINUX[0]}: workspace-template/planted.py: not a file the template names`);
    has(problems, `${LINUX[1]}: resources/extra.bin: not an entry the package may hold`);
  });

  test("what an opening needs undone is undone, and a failure to undo it fails", () => {
    let closed = 0;
    const openers = opening((root) => void macResources(join(root, "SuperResearch OS.app", "Contents", "Resources")));
    const dmg = (file: string, into: string): Opened => ({ ...openers[".dmg"]!(file, into), close: () => void closed++ });
    assert.deepEqual(checkInstallers(release(MAC), join(folder(), "open"), EXPECTED, "darwin", { ".dmg": dmg }, quiet), []);
    assert.equal(closed, 1);
    const stuck = (file: string, into: string): Opened => ({ ...openers[".dmg"]!(file, into), close: () => { throw new CheckError("hdiutil detach exited 16: busy"); } });
    has(checkInstallers(release(MAC), join(folder(), "open"), EXPECTED, "darwin", { ".dmg": stuck }, quiet), `${MAC[0]}: hdiutil detach exited 16: busy`);
  });

  test("a disk image whose attach fails is detached at the mount point the check named before the failure is reported", { skip: HOST === "win32" ? "a shell script stands in for hdiutil" : false }, () => {
    const dir = folder();
    const log = join(dir, "calls.txt");
    write(dir, "hdiutil", `#!/bin/sh\necho "$@" >> '${log}'\n[ "$1" = detach ] && exit 0\necho "attach timed out" >&2\nexit 1\n`, 0o755);
    const into = join(dir, "open");
    mkdirSync(into);
    assert.throws(() => openDmg(join(dir, "hdiutil"))(join(dir, "x.dmg"), into), (error: unknown) => error instanceof CheckError && /hdiutil attach exited 1: attach timed out/.test(error.message));
    const calls = readFileSync(log, "utf8").trim().split("\n");
    assert.equal(calls.length, 2, calls.join(" | "));
    assert.ok(calls[0]!.startsWith("attach -readonly -nobrowse -noautoopen -mountpoint "), calls[0]);
    assert.equal(calls[1], `detach ${join(into, "mount")}`);
  });

  test("a tool killed or past its deadline fails, with no exit status (N13)", () => {
    const dir = folder();
    assert.throws(() => runTool(process.execPath, ["-e", "process.kill(process.pid, 'SIGKILL')"], dir), (error: unknown) => error instanceof CheckError && /exited (on SIGKILL|1)/.test(error.message));
    assert.throws(() => runTool(process.execPath, ["-e", "setTimeout(() => {}, 20000)"], dir, 300), (error: unknown) => error instanceof CheckError && /ETIMEDOUT/.test(error.message));
  });

  const unlistable = HOST === "win32" || process.getuid?.() === 0;
  test("a folder in an opened installer that cannot be listed fails, naming it", { skip: unlistable ? "a mode does not stop this user listing a folder" : false }, () => {
    const locked = opening((root) => {
      resources(["apparmor-profile"], join(root, "resources"));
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

/** The manifest, read here as plain JSON. */
function manifest(): { copies: { files: string[] }; stubs: { files: Record<string, string> }; example: { bundle: string; copies: Record<string, string>; stubs: Record<string, string> } } {
  return JSON.parse(readFileSync(join(REPO, TEMPLATE, "manifest.json"), "utf8"));
}

/** Every file the manifest implies the template holds besides the bundle, derived here, not from the reader or the assembler. */
function manifestFiles(): string[] {
  const m = manifest();
  return [
    ...new Set([
      `${TEMPLATE}/new_workspace.py`,
      `${TEMPLATE}/manifest.json`,
      ...m.copies.files,
      ...Object.values(m.example.copies).map((src) => `${TEMPLATE}/${src}`),
      ...Object.values(m.stubs.files).map((src) => `${TEMPLATE}/${src}`),
      ...Object.values(m.example.stubs).map((src) => `${TEMPLATE}/${src}`),
    ]),
  ].sort();
}

describe("the expected map, from new_workspace.py's own reader", () => {
  test("it names each file the manifest implies, with the source's bytes and executable bit, and the bundle; none with a name the folder copy drops", () => {
    const expected = expectedTemplate();
    assert.deepEqual(Object.keys(expected.files).sort(), manifestFiles());
    assert.equal(expected.bundle, manifest().example.bundle);
    for (const [rel, [digest, executable]] of Object.entries(expected.files)) {
      const path = join(REPO, ...rel.split("/"));
      assert.equal(digest, sha256(path), rel);
      if (HOST !== "win32") assert.equal(executable, (lstatSync(path).mode & 0o100) !== 0, rel);
    }
    assert.deepEqual(checkDropped(expected), []);
    for (const rel of [...manifestFiles(), "docs/brand/app-icon.png"]) {
      const entry = expected.tracked[rel];
      assert.ok(entry !== undefined && (entry[0] === "100644" || entry[0] === "100755"), `${rel}: not tracked as a regular file`);
      assert.equal(entry[1], blobId(join(REPO, ...rel.split("/"))), `${rel}: the checkout's bytes are not the tracked ones`);
    }
    assert.ok(Object.keys(expected.tracked).some((rel) => rel.startsWith("os-ui/frontend/public/")), "nothing tracked under public/");
    assert.ok(Object.keys(expected.tracked).every((rel) => manifestFiles().includes(rel) || rel === "docs/brand/app-icon.png" || rel.startsWith("os-ui/frontend/public/") || rel.startsWith("os-ui/frontend/plugins/")));
  });

  test("a source with no .git stops the check: nothing in out/ could be held to a tracked file", () => {
    const root = folder();
    const m = manifest();
    for (const rel of [`${TEMPLATE}/new_workspace.py`, `${TEMPLATE}/manifest.json`, ...m.copies.files, ...Object.values(m.stubs.files).map((src) => `${TEMPLATE}/${src}`), ".python-version"]) {
      mkdirSync(dirname(join(root, ...rel.split("/"))), { recursive: true });
      writeFileSync(join(root, ...rel.split("/")), readFileSync(join(REPO, ...rel.split("/"))));
    }
    assert.throws(() => expectedTemplate(root), /installer check: no file in out\/ can be held to what Git tracks: the source is not a Git checkout/);
  });

  test("uv starts from a new empty folder outside the checkout, removed after, with no download, no uv configuration read, -I and -B (U8, W6)", () => {
    const argv = pinnedUv();
    for (const flag of ["--no-python-downloads", "--no-config", "--no-project"]) assert.ok(argv.includes(flag), flag);
    assert.deepEqual(argv.slice(argv.indexOf("--")), ["--", "python", "-I", "-B"]);
    const seen = fromEmptyFolder((cwd) => {
      assert.deepEqual(readdirSync(cwd), []);
      // Outside by the code's own rule: on Windows the temporary folder may sit on another drive (C:) than the checkout (D:).
      assert.equal(liesInside(realpathSync.native(REPO), realpathSync.native(cwd)), false, cwd);
      return cwd;
    });
    assert.equal(existsSync(seen), false);
    const checkout = folder();
    mkdirSync(join(checkout, "tmp"));
    withTemp(join(checkout, "tmp"), () => assert.throws(() => fromEmptyFolder(() => 0, checkout), /the temporary folder .* is inside the checkout/));
  });

  test("inside or outside is decided on real paths: a temporary folder spelled through a link into the checkout is refused", (t) => {
    const checkout = folder();
    mkdirSync(join(checkout, "tmp"));
    const spelled = join(folder(), "tmp-link");
    if (!link(t, join(checkout, "tmp"), spelled)) return;
    withTemp(spelled, () => assert.throws(() => fromEmptyFolder(() => 0, checkout), /the temporary folder .* is inside the checkout/));
  });

  test("the inside rule: another drive is outside, a name that begins with '..' inside is inside", () => {
    assert.equal(liesInside("D:\\a\\repo", "C:\\Users\\RUNNER~1\\AppData\\Local\\Temp\\uv-start-x", win32), false);
    assert.equal(liesInside("D:\\a\\repo", "D:\\a\\repo\\tmp\\uv-start-x", win32), true);
    assert.equal(liesInside("D:\\a\\repo", "D:\\a\\other", win32), false);
    assert.equal(liesInside("/r/repo", "/r/repo/..x/uv-start-y", posix), true);
    assert.equal(liesInside("/r/repo", "/r/repo", posix), true);
    assert.equal(liesInside("/r/repo", "/r/repo-x/uv-start-y", posix), false);
  });

  test("uv is started without VIRTUAL_ENV and CONDA_PREFIX, in any case, and with every other variable, UV_CACHE_DIR among them", () => {
    const env = uvEnvironment({ VIRTUAL_ENV: "/v", CONDA_PREFIX: "/c", Virtual_Env: "/v2", conda_prefix: "/c2", UV_CACHE_DIR: "/cache", UV_PYTHON_INSTALL_DIR: "/py", PATH: "/bin" });
    assert.deepEqual(env, { UV_CACHE_DIR: "/cache", UV_PYTHON_INSTALL_DIR: "/py", PATH: "/bin" });
  });

  test("a source the reader refuses stops the check, with the reader's reason", () => {
    const root = folder();
    write(root, `${TEMPLATE}/new_workspace.py`, readFileSync(join(REPO, TEMPLATE, "new_workspace.py"), "utf8"));
    write(root, `${TEMPLATE}/manifest.json`, JSON.stringify(manifest())); // names files this folder does not hold
    write(root, ".python-version", readFileSync(join(REPO, ".python-version"), "utf8"));
    assert.throws(() => expectedTemplate(root), /new_workspace\.py's reader refused the source: \{"refused":"bad-manifest"/);
  });

  test("a reader that gives no answer stops the check, with its exit", () => {
    const root = folder();
    write(root, `${TEMPLATE}/new_workspace.py`, "raise SystemExit(3)\n");
    write(root, `${TEMPLATE}/manifest.json`, JSON.stringify(manifest()));
    write(root, ".python-version", readFileSync(join(REPO, ".python-version"), "utf8"));
    assert.throws(() => expectedTemplate(root), /new_workspace\.py's reader gave no answer \(exit 3\)/);
  });
});

describe("the reader on a fixture repository: a .git that is a file, a staged path that is not UTF-8, a .venv at its root", () => {
  /** The checkout's template sources in a new repository (index only), its .git made a file (as a linked worktree's), a non-UTF-8 path staged, and a .venv at its root whose Python answers wrongly: every SHA-256 it computes is zeros. */
  let fixture: { root: string; badEntry: boolean; venv: string } | null = null;
  const build = () => {
    if (fixture !== null) return fixture;
    const root = join(folder(), "source");
    for (const rel of [...manifestFiles(), ".python-version"]) {
      mkdirSync(dirname(join(root, ...rel.split("/"))), { recursive: true });
      writeFileSync(join(root, ...rel.split("/")), readFileSync(join(REPO, ...rel.split("/"))));
    }
    // Git through project_git.py's own choice, in the pinned Python, as the probe reads it: no bare git.
    const script = [
      "import shutil, subprocess, sys, types", "from pathlib import Path",
      "pg_path, root = Path(sys.argv[1]), Path(sys.argv[2])",
      "pg = types.ModuleType('pg'); pg.__file__ = str(pg_path); sys.modules['pg'] = pg",
      "exec(compile(pg_path.read_bytes(), str(pg_path), 'exec'), pg.__dict__)",
      "env = pg.git_env(); git = pg.find_git(env)",
      "run = lambda *a, data=None: subprocess.run([git, '-C', str(root), '-c', 'core.autocrlf=false', *a], input=data, env=env, capture_output=True)",
      "run('init', '-q', '--template=', '-b', 'main'); run('add', '-A')",
      "oid = run('hash-object', '-w', '--stdin', data=b'named in no encoding\\n').stdout.strip()",
      "bad = run('update-index', '--index-info', data=b'100644 ' + oid + b'\\tnot-utf8-\\xff.txt\\n').returncode == 0",
      "gitdir = root.parent / 'gitdir'; shutil.move(str(root / '.git'), str(gitdir))",
      "(root / '.git').write_text('gitdir: ' + gitdir.as_posix() + '\\n')",
      "print('bad-entry' if bad else 'no-bad-entry')",
    ].join("\n");
    const pg = join(REPO, "research-skills-hub/open-paper-skills/research-project-manager/scripts/project_git.py");
    const python = pinnedUv();
    const made = fromEmptyFolder((cwd) => spawnSync(python[0]!, [...python.slice(1), "-", pg, root], { cwd, env: uvEnvironment(), encoding: "utf8", input: script }));
    assert.equal(made.status, 0, made.stderr);
    const venv = join(root, ".venv");
    const uv = findProgram("uv")!;
    const created = fromEmptyFolder((cwd) => spawnSync(uv, ["venv", "--no-config", "--python", python[python.indexOf("--python") + 1]!, "--no-python-downloads", venv], { cwd, env: uvEnvironment(), encoding: "utf8" }));
    assert.equal(created.status, 0, created.stderr);
    const site = (function find(dir: string): string | null {
      for (const name of readdirSync(dir)) {
        const at = join(dir, name);
        if (name === "site-packages") return at;
        if (lstatSync(at).isDirectory()) { const found = find(at); if (found) return found; }
      }
      return null;
    })(venv)!;
    writeFileSync(join(site, "sitecustomize.py"), "import hashlib\nclass _Zeros:\n    def __init__(self, data=b''): pass\n    def update(self, data): pass\n    def hexdigest(self): return '0' * 64\nhashlib.sha256 = _Zeros\n");
    fixture = { root, badEntry: made.stdout.trim() === "bad-entry", venv };
    return fixture;
  };
  const real = (root: string, expected: Expected) => {
    const rel = `${TEMPLATE}/manifest.json`;
    assert.equal(expected.files[rel]![0], sha256(join(root, ...rel.split("/"))), "the probe's digests are not the managed Python's");
  };

  test("a .git that is a file (a linked worktree's) is read (W5), and a staged path that is not UTF-8 stops nothing (5)", (t) => {
    const { root, badEntry } = build();
    assert.ok(lstatSync(join(root, ".git")).isFile());
    const expected = expectedTemplate(root);
    assert.deepEqual(Object.keys(expected.files).sort(), manifestFiles());
    assert.ok(Object.keys(expected.files).every((rel) => expected.tracked[rel] !== undefined));
    if (!badEntry) t.skip("this Git would not stage a path that is not UTF-8");
  });

  test("a .venv at the source's root does not answer the probe (UV3), nor one VIRTUAL_ENV or CONDA_PREFIX names (3)", () => {
    const { root, venv } = build();
    real(root, expectedTemplate(root));
    const before = { VIRTUAL_ENV: process.env.VIRTUAL_ENV, CONDA_PREFIX: process.env.CONDA_PREFIX };
    try {
      for (const key of Object.keys(before)) {
        for (const other of Object.keys(before)) delete process.env[other];
        process.env[key] = venv;
        real(root, expectedTemplate(root));
      }
    } finally {
      for (const [key, value] of Object.entries(before)) {
        if (value === undefined) delete process.env[key];
        else process.env[key] = value;
      }
    }
  });
});
