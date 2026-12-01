// Builds everything the desktop client loads into out/:
//   out/renderer/   the os-ui frontend (vite build), without the generator's
//                   state.json or the paper-wiki cache copy: both are read
//                   from the open workspace at run time;
//   out/main.cjs    the main process, bundled with the shared os-ui endpoints;
//   out/preload.cjs the window's bridge;
//   out/plugins/    each bundled plugin's plugin.json, and its site/ folder if
//                   it has one (its main.ts bundled as main.js), which the
//                   main process loads at start;
//   out/icon.png    the app icon, copied from docs/brand/app-icon.png;
//   out/workspace-template/
//                   a source root new_workspace.py runs from with no .git: the
//                   files of os-ui/workspace-template/manifest.json at their own
//                   paths, and the example's bundle, built by this checkout's
//                   new_workspace.py --build-example-bundle through uv with the
//                   pinned Python (scripts/workspace-template.ts). It needs uv,
//                   that Python installed, and Git, in a checkout whose HEAD holds
//                   the example; the installer carries it outside app.asar.
//
// Usage: node scripts/build.mjs   (installs the frontend's packages on first run)
import { execFileSync } from "node:child_process";
import { copyFileSync, cpSync, existsSync, mkdirSync, readdirSync, rmSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";
import { BUNDLED_IDS } from "../../frontend/plugins/bundled.ts";
import { BuildError, assemble, buildBundle, pinnedPython, readManifest, uvPython } from "./workspace-template.ts";

const CLIENT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const FRONTEND = resolve(CLIENT, "../frontend");
const REPO = resolve(CLIENT, "../..");
const OUT = join(CLIENT, "out");
const npm = process.platform === "win32" ? "npm.cmd" : "npm";

function step(message) {
  console.log(`> ${message}`);
}

rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });

if (!existsSync(join(FRONTEND, "node_modules", "vite"))) {
  step("installing os-ui/frontend packages (first build)");
  execFileSync(npm, ["ci", "--no-audit", "--no-fund"], { cwd: FRONTEND, stdio: "inherit", shell: process.platform === "win32" });
}

step("building the renderer (os-ui/frontend)");
execFileSync(process.execPath, [join(FRONTEND, "node_modules", "vite", "bin", "vite.js"), "build", "--outDir", join(OUT, "renderer"), "--emptyOutDir"], {
  cwd: FRONTEND,
  stdio: "inherit",
});
// public/ holds the dev server's caches; the client serves both from the workspace.
rmSync(join(OUT, "renderer", "state.json"), { force: true });
rmSync(join(OUT, "renderer", "paper-wiki"), { recursive: true, force: true });

step("bundling the main process and preload");
const common = { bundle: true, platform: "node", format: "cjs", target: "node22", external: ["electron"], sourcemap: true, logLevel: "warning" };
await build({ ...common, entryPoints: [join(CLIENT, "src/main/index.ts")], outfile: join(OUT, "main.cjs") });
await build({ ...common, entryPoints: [join(CLIENT, "src/preload/index.ts")], outfile: join(OUT, "preload.cjs") });

// Only the manifest and site/ are shipped: a plugin's handler code is compiled
// into main.cjs (server/pluginHandlers.ts), never loaded from its folder. A
// site's TypeScript (its entry site/main.ts, the modules it imports, and their
// tests) is not copied: the entry is bundled into site/main.js, one classic
// script with no imports, which the page loads under PLUGIN_CSP's
// `script-src 'self'` (A4 in os-ui/PLUGINS.md). The frontend's tsc checks it
// and its npm test runs the tests.
step("copying the bundled plugins (os-ui/frontend/plugins)");
const PLUGINS = join(FRONTEND, "plugins");
for (const entry of readdirSync(PLUGINS, { withFileTypes: true })) {
  const from = join(PLUGINS, entry.name);
  if (!entry.isDirectory() || !existsSync(join(from, "plugin.json"))) continue;
  const to = join(OUT, "plugins", entry.name);
  mkdirSync(to, { recursive: true });
  copyFileSync(join(from, "plugin.json"), join(to, "plugin.json"));
  const site = join(from, "site");
  if (!existsSync(site)) continue;
  cpSync(site, join(to, "site"), { recursive: true, filter: (src) => !src.endsWith(".ts") });
  if (existsSync(join(site, "main.ts"))) {
    await build({
      entryPoints: [join(site, "main.ts")],
      outfile: join(to, "site", "main.js"),
      bundle: true,
      format: "iife",
      platform: "browser",
      target: "chrome130",
      logLevel: "warning",
    });
  }
}
const missing = BUNDLED_IDS.filter((id) => !existsSync(join(OUT, "plugins", id, "plugin.json")));
if (missing.length > 0) {
  throw new Error(`bundled plugins missing from out/plugins: ${missing.join(", ")} (each needs os-ui/frontend/plugins/<id>/plugin.json)`);
}

copyFileSync(join(REPO, "docs/brand/app-icon.png"), join(OUT, "icon.png"));

step("assembling the workspace template (os-ui/workspace-template)");
try {
  const manifest = readManifest(REPO);
  const template = join(OUT, "workspace-template");
  const files = assemble(REPO, template, manifest);
  const pin = pinnedPython(REPO);
  const done = buildBundle(REPO, join(template, ...manifest.example.bundle.split("/")), uvPython(pin), pin);
  step(`workspace template: ${files.length} files and the example's bundle (commit ${done.commit})`);
} catch (error) {
  if (!(error instanceof BuildError)) throw error;
  console.error(error.message);
  process.exit(1);
}
step(`done: ${OUT}`);
