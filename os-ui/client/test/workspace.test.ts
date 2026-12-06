import assert from "node:assert/strict";
import { mkdirSync, symlinkSync } from "node:fs";
import { join } from "node:path";
import { describe, test } from "node:test";
import { canonical, checkoutOf, describeProblem, initialWorkspace, missingMarkers, openRoutes, workspaceArgument } from "../src/main/workspace.ts";
import type { OpenRouteDeps } from "../src/main/workspace.ts";
import { tempTree, WORKSPACE_FILES } from "./helpers.ts";

describe("workspace detection", () => {
  test("markers", () => {
    const ws = tempTree(WORKSPACE_FILES);
    assert.deepEqual(missingMarkers(ws), []);
    const partial = tempTree({ "AGENTS.md": "" });
    assert.deepEqual(missingMarkers(partial), ["os-harness/harness.py", "os-ui/generator/generate.py"]);
    assert.deepEqual(missingMarkers(join(ws, "nope")), ["the folder itself"]);
    assert.deepEqual(missingMarkers(join(ws, "AGENTS.md")), ["the folder itself"], "a file is not a folder");
  });

  test("problem text names what is missing", () => {
    assert.equal(describeProblem("/w", []), null);
    assert.match(describeProblem("/w", ["AGENTS.md"])!, /not a Research OS folder: missing AGENTS\.md/);
    assert.match(describeProblem("/w", ["the folder itself"])!, /does not exist/);
  });

  test("a development run finds its checkout at the fixed place only", () => {
    const ws = tempTree({ ...WORKSPACE_FILES, "os-ui/client/package.json": "{}" });
    assert.equal(checkoutOf(join(ws, "os-ui", "client")), ws);
    assert.equal(checkoutOf(join(ws, "os-ui", "client", "out")), null, "never walks further up");
    assert.equal(checkoutOf(join(ws, "deep", "a", "b", "c")), null);
    assert.equal(checkoutOf(null), null, "a packaged app has no checkout");
  });

  test("--workspace argument forms", () => {
    assert.equal(workspaceArgument(["electron", ".", "--workspace", "/w"]), "/w");
    assert.equal(workspaceArgument(["app", "--workspace=/w x"]), "/w x");
    assert.equal(workspaceArgument(["app", "--workspace"]), null);
    assert.equal(workspaceArgument(["app"]), null);
  });

  test("canonical resolves symlinks, so traces recorded by os-harness match", () => {
    const ws = tempTree(WORKSPACE_FILES);
    const outer = tempTree();
    const link = join(outer, "link");
    symlinkSync(ws, link, process.platform === "win32" ? "junction" : "dir");
    assert.equal(canonical(link), ws);
    assert.equal(canonical(join(outer, "missing", "..", "x")), join(outer, "x"), "a missing path is still resolved");
  });
});

describe("initial workspace", () => {
  const ws = tempTree(WORKSPACE_FILES);
  const other = tempTree(WORKSPACE_FILES);
  const notWs = tempTree({ "readme.md": "" });
  const base = { argv: ["app"], env: {}, saved: null, appPath: tempTree(), cwd: "/" };

  test("argument, then environment, then settings, then the checkout", () => {
    assert.deepEqual(initialWorkspace({ ...base, argv: ["app", `--workspace=${ws}`], env: { OS_CLIENT_WORKSPACE: other }, saved: other }), {
      dir: ws,
      source: "argument",
      problem: null,
    });
    assert.equal(initialWorkspace({ ...base, env: { OS_CLIENT_WORKSPACE: other }, saved: ws }).dir, other);
    assert.equal(initialWorkspace({ ...base, saved: ws }).source, "settings");
    const checkoutApp = join(ws, "os-ui", "client");
    mkdirSync(checkoutApp, { recursive: true });
    assert.deepEqual(initialWorkspace({ ...base, appPath: checkoutApp }), { dir: ws, source: "checkout", problem: null });
    assert.deepEqual(initialWorkspace(base), { dir: null, source: null, problem: null });
    assert.deepEqual(initialWorkspace({ ...base, appPath: null }), { dir: null, source: null, problem: null });
  });

  test("a packaged app never adopts a folder above its install location", () => {
    // An AppImage mounts under /tmp; a planted /tmp/AGENTS.md (and friends) must not be opened.
    const planted = tempTree(WORKSPACE_FILES);
    const installed = join(planted, ".mount_SuperResearchOS", "resources", "app.asar");
    mkdirSync(installed, { recursive: true });
    assert.equal(initialWorkspace({ ...base, appPath: null }).dir, null);
    assert.equal(initialWorkspace({ ...base, appPath: installed }).dir, null, "even if the path were passed");
  });

  test("an explicit folder that is not a workspace is reported, not replaced", () => {
    const r = initialWorkspace({ ...base, env: { OS_CLIENT_WORKSPACE: notWs }, saved: ws });
    assert.equal(r.dir, null);
    assert.equal(r.source, "environment");
    assert.match(r.problem!, /not a Research OS folder/);
  });

  test("a relative argument resolves against the launch directory", () => {
    const r = initialWorkspace({ ...base, argv: ["app", "--workspace", "."], cwd: ws });
    assert.equal(r.dir, ws);
  });
});

describe("the routes that open a workspace, while New workspace makes one", () => {
  const ws = tempTree(WORKSPACE_FILES);
  /** The routes with a run going or not (`going` is read at each look), and what each dependency was asked. */
  function routes(options: { going: () => boolean; picked?: string | null; trust?: boolean }) {
    const calls: string[] = [];
    const deps: OpenRouteDeps = {
      going: options.going,
      pickFolder: async () => {
        calls.push("pick");
        return options.picked === undefined ? ws : options.picked;
      },
      trust: async (dir) => {
        calls.push(`trust ${dir}`);
        return options.trust ?? true;
      },
      switchTo: async (dir) => {
        calls.push(`open ${dir}`);
        return null;
      },
      log: (line) => calls.push(`log ${line}`),
    };
    return { calls, ...openRoutes(deps) };
  }

  test("during a run the picker (Open Workspace…, the bridge's chooseWorkspace) does not open, and answers canceled and busy, which pages show as nothing", async () => {
    const r = routes({ going: () => true });
    assert.deepEqual(await r.choose(), { ok: false, canceled: true, busy: true });
    assert.deepEqual(r.calls, ["log open workspace: refused while New workspace is making a workspace"]);
  });

  test("a run that begins while the picker or the trust question waits is looked for again: nothing opens", async () => {
    for (const after of [1, 2]) {
      let looks = 0;
      const r = routes({ going: () => ++looks > after });
      assert.deepEqual(await r.choose(), { ok: false, canceled: true, busy: true }, `a run begun after look ${after}`);
      assert.equal(r.calls.some((c) => c.startsWith("open ")), false, `look ${after}: nothing opened`);
    }
  });

  test("an Open Recent item and a second launch's folder open nothing during a run, and say nothing", async () => {
    const r = routes({ going: () => true });
    assert.equal(await r.open(ws, "open recent"), null);
    assert.equal(await r.open(ws, "second launch"), null);
    assert.deepEqual(r.calls, ["log open recent: refused while New workspace is making a workspace", "log second launch: refused while New workspace is making a workspace"]);
  });

  test("with no run going each route opens as before: the picker asks the trust question, and the others open the folder", async () => {
    const r = routes({ going: () => false });
    assert.deepEqual(await r.choose(), { ok: true, workspace: ws });
    assert.equal(await r.open(ws, "open recent"), null);
    assert.equal(await r.open(ws, "second launch"), null);
    assert.deepEqual(r.calls, ["pick", `trust ${ws}`, `open ${ws}`, `open ${ws}`, `open ${ws}`]);
    const cancelled = routes({ going: () => false, picked: null });
    assert.deepEqual(await cancelled.choose(), { ok: false, canceled: true });
    const distrusted = routes({ going: () => false, trust: false });
    assert.deepEqual(await distrusted.choose(), { ok: false, canceled: true });
    assert.equal(distrusted.calls.some((c) => c.startsWith("open ")), false);
  });
});
