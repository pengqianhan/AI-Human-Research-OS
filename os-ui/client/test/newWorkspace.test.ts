import assert from "node:assert/strict";
import type { ChildProcess, SpawnOptions } from "node:child_process";
import { EventEmitter } from "node:events";
import { existsSync, lstatSync, mkdirSync, readdirSync, readFileSync, symlinkSync, writeFileSync } from "node:fs";
import { delimiter, dirname, join, resolve } from "node:path";
import { PassThrough } from "node:stream";
import { describe, test } from "node:test";
import { fileURLToPath } from "node:url";
import { processRunner } from "../../frontend/server/process.ts";
import type { CreateFailure, CreateOutcome, CreateProgress } from "../../frontend/src/lib/desktop.ts";
import { assemble, readManifest } from "../scripts/workspace-template.ts";
import { findGit } from "../src/main/codeView.ts";
import {
  CLOSE_WAIT_MS,
  EventReader,
  EXAMPLE_NAME,
  LINE_CAP,
  NewWorkspace,
  QUIT_WAIT_MS,
  START_PREFIX,
  STDOUT_CAP,
  TERM_WAIT_MS,
  lookAtFolder,
  readTemplate,
  templateFolder,
} from "../src/main/newWorkspace.ts";
import type { NewWorkspaceDeps } from "../src/main/newWorkspace.ts";
import { runnerProbe } from "../src/main/python.ts";
import { MARKERS } from "../src/main/workspace.ts";
import { tempTree, WORKSPACE_FILES } from "./helpers.ts";

const REPO = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");
const flush = () => new Promise<void>((done) => setImmediate(done));

/** A child process the test drives: it says events, writes stderr, and exits when told. */
class FakeChild extends EventEmitter {
  stdout = new PassThrough();
  stderr = new PassThrough();
  signals: string[] = [];
  pid = 4242;
  kill(signal?: NodeJS.Signals | number): boolean {
    this.signals.push(String(signal));
    return true;
  }
  say(...events: Record<string, unknown>[]): void {
    for (const event of events) this.stdout.write(`${JSON.stringify(event)}\n`);
  }
  private ended = false;
  /** Ends a child no test ends (see harness); cleared when the test ends it. */
  safety: NodeJS.Timeout | null = null;
  async end(code: number | null): Promise<void> {
    if (this.ended) return;
    this.ended = true;
    if (this.safety !== null) clearTimeout(this.safety);
    await flush();
    this.stdout.end();
    this.stderr.end();
    await flush();
    this.emit("exit", code, null);
    this.emit("close", code, null);
  }
}

/** Timers the test moves by hand. */
function fakeTimers() {
  let now = 0;
  let next = 1;
  const queue: { at: number; id: number; fn: () => void }[] = [];
  return {
    setTimeout: (fn: () => void, ms: number) => {
      const id = next++;
      queue.push({ at: now + ms, id, fn });
      return id;
    },
    clearTimeout: (id: unknown) => {
      const i = queue.findIndex((t) => t.id === id);
      if (i >= 0) queue.splice(i, 1);
    },
    async advance(ms: number) {
      const until = now + ms;
      for (;;) {
        queue.sort((a, b) => a.at - b.at);
        const due = queue[0];
        if (due === undefined || due.at > until) break;
        queue.shift();
        now = due.at;
        due.fn();
        await flush();
      }
      now = until;
      await flush();
    },
  };
}

interface Harness {
  nw: NewWorkspace;
  spawned: { command: string; args: string[]; options: SpawnOptions; child: FakeChild }[];
  opened: string[];
  logs: string[];
  progress: CreateProgress[];
  target: string;
  root: string;
  userData: string;
}

/** A NewWorkspace with a template, a folder chosen, uv and Git found, and a fake child for each spawn. */
async function harness(overrides: Partial<NewWorkspaceDeps> = {}, options: { pin?: string; target?: string; choose?: boolean } = {}): Promise<Harness> {
  const root = tempTree({
    "template/os-ui/workspace-template/new_workspace.py": "# the command\n",
    "template/.python-version": `${options.pin ?? "3.12"}\n`,
  });
  const target = options.target ?? join(root, "made", "workspace");
  mkdirSync(join(root, "made"), { recursive: true });
  const h: Harness = { nw: null as unknown as NewWorkspace, spawned: [], opened: [], logs: [], progress: [], target, root, userData: join(root, "userData") };
  h.nw = new NewWorkspace({
    platform: "linux",
    template: join(root, "template"),
    userData: h.userData,
    env: () => ({ PATH: "/fake/bin", VIRTUAL_ENV: "/venv", conda_prefix: "/conda", UV_PYTHON_INSTALL_DIR: "/uvpy" }),
    chooseFolder: async () => target,
    open: async (dir) => {
      h.opened.push(dir);
      return null;
    },
    log: (line) => h.logs.push(line),
    exists: (file) => file === "/fake/bin/uv",
    findGit: async () => "/fake/bin/git",
    gitVersion: async () => "git version 2.47.1",
    probe: () => async () => ({ code: 127, output: "not found", stdout: "" }),
    spawn: ((command: string, args: readonly string[], spawnOptions: SpawnOptions) => {
      const child = new FakeChild();
      h.spawned.push({ command, args: [...args], options: spawnOptions, child });
      // A child no test ends (a guard removed, so something starts that should not) ends by itself, so that the
      // test fails on its assertion rather than being cancelled with its promise pending.
      child.safety = setTimeout(() => void child.end(1), 10_000);
      return child as unknown as ChildProcess;
    }) as NewWorkspaceDeps["spawn"],
    ...overrides,
  });
  if (options.choose !== false) await h.nw.choose();
  return h;
}

/** Starts Create and waits until its program is spawned. */
async function started(h: Harness, example = false): Promise<{ outcome: Promise<CreateOutcome>; child: FakeChild }> {
  const outcome = h.nw.create({ example }, (p) => h.progress.push(p));
  for (let i = 0; i < 200 && h.spawned.length === 0; i++) await flush();
  assert.equal(h.spawned.length, 1, `spawned; log: ${h.logs.join(" | ")}`);
  return { outcome, child: h.spawned[0]!.child };
}

const failed = (outcome: CreateOutcome): CreateFailure => {
  assert.equal(outcome.ok, false, JSON.stringify(outcome));
  return outcome as CreateFailure;
};

describe("New workspace: where the template is", () => {
  test("packaged, beside app.asar in the resources; in a development run, beside main.cjs in out/", () => {
    assert.equal(templateFolder(true, join("/app", "Resources"), join("/app", "Resources", "app.asar", "out")), join("/app", "Resources", "workspace-template"));
    assert.equal(templateFolder(false, "/electron/resources", join("/repo", "os-ui", "client", "out")), join("/repo", "os-ui", "client", "out", "workspace-template"));
  });

  test("the example the box adds is the manifest's", () => {
    const manifest = JSON.parse(readFileSync(join(REPO, "os-ui/workspace-template/manifest.json"), "utf8")) as { example: { name: string } };
    assert.equal(EXAMPLE_NAME, manifest.example.name);
  });
});

describe("New workspace: refused before anything starts", () => {
  test("a pin that is not a version, a missing script, or a script behind a link is no-template, and nothing starts", async () => {
    for (const pin of ["/usr/bin/python3", "3.12; rm", "cpython-3.12", ""]) {
      const h = await harness({}, { pin });
      assert.equal(failed(await h.nw.create({ example: false }, () => {})).reason, "no-template", pin);
      assert.equal(h.spawned.length, 0);
    }
    const root = tempTree({ "real/new_workspace.py": "", "t/.python-version": "3.12\n" });
    mkdirSync(join(root, "t", "os-ui"));
    symlinkSync(join(root, "real"), join(root, "t", "os-ui", "workspace-template"));
    assert.equal(readTemplate(join(root, "t")), null, "a folder on the way is a link");
    assert.deepEqual(readTemplate(join(root, "nothing")), null);
  });

  test("Create takes { example: boolean } alone: a path, another key, or another type is refused, and nothing starts", async () => {
    const h = await harness();
    for (const request of [{ example: true, folder: "/elsewhere" }, { example: "yes" }, { folder: "/elsewhere" }, ["example"], null, "x", Object.create({ example: true })]) {
      await assert.rejects(h.nw.create(request, () => {}), /example: boolean/, JSON.stringify(request));
    }
    assert.equal(h.spawned.length, 0);
  });

  test("with no folder from the chooser Create starts nothing; a cancelled or relative answer is no choice", async () => {
    const none = await harness({}, { choose: false });
    assert.equal(failed(await none.nw.create({ example: false }, () => {})).reason, "no-folder");
    for (const answer of [null, "", "relative/path"]) {
      const h = await harness({ chooseFolder: async () => answer }, { choose: false });
      assert.deepEqual(await h.nw.choose(), { canceled: true }, String(answer));
      assert.equal(failed(await h.nw.create({ example: false }, () => {})).reason, "no-folder");
      assert.equal(h.spawned.length, 0);
    }
  });

  test("one run at a time: a second Create while one runs is busy and starts nothing", async () => {
    const h = await harness();
    const { outcome, child } = await started(h);
    assert.equal(failed(await h.nw.create({ example: false }, () => {})).reason, "busy");
    assert.equal(h.spawned.length, 1);
    child.say({ event: "failed", reason: "interrupted" });
    await child.end(1);
    await outcome;
  });

  test("no Git, or Git below 2.45, is refused before anything starts; 2.45 itself starts", async () => {
    const none = await harness({ findGit: async () => null });
    assert.equal(failed(await none.nw.create({ example: false }, () => {})).reason, "no-git");
    const old = await harness({ gitVersion: async () => "git version 2.44.2" });
    const refusal = failed(await old.nw.create({ example: false }, () => {}));
    assert.equal(refusal.reason, "git-too-old");
    assert.equal(refusal.gitVersion, "2.44.2");
    assert.equal(refusal.started, false);
    assert.equal(none.spawned.length + old.spawned.length, 0);
    const floor = await harness({ gitVersion: async () => "git version 2.45.0" });
    const { outcome, child } = await started(floor);
    await child.end(1);
    await outcome;
  });

  test("without uv: a system Python of 3.12 or later runs it with -I -B; 3.11 is refused and nothing starts", async () => {
    const probeFor = (version: string) => () => async (command: string[]) =>
      command.join(" ") === "/fake/bin/python3 --version" ? { code: 0, output: `Python ${version}`, stdout: `Python ${version}` } : { code: 127, output: "", stdout: "" };
    const old = await harness({ exists: (file) => file === "/fake/bin/python3", probe: probeFor("3.11.9") });
    assert.equal(failed(await old.nw.create({ example: false }, () => {})).reason, "no-python");
    assert.equal(old.spawned.length, 0);
    const recent = await harness({ exists: (file) => file === "/fake/bin/python3", probe: probeFor("3.12.1") });
    const { outcome, child } = await started(recent);
    assert.equal(recent.spawned[0]!.command, "/fake/bin/python3");
    assert.deepEqual(recent.spawned[0]!.args.slice(0, 2), ["-I", "-B"]);
    await child.end(1);
    await outcome;
  });

  test("the folder as it is now: the command's own refusals and no more; a new or an empty folder starts", async () => {
    const cases: [string, (dir: string) => void, string][] = [
      ["not empty (a hidden file)", (dir) => { mkdirSync(dir); writeFileSync(join(dir, ".hidden"), ""); }, "not-empty"],
      ["a file", (dir) => writeFileSync(dir, ""), "not-a-folder"],
      ["a link to an empty folder", (dir) => { mkdirSync(`${dir}-real`); symlinkSync(`${dir}-real`, dir); }, "not-a-folder"],
    ];
    for (const [what, make, reason] of cases) {
      const h = await harness();
      make(h.target);
      assert.equal(failed(await h.nw.create({ example: false }, () => {})).reason, reason, what);
      assert.equal(h.spawned.length, 0, what);
    }
    const orphan = await harness({}, { target: join(tempTree(), "gone", "workspace") });
    assert.equal(failed(await orphan.nw.create({ example: false }, () => {})).reason, "no-parent");
    assert.equal(orphan.spawned.length, 0);
    for (const make of [(_dir: string) => {}, (dir: string) => mkdirSync(dir)]) {
      const h = await harness();
      make(h.target);
      const { outcome, child } = await started(h);
      await child.end(1);
      await outcome;
    }
  });

  test("a run still in its checks when the app quits starts nothing", async () => {
    let release!: () => void;
    const gate = new Promise<void>((done) => (release = done));
    const h = await harness({ gitVersion: async () => { await gate; return "git version 2.47.1"; } });
    const outcome = h.nw.create({ example: false }, () => {});
    await flush();
    const stopping = h.nw.stop();
    release();
    assert.equal(failed(await outcome).reason, "stopped");
    await stopping;
    assert.equal(h.spawned.length, 0);
  });
});

describe("New workspace: the command line and its environment", () => {
  test("uv with the template's pin, --no-config, and -I -B; the script, the chosen folder, the example, --json", async () => {
    const h = await harness();
    const { outcome, child } = await started(h, true);
    const run = h.spawned[0]!;
    assert.equal(run.command, "/fake/bin/uv");
    assert.deepEqual(run.args, [
      "run", "--no-project", "--no-config", "--python", "3.12", "--", "python", "-I", "-B",
      join(h.root, "template", "os-ui", "workspace-template", "new_workspace.py"), h.target, "--example", "nanochat_cpu", "--json",
    ]);
    await child.end(1);
    await outcome;
  });

  test("its environment has no VIRTUAL_ENV or CONDA_PREFIX, in any case, and keeps uv's own", async () => {
    const h = await harness();
    const { outcome, child } = await started(h);
    const env = h.spawned[0]!.options.env!;
    assert.equal(env.VIRTUAL_ENV, undefined);
    assert.equal(env.conda_prefix, undefined);
    assert.equal(env.UV_PYTHON_INSTALL_DIR, "/uvpy");
    assert.equal(env.PATH, "/fake/bin");
    await child.end(1);
    await outcome;
  });

  test("it starts in a new empty folder under userData, removed when the run ends", async () => {
    const h = await harness();
    const { outcome, child } = await started(h);
    const cwd = String(h.spawned[0]!.options.cwd);
    assert.equal(dirname(cwd), h.userData);
    assert.ok(cwd.slice(h.userData.length + 1).startsWith(START_PREFIX), cwd);
    assert.deepEqual(readdirSync(cwd), []);
    await child.end(1);
    await outcome;
    assert.equal(existsSync(cwd), false);
  });
});

describe("New workspace: what the command says", () => {
  test("steps and notes arrive as progress; a done with status 0 naming the chosen folder opens it", async () => {
    const h = await harness();
    const { outcome, child } = await started(h, true);
    child.say(
      { event: "step", step: "read-manifest" },
      { event: "step", step: "check-target" },
      { event: "note", code: "inside-git-repository", path: "/somewhere" },
      { event: "step", step: "move-into-place" },
    );
    mkdirSync(h.target);
    child.say({ event: "done", target: h.target, linked: [".claude/skills/a"], copied: [], notes: [], example: { name: "nanochat_cpu", commit: "d38c", from: "bundle" } });
    await child.end(0);
    const result = await outcome;
    assert.deepEqual(result, { ok: true, workspace: h.target, example: { name: "nanochat_cpu", commit: "d38c" } });
    assert.deepEqual(h.opened, [h.target]);
    assert.deepEqual(h.progress, [
      { kind: "started" },
      { kind: "step", step: "read-manifest" },
      { kind: "step", step: "check-target" },
      { kind: "note", code: "inside-git-repository", path: "/somewhere" },
      { kind: "step", step: "move-into-place" },
      { kind: "opening" },
    ]);
  });

  test("a done whose exit status is not 0 opens nothing: unconfirmed, with the folder it names", async () => {
    const h = await harness();
    const { outcome, child } = await started(h);
    mkdirSync(h.target);
    child.say({ event: "done", target: h.target, linked: [], copied: [], notes: [] });
    await child.end(1);
    const result = failed(await outcome);
    assert.equal(result.reason, "unconfirmed");
    assert.equal(result.made, h.target);
    assert.deepEqual(h.opened, []);
  });

  test("a done naming another folder opens nothing: only the chosen folder skips the trust question", async () => {
    const h = await harness();
    const { outcome, child } = await started(h);
    mkdirSync(h.target);
    const elsewhere = join(h.root, "elsewhere");
    mkdirSync(elsewhere);
    child.say({ event: "done", target: elsewhere, linked: [], copied: [], notes: [] });
    await child.end(0);
    const result = failed(await outcome);
    assert.equal(result.reason, "unexpected-target");
    assert.equal(result.made, elsewhere);
    assert.deepEqual(h.opened, []);
  });

  test("a made workspace that does not open is not-opened, with the opener's problem", async () => {
    const h = await harness({ open: async () => "x is not a Research OS folder: missing AGENTS.md." });
    const { outcome, child } = await started(h);
    mkdirSync(h.target);
    child.say({ event: "done", target: h.target, linked: [], copied: [], notes: [] });
    await child.end(0);
    const result = failed(await outcome);
    assert.equal(result.reason, "not-opened");
    assert.equal(result.problem, "x is not a Research OS folder: missing AGENTS.md.");
  });

  test("a failed event is the outcome: cannot-write at git-init, with the OS's reason and the folder left", async () => {
    const h = await harness();
    const { outcome, child } = await started(h);
    child.say({ event: "step", step: "git-init" }, { event: "failed", reason: "cannot-write", os_reason: "Read-only file system", errno: "EROFS", left: "/p/.new-workspace-0a1b" });
    child.stderr.write("new_workspace: the build folder could not be removed: /p/.new-workspace-0a1b\n");
    await child.end(1);
    const result = failed(await outcome);
    assert.deepEqual(
      { reason: result.reason, step: result.step, started: result.started, fields: result.fields, left: result.left },
      { reason: "cannot-write", step: "git-init", started: true, fields: { os_reason: "Read-only file system", errno: "EROFS" }, left: "/p/.new-workspace-0a1b" },
    );
    assert.ok(h.logs.some((line) => line.includes("stderr: new_workspace: the build folder could not be removed")), "stderr goes to the log");
    assert.deepEqual(h.opened, []);
  });

  test("no terminal event is did-not-start; a program that cannot be started is did-not-start and not started", async () => {
    const h = await harness();
    const { outcome, child } = await started(h);
    child.stdout.write("not an event\n");
    await child.end(2);
    const result = failed(await outcome);
    assert.equal(result.reason, "did-not-start");
    assert.equal(result.started, true);
    const broken = await harness();
    const second = await started(broken);
    second.child.emit("error", new Error("spawn /fake/bin/uv ENOENT"));
    const refused = failed(await second.outcome);
    assert.equal(refused.reason, "did-not-start");
    assert.equal(refused.started, false);
    await second.child.end(null); // nothing listens any more; this only clears the fake's own timer
  });

  test("an event line past its cap is skipped and the next one read; stdout past its cap stops the command", async () => {
    const reader = new EventReader();
    const long = `{"event":"step","step":"${"x".repeat(LINE_CAP + 10)}"}`;
    const events = [...reader.push(long.slice(0, LINE_CAP / 2)), ...reader.push(`${long.slice(LINE_CAP / 2)}\n{"event":"step","step":"read-manifest"}\n`)];
    assert.deepEqual(events, [{ event: "step", step: "read-manifest" }]);
    assert.deepEqual(new EventReader().push('[1]\n"s"\n{"step":"x"}\n{"event":1}\n'), [], "only objects with a string event");
    const unended = new EventReader();
    unended.push("y".repeat(LINE_CAP + 10));
    assert.ok(unended.buffered <= LINE_CAP, `a line with no end holds no more than its cap: ${unended.buffered}`);
    assert.deepEqual(unended.push(`${"y".repeat(10)}\n{"event":"step","step":"read-manifest"}\n`), [{ event: "step", step: "read-manifest" }]);
    const h = await harness();
    const { outcome, child } = await started(h);
    child.stdout.write("x".repeat(STDOUT_CAP + 1));
    await flush();
    assert.deepEqual(child.signals, ["SIGTERM"]);
    await child.end(null);
    assert.equal(failed(await outcome).reason, "output-too-long");
  });
});

describe("New workspace: quitting during a run", () => {
  test("waits 30 s for it, then SIGTERM, then SIGKILL no sooner than 12 s later", async () => {
    const timers = fakeTimers();
    const h = await harness({ timers });
    const { outcome, child } = await started(h);
    const stopping = h.nw.stop();
    await timers.advance(QUIT_WAIT_MS - 1);
    assert.deepEqual(child.signals, [], "nothing before 30 s");
    await timers.advance(1);
    assert.deepEqual(child.signals, ["SIGTERM"]);
    await timers.advance(TERM_WAIT_MS - 1);
    assert.deepEqual(child.signals, ["SIGTERM"], "no SIGKILL before 12 s more");
    await timers.advance(1);
    assert.deepEqual(child.signals, ["SIGTERM", "SIGKILL"]);
    await child.end(null);
    await timers.advance(CLOSE_WAIT_MS);
    await stopping;
    const result = failed(await outcome);
    assert.equal(result.reason, "stopped");
    assert.equal(result.buildFolderMayRemain, true, "a kill leaves the build folder");
  });

  test("a run that ends within the wait gets no signal, and its own outcome stands", async () => {
    const timers = fakeTimers();
    const h = await harness({ timers });
    const { outcome, child } = await started(h);
    const stopping = h.nw.stop();
    await timers.advance(1000);
    child.say({ event: "failed", reason: "render-failed", path: "paper-wiki/viz.html", error: "ValueError" });
    await child.end(1);
    await stopping;
    assert.deepEqual(child.signals, []);
    const result = failed(await outcome);
    assert.equal(result.reason, "render-failed");
    assert.equal(result.buildFolderMayRemain, false);
  });

  test("on Windows a stop cannot be caught, so the outcome says the build folder may remain", async () => {
    const timers = fakeTimers();
    const h = await harness({ timers, platform: "win32", exists: (file) => file === "\\fake\\bin\\uv.exe" });
    const { outcome, child } = await started(h);
    const stopping = h.nw.stop();
    await timers.advance(QUIT_WAIT_MS);
    assert.deepEqual(child.signals, ["SIGTERM"]);
    await child.end(1);
    await stopping;
    const result = failed(await outcome);
    assert.equal(result.reason, "stopped");
    assert.equal(result.buildFolderMayRemain, true);
  });
});

describe("New workspace: the folder's facts", () => {
  test("kind, emptiness, a missing parent, the nearest .git above, and the rule's place left empty", () => {
    const root = tempTree({ "repo/.git/HEAD": "", "repo/inner/full/x": "" });
    mkdirSync(join(root, "repo", "inner", "empty"));
    writeFileSync(join(root, "afile"), "");
    const look = (path: string) => lookAtFolder(path).facts;
    assert.deepEqual(look(join(root, "repo", "inner", "new")), {
      path: join(root, "repo", "inner", "new"), kind: "missing", empty: null, parentMissing: false, enclosingRepository: join(root, "repo"), rule: null,
    });
    assert.equal(look(join(root, "repo", "inner", "empty")).empty, true);
    assert.equal(look(join(root, "repo", "inner", "full")).empty, false);
    assert.equal(look(join(root, "afile")).kind, "file");
    assert.equal(look(join(root, "afile")).enclosingRepository, null);
    assert.equal(look(join(root, "gone", "new")).parentMissing, true);
    assert.equal(lookAtFolder(join(root, "repo", "inner", "empty")).refusal, null);
    assert.equal(lookAtFolder(join(root, "repo", "inner", "new")).refusal, null);
  });

  test("the chooser's answer comes back with its facts, and is the folder Create uses", async () => {
    const h = await harness({}, { choose: false });
    const choice = await h.nw.choose();
    assert.equal(choice.canceled, false);
    assert.equal(choice.canceled === false && choice.folder.path, h.target);
    const { outcome, child } = await started(h);
    assert.equal(h.spawned[0]!.args.at(-2), h.target);
    await child.end(1);
    await outcome;
  });
});

describe("New workspace: F's rule, C, a warning about the folder's place", () => {
  const places = (tempRoots: string[]) => ({ tempRoots, platform: process.platform });

  test("a folder whose parent lies in a temporary folder is warned about, the temporary folder named by real path", () => {
    const root = tempTree({ "made/.keep": "" });
    const target = join(root, "made", "workspace");
    assert.deepEqual(lookAtFolder(target, places([root])).facts.rule, { code: "temporary-folder", path: root, blocks: false });
    symlinkSync(root, `${root}-link`);
    assert.deepEqual(lookAtFolder(target, places([`${root}-link`])).facts.rule, { code: "temporary-folder", path: root, blocks: false }, "a temporary folder spelled through a link");
    assert.equal(lookAtFolder(target, places([root])).refusal, null, "a warning, never a refusal");
  });

  test("a folder whose parent lies inside a workspace is warned about, the workspace named", () => {
    const root = tempTree({ ...Object.fromEntries(Object.entries(WORKSPACE_FILES).map(([path, content]) => [`ws/${path}`, content])), "ws/projects-folder/.keep": "" });
    const target = join(root, "ws", "projects-folder", "new");
    assert.deepEqual(lookAtFolder(target, places([])).facts.rule, { code: "inside-workspace", path: join(root, "ws"), blocks: false });
    assert.equal(lookAtFolder(target, places([])).refusal, null, "a warning, never a refusal");
  });

  test("a folder in neither place carries no warning", () => {
    const root = tempTree({ "made/.keep": "", "elsewhere/.keep": "" });
    assert.equal(lookAtFolder(join(root, "made", "workspace"), places([join(root, "elsewhere")])).facts.rule, null);
  });

  test("the warning never refuses: a target in a temporary folder and one inside a workspace both build and open", async () => {
    // The harness's folders lie in this process's temporary folder, so the chooser's answer carries that warning.
    const temp = await harness();
    const tempChoice = await temp.nw.choose();
    assert.equal(tempChoice.canceled === false && tempChoice.folder.rule?.code, "temporary-folder");
    const inTemp = await started(temp);
    mkdirSync(temp.target);
    inTemp.child.say({ event: "done", target: temp.target, linked: [], copied: [], notes: [] });
    await inTemp.child.end(0);
    assert.equal((await inTemp.outcome).ok, true);
    const root = tempTree(Object.fromEntries(Object.entries(WORKSPACE_FILES).map(([path, content]) => [`ws/${path}`, content])));
    const target = join(root, "ws", "new");
    const inside = await harness({ chooseFolder: async () => target }, { target });
    const insideChoice = await inside.nw.choose();
    assert.deepEqual(insideChoice.canceled === false && insideChoice.folder.rule, { code: "inside-workspace", path: join(root, "ws"), blocks: false });
    const run = await started(inside);
    mkdirSync(target);
    run.child.say({ event: "done", target, linked: [], copied: [], notes: [] });
    await run.child.end(0);
    assert.equal((await run.outcome).ok, true);
    assert.deepEqual(inside.opened, [target]);
  });
});

describe("New workspace: one real build into the test's own folder", () => {
  // Needs uv (or a system Python 3.12) and Git 2.45 or later, as the desktop rows have; without them it fails, by name.
  test("the template's command makes a workspace with Python and Git as found, and the app opens it", { timeout: 180_000 }, async () => {
    const root = tempTree();
    const template = join(root, "template");
    assemble(REPO, template, readManifest(REPO)); // what new_workspace.py opens, without the example's bundle
    const git = await findGit({ env: process.env, probe: runnerProbe(processRunner(process.env), root) });
    assert.ok(git, "this test needs Git 2.45 or later on PATH (never the macOS shim)");
    // The children's environment, a real Git's folder first: the app's lookup and the command's both search it.
    const env = { ...process.env, PATH: [dirname(git), process.env.PATH ?? ""].join(delimiter) };
    const target = join(root, "made", "workspace");
    mkdirSync(dirname(target));
    const userData = join(root, "userData");
    const opened: string[] = [];
    const logs: string[] = [];
    const progress: CreateProgress[] = [];
    const nw = new NewWorkspace({
      platform: process.platform,
      template,
      userData,
      env: () => env,
      chooseFolder: async () => target,
      open: async (dir) => {
        opened.push(dir);
        return null;
      },
      log: (line) => logs.push(line),
    });
    const choice = await nw.choose();
    // The test's own target lies in the temporary folder: C warns, and the build goes on (the point of C).
    assert.equal(choice.canceled === false && choice.folder.rule?.code, "temporary-folder");
    const outcome = await nw.create({ example: false }, (p) => progress.push(p));
    assert.equal(outcome.ok, true, `needs uv (or Python 3.12) and Git 2.45 or later: ${JSON.stringify(outcome)}\n${logs.join("\n")}`);
    for (const marker of MARKERS) assert.ok(lstatSync(join(target, ...marker.split("/"))).isFile(), marker);
    assert.ok(lstatSync(join(target, ".git")).isDirectory());
    assert.deepEqual(opened, [target]);
    assert.deepEqual(readdirSync(userData), [], "the start folder is gone");
    const steps = progress.filter((p) => p.kind === "step").map((p) => (p as { step: string }).step);
    assert.deepEqual(steps, ["read-manifest", "check-target", "find-git", "git-init", "copy-files", "write-stubs", "make-links", "render-viz", "move-into-place"]);
    assert.deepEqual(progress.at(0), { kind: "started" });
    assert.deepEqual(progress.at(-1), { kind: "opening" });
  });
});
