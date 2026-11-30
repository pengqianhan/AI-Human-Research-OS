import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import type { SpawnSyncReturns } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, readFileSync, realpathSync, rmSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { describe, test } from "node:test";
import { processRunner, SHIM } from "../../frontend/server/process.ts";
import { runnerProbe } from "../src/main/python.ts";
import type { Probe } from "../src/main/python.ts";
import { BUNDLED_IDS } from "../../frontend/plugins/bundled.ts";
import { TRUNK_MOUNTS } from "../../frontend/server/api.ts";
import { BUNDLED_HANDLERS } from "../../frontend/server/pluginHandlers.ts";
import { loadPlugins } from "../../frontend/server/registry.ts";
import { context, fail, fakeRunner, ok } from "../../frontend/server/testkit.ts";
import type { Runner } from "../../frontend/server/types.ts";
import { desktopHandlers, findGit, GIT_RETRY_MS, rememberGit } from "../src/main/codeView.ts";
import { createHandler, pluginSites, workspaceRegistry } from "../src/main/protocol.ts";
import { tempTree } from "./helpers.ts";

const PLUGINS = join(import.meta.dirname, "..", "..", "frontend", "plugins");
const bundled = loadPlugins(PLUGINS, BUNDLED_IDS, "bundled", { trunk: TRUNK_MOUNTS, plugins: [] });
const sites = pluginSites(bundled.plugins);
const GIT = "/opt/fake/bin/git";

/** The client's handler for one workspace, as index.ts builds it: the desktop handlers, no skip. */
function client(workspace: string, run: Runner, log: (line: string) => void = () => {}, git: () => Promise<string | null> = async () => GIT) {
  const problems: string[] = [];
  const registry = workspaceRegistry(
    { ctx: context(workspace, { run }), trunk: TRUNK_MOUNTS, plugins: bundled.plugins, factories: desktopHandlers(BUNDLED_HANDLERS, { git, log }) },
    (p) => problems.push(p),
  );
  const handler = createHandler(() => ({ renderer: tempTree(), workspace, sites, registry, token: "t" }));
  return { handler, problems, registry };
}

/** A registered project P with a plain .git of its own. */
function project(): string {
  return tempTree({
    "projects-folder/P/PROJECT_MEMORY.md": "# P\n",
    "projects-folder/P/Code/a.txt": "a\n",
    "projects-folder/P/.git/HEAD": "ref: refs/heads/main\n",
    "projects-folder/P/.git/config": "[core]\n",
    "projects-folder/P/.git/objects/info/.keep": "",
    "projects-folder/P/.git/refs/heads/.keep": "",
  });
}

describe("the Code view's Git history in the desktop client", () => {
  test("mounted at /api/code-view/git on app://code-view only, without the token", async () => {
    const { handler, problems, registry } = client(project(), fakeRunner().run);
    assert.deepEqual(problems, []);
    assert.deepEqual(registry.byPlugin.get("code-view")!.map((m) => [m.prefix, m.token]), [["/api/code-view/git", false]]);
    assert.ok(!registry.app.some((m) => m.prefix.startsWith("/api/code-view")));
    // An unregistered project: the handler's own 404, which no git run precedes.
    const own = await handler(new Request("app://code-view/api/code-view/git/log?project=Nope"));
    assert.equal(own.status, 404);
    assert.deepEqual(await own.json(), { error: "no registered project Nope" });
    const app = await handler(new Request("app://superresearch-os/api/code-view/git/log?project=Nope"));
    assert.equal(app.status, 404);
    assert.deepEqual(await app.json(), { error: "no endpoint /api/code-view/git/log" });
    for (const url of ["app://paper-wiki/api/code-view/git/log?project=Nope", "app://code-view/api/paper-wiki/status"]) {
      const other = await handler(new Request(url));
      assert.equal(other.status, 404, url);
      assert.equal(await other.text(), "Not found", url);
    }
  });

  test("what Git prints on a failure goes to the client's log, never to the page", async () => {
    const lines: string[] = [];
    const { run, calls } = fakeRunner((call) => (call.command.includes("--version") ? ok("git version 2.55.0\n") : fail(128, "fatal: SECRET-STDERR in .git/config\n")));
    const { handler } = client(project(), run, (line) => lines.push(line));
    const res = await handler(new Request("app://code-view/api/code-view/git/log?project=P"));
    assert.equal(res.status, 500);
    const text = await res.text();
    assert.equal(JSON.parse(text).error, "git rev-parse HEAD failed (exit 128)");
    assert.ok(!text.includes("SECRET"), text);
    assert.equal(calls[0]!.command[0], GIT, "the git the client found runs");
    assert.equal(lines.length, 1, lines.join("\n"));
    assert.match(lines[0]!, /^code-view git \/log rev-parse HEAD: .*SECRET-STDERR/);
  });

  test("no git found: the page is told so, and nothing runs", async () => {
    const { run, calls } = fakeRunner();
    const { handler } = client(project(), run, () => {}, async () => null);
    const res = await handler(new Request("app://code-view/api/code-view/git/?project=P"));
    assert.deepEqual(await res.json(), { repo: null, problem: "git was not found; see Settings" });
    assert.deepEqual(calls, []);
  });
});

describe("findGit", () => {
  const env = { PATH: ["relative/bin", "/ws/node_modules/.bin", "/usr/bin", "/opt/homebrew/bin"].join(":") };
  const exists = (have: string[]) => (file: string) => have.includes(file);
  const tools = (code: number, stdout = "") => async () => ({ code, output: stdout, stdout });
  /** These paths are made up, so nothing is resolved on the machine running the tests (which has no /opt/homebrew, or no /usr/bin). */
  const real = (file: string) => file;
  /** The shim, injected: /usr/bin/git and /usr/bin/python3 are the one file, and so is a link to either. */
  const shims = (...files: string[]) => (file: string) => ["/usr/bin/git", "/usr/bin/python3", ...files].includes(file);

  test("the first git in an absolute PATH entry, as the handler would find it", async () => {
    const found = await findGit({ env, dir: "/elsewhere", probe: tools(0), platform: "linux", real, exists: exists(["relative/bin/git", "/usr/bin/git", "/opt/homebrew/bin/git"]) });
    assert.equal(found, "/usr/bin/git");
  });

  test("on a Mac without the Command Line Tools, /usr/bin/git is their stub and never runs", async () => {
    const asked: string[][] = [];
    const probe = async (command: string[]) => {
      asked.push(command);
      return { code: 2, output: "xcode-select: error: no developer tools were found", stdout: "" };
    };
    assert.equal(await findGit({ env, dir: "/elsewhere", probe, platform: "darwin", real, exists: exists(["/usr/bin/git"]), isShim: shims() }), null);
    assert.deepEqual(asked, [["/usr/bin/xcode-select", "-p"]], "only xcode-select is asked, not the stub");
    assert.equal(await findGit({ env, dir: "/elsewhere", probe: tools(2), platform: "darwin", real, exists: exists(["/opt/homebrew/bin/git"]), isShim: shims() }), "/opt/homebrew/bin/git");
  });

  test("on macOS the shim is never the git: the developer folder's runs in its place, only as the rule says", async () => {
    // Each refused answer names a git `have` holds, so the rule's own check refuses it, not a missing file:
    // a relative one (realpath would resolve it from the working folder), one past a CR or a NUL, and /Hard's,
    // a hard link to the shim (the same file by device and inode, under another path).
    const have = exists(["/usr/bin/git", "/Dev/usr/bin/git", "/ws/Dev/usr/bin/git", "/Linked/usr/bin/git", "/opt/link/git", "Dev/usr/bin/git", "/Dev\r/usr/bin/git", "/Dev\0/usr/bin/git", "/Hard/usr/bin/git"]);
    const links: Record<string, string> = { "/Linked/usr/bin/git": "/usr/bin/git", "/opt/link/git": "/usr/bin/python3" };
    const resolve = (file: string) => (file === "/Missing/usr/bin/git" ? null : (links[file] ?? file));
    const asked: { command: string[]; env: NodeJS.ProcessEnv | undefined }[] = [];
    const pick = (answer: { code: number; output: string; stdout: string }, path = "/usr/bin") =>
      findGit({
        env: { PATH: path },
        dir: "/ws",
        platform: "darwin",
        real: resolve,
        exists: have,
        isShim: shims("/opt/link/git", "/Hard/usr/bin/git"),
        probe: async (command, options) => {
          asked.push({ command, env: options?.env?.({ PATH: "/usr/bin", DEVELOPER_DIR: "/x", SDKROOT: "/x", xcrun_db: "/x", XCRUN_VERBOSE: "1", DYLD_INSERT_LIBRARIES: "/x", LD_PRELOAD: "/x", HOME: "/h" }) });
          return answer;
        },
      });
    const ok = (stdout: string, stderr = "") => ({ code: 0, output: stdout + stderr, stdout });
    assert.equal(await pick(ok("/Dev\n")), "/Dev/usr/bin/git");
    assert.deepEqual(asked[0], { command: ["/usr/bin/xcode-select", "-p"], env: { PATH: "/usr/bin", HOME: "/h" } }, "the probe gets no variable that picks the program");
    assert.equal(await pick(ok("/Dev/\n")), "/Dev/usr/bin/git");
    assert.equal(await pick(ok("/Dev\n", "xcode-select: note: a warning on stderr\n")), "/Dev/usr/bin/git", "stderr beside a good stdout is not read");
    assert.equal(await pick(ok("/Dev\n"), "/opt/link"), "/Dev/usr/bin/git", "a git that is the same file as /usr/bin/python3 is the shim");
    const refused: Record<string, { code: number; output: string; stdout: string }> = {
      "no answer": { code: -1, output: "spawn ENOENT", stdout: "" },
      "a non-zero exit": { code: 1, output: "/Dev\n", stdout: "/Dev\n" },
      "an empty answer": ok(""),
      "a relative path": ok("Dev\n"),
      "two lines": ok("/Dev\n/Other\n"),
      "a carriage return": ok("/Dev\r\n"),
      "a NUL": ok("/Dev\0\n"),
      "no git there": ok("/NoGit\n"),
      "a git that does not resolve": ok("/Missing\n"),
      "a git inside the workspace": ok("/ws/Dev\n"),
      "the shim again": ok("/\n"),
      "a link to the shim": ok("/Linked\n"),
      "a hard link to the shim": ok("/Hard\n"),
    };
    for (const [name, answer] of Object.entries(refused)) assert.equal(await pick(answer), null, name);
  });

  test("Linux and Windows find Git as before, and never ask xcode-select", async () => {
    const asked: string[][] = [];
    const probe = async (command: string[]) => {
      asked.push(command);
      return { code: 0, output: "", stdout: "" };
    };
    assert.equal(await findGit({ env: { PATH: "/usr/bin:/opt/bin" }, dir: "/ws", probe, platform: "linux", real, exists: exists(["/usr/bin/git"]) }), "/usr/bin/git");
    const windows = await findGit({ env: { Path: "C:\\Git\\cmd;C:\\Git\\bin" }, dir: "C:\\ws", probe, platform: "win32", real, exists: exists(["C:\\Git\\cmd\\git.cmd", "C:\\Git\\bin\\git.exe"]) });
    assert.equal(windows, "C:\\Git\\bin\\git.exe");
    assert.deepEqual(asked, []);
  });

  test("on this Mac, the git found with /usr/bin first is not the shim (the rule itself, in process)", { skip: macShimSkip() }, async () => {
    const env = { PATH: "/usr/bin:/bin" };
    const git = await findGit({ env, probe: realProbe(env) });
    assert.notEqual(git, null, "no developer folder with a git");
    assert.equal(sameFile(git!, SHIM), false, `${git} is the shim`);
    assert.notEqual(realpathSync(git!), SHIM);
  });

  test("a poisoned xcrun cache does not choose the Code view's git (the review's reproduction)", { skip: macShimSkip() }, async (t) => {
    const root = tempTree();
    const cache = join(root, "xcrun_db");
    const marker = join(root, "marker");
    const planted = join(root, "planted.sh");
    writeFileSync(planted, `#!/bin/sh\necho "$*" >> "${marker}"\nexit 1\n`);
    chmodSync(planted, 0o755);
    // The shim itself runs only here, as the control, and only with xcrun_db naming the scratch cache.
    const shimEnv = { PATH: "/usr/bin:/bin", HOME: root, xcrun_db: cache };
    spawnSync(SHIM, ["--version"], { env: shimEnv });
    if (!existsSync(cache) || !poisonXcrunCache(cache, planted)) return t.skip("the shim made no cache in the format this test rewrites");
    spawnSync(SHIM, ["--version"], { env: shimEnv });
    if (!existsSync(marker)) return t.skip("the control did not run the program a poisoned xcrun cache names");
    rmSync(marker);
    const env = { PATH: "/usr/bin:/bin", HOME: root, xcrun_db: cache };
    const workspace = tempTree({ "projects-folder/P/PROJECT_MEMORY.md": "# P\n", "projects-folder/P/Code/a.txt": "a\n" });
    const git = await findGit({ env, dir: workspace, probe: realProbe(env) });
    assert.ok(git !== null, "no git found with /usr/bin first");
    // The end-to-end check that can fail: the git found, run with the poisoned scratch cache in xcrun_db (safe
    // whatever it is, the cache being scratch). Were it the shim, the planted program would run.
    spawnSync(git, ["--version"], { env: shimEnv });
    assert.equal(existsSync(marker), false, "the git found runs what the poisoned cache names: it is the shim");
    // The pin and the fail-safe: nothing below runs unless the git found is not the shim, compared by device and
    // inode here, not through isMacShim, so it holds with the code under test broken. Below, the handler runs Git
    // with gitEnv, which drops xcrun_db: a shim there would read the per-user cache, so the last check cannot
    // fail on its own and is the reproduction's shape only; this assertion and the one above are what fail.
    assert.ok(!sameFile(git, SHIM), `the git found is the shim: ${git}`);
    const found: string = git;
    const project = join(workspace, "projects-folder", "P");
    const hermetic = { PATH: "/usr/bin:/bin", HOME: root, xcrun_db: cache, GIT_CONFIG_NOSYSTEM: "1", GIT_CONFIG_GLOBAL: "/dev/null" };
    const steps: string[][] = [["init", "-q", "--template=", "-b", "main", "."], ["add", "-A"], ["-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-qm", "one"]];
    for (const step of steps) {
      const made: SpawnSyncReturns<string> = spawnSync(found, step, { cwd: project, env: hermetic, encoding: "utf8" });
      assert.equal(made.status, 0, made.stderr);
    }
    const { handler } = client(workspace, processRunner(env), () => {}, async () => found);
    const res = await handler(new Request("app://code-view/api/code-view/git/log?project=P"));
    assert.equal(res.status, 200, await res.clone().text());
    assert.equal(existsSync(marker), false, "the planted program ran (not proof by itself: gitEnv drops xcrun_db)");
  });
});

/** Skips off macOS, and where /usr/bin/git is not there to be the shim. */
function macShimSkip(): string | false {
  if (process.platform !== "darwin") return "only macOS has the /usr/bin/git shim";
  return existsSync(SHIM) ? false : "no /usr/bin/git on this Mac";
}

/** The probe index.ts makes, over a real runner. */
function realProbe(env: NodeJS.ProcessEnv): Probe {
  return runnerProbe(processRunner(env), process.cwd());
}

/** Whether two paths are one file, by device and inode (the test's own check, apart from isMacShim). */
function sameFile(a: string, b: string): boolean {
  const [x, y] = [statSync(a), statSync(b)];
  return x.dev === y.dev && x.ino === y.ino;
}

/**
 * Rewrites every `git|...` entry of a scratch xcrun cache to name `program` (the review's poison.py method, as
 * the harness's and the skill's tests port it): b"XR1L", a 4-byte version and an 8-byte string-table size
 * (little-endian), 16-byte (key offset, value offset) pairs, then the NUL-ended strings. False when the file
 * does not parse so, or names no git entry.
 */
function poisonXcrunCache(path: string, program: string): boolean {
  const data = readFileSync(path);
  if (data.length < 16 || data.subarray(0, 4).toString("latin1") !== "XR1L") return false;
  const version = data.readUInt32LE(4);
  const size = Number(data.readBigUInt64LE(8));
  if (size > data.length - 16 || (data.length - 16 - size) % 16 !== 0) return false;
  const strings = data.subarray(data.length - size);
  const at = (offset: number) => {
    const end = strings.indexOf(0, offset);
    if (offset >= strings.length || end < 0) throw new Error(`bad offset ${offset}`);
    return strings.subarray(offset, end);
  };
  let entries: [Buffer, Buffer][];
  try {
    entries = Array.from({ length: (data.length - 16 - size) / 16 }, (_, i) => [at(Number(data.readBigUInt64LE(16 + 16 * i))), at(Number(data.readBigUInt64LE(24 + 16 * i)))]);
  } catch {
    return false;
  }
  if (!entries.some(([key]) => key.toString("latin1").startsWith("git|"))) return false;
  const blobs: Buffer[] = [];
  const pairs = Buffer.alloc(16 * entries.length);
  let offset = 0;
  entries.forEach(([key, value], i) => {
    const next = key.toString("latin1").startsWith("git|") ? Buffer.from(program) : value;
    pairs.writeBigUInt64LE(BigInt(offset), 16 * i);
    pairs.writeBigUInt64LE(BigInt(offset + key.length + 1), 16 * i + 8);
    blobs.push(key, Buffer.from([0]), next, Buffer.from([0]));
    offset += key.length + 1 + next.length + 1;
  });
  const header = Buffer.alloc(16);
  header.write("XR1L", 0, "latin1");
  header.writeUInt32LE(version, 4);
  header.writeBigUInt64LE(BigInt(offset), 8);
  writeFileSync(path, Buffer.concat([header, pairs, ...blobs]));
  return true;
}

describe("findGit, as before", () => {
  const env = { PATH: ["relative/bin", "/ws/node_modules/.bin", "/usr/bin", "/opt/homebrew/bin"].join(":") };
  const exists = (have: string[]) => (file: string) => have.includes(file);
  const tools = (code: number) => async () => ({ code, output: "", stdout: "" });
  const real = (file: string) => file;

  test("a git in a PATH entry inside the workspace is passed over for the next one", { skip: process.platform === "win32" ? "POSIX file modes" : false }, async () => {
    const root = tempTree({ "ws/bin/git": "#!/bin/sh\n", "other/bin/git": "#!/bin/sh\n" });
    for (const dir of ["ws", "other"]) chmodSync(join(root, dir, "bin", "git"), 0o755);
    const env = { PATH: `${join(root, "ws", "bin")}:${join(root, "other", "bin")}` };
    assert.equal(await findGit({ env, dir: join(root, "ws"), probe: tools(0) }), join(root, "other", "bin", "git"));
    assert.equal(await findGit({ env, dir: join(root, "elsewhere"), probe: tools(0) }), join(root, "ws", "bin", "git"), "outside the workspace it is the first");
  });

  test("a git reached through a link from outside, whose real path lies in the workspace, is passed over too", { skip: process.platform === "win32" ? "POSIX links and file modes" : false }, async () => {
    const root = tempTree({ "ws/bin/git": "#!/bin/sh\n", "other/bin/git": "#!/bin/sh\n" });
    for (const dir of ["ws", "other"]) chmodSync(join(root, dir, "bin", "git"), 0o755);
    mkdirSync(join(root, "outside"));
    symlinkSync(join(root, "ws", "bin"), join(root, "outside", "bin"));
    const env = { PATH: `${join(root, "outside", "bin")}:${join(root, "other", "bin")}` };
    // No `real` given: findGit resolves links itself.
    assert.equal(await findGit({ env, dir: join(root, "ws"), probe: tools(0) }), join(root, "other", "bin", "git"));
  });

  test("none on PATH", async () => {
    assert.equal(await findGit({ env, dir: "/elsewhere", probe: tools(0), platform: "linux", real, exists: exists([]) }), null);
  });
});

describe("rememberGit", () => {
  test("a git found is kept; none found is asked again after GIT_RETRY_MS", async () => {
    let clock = 0;
    const answers = [null, null, "/usr/bin/git", "/other/git"];
    let asked = 0;
    const git = rememberGit(async () => answers[asked++] ?? null, () => clock);
    assert.equal(await git(), null);
    clock += GIT_RETRY_MS - 1;
    assert.equal(await git(), null);
    assert.equal(asked, 1, "not asked again within the interval");
    clock += 1;
    assert.equal(await git(), null);
    clock += GIT_RETRY_MS;
    assert.equal(await git(), "/usr/bin/git");
    clock += 10 * GIT_RETRY_MS;
    assert.equal(await git(), "/usr/bin/git");
    assert.equal(asked, 3);
  });

  test("requests at once share one lookup; a lookup that throws counts as none found", async () => {
    let asked = 0;
    const git = rememberGit(async () => {
      asked++;
      throw new Error("boom");
    });
    assert.deepEqual(await Promise.all([git(), git(), git()]), [null, null, null]);
    assert.equal(asked, 1);
  });
});
