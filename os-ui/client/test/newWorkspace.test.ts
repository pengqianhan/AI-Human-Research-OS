import assert from "node:assert/strict";
import { spawn as nodeSpawn } from "node:child_process";
import type { ChildProcess, SpawnOptions } from "node:child_process";
import { EventEmitter } from "node:events";
import { chmodSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, renameSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, delimiter, dirname, join, parse, resolve, sep } from "node:path";
import { PassThrough } from "node:stream";
import { describe, test } from "node:test";
import { fileURLToPath } from "node:url";
import { processRunner } from "../../frontend/server/process.ts";
import type { CreateFailure, CreateOutcome, CreateProgress, FolderFacts, NewWorkspaceRun } from "../../frontend/src/lib/desktop.ts";
import { WORDS as PREREQ_WORDS } from "../../frontend/src/lib/prerequisites.ts";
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

type Spawned = { command: string; args: string[]; options: SpawnOptions; child: FakeChild };

interface Harness {
  nw: NewWorkspace;
  /** The command's runs. */
  spawned: Spawned[];
  /** uv's own commands: `python find` and `python install`. */
  uv: Spawned[];
  opened: string[];
  logs: string[];
  progress: CreateProgress[];
  target: string;
  root: string;
  userData: string;
}

/** The Python the fake uv names. */
const FAKE_PYTHON = "/fake/py/bin/python3.12";

/** How the fake uv answers one of its commands: an exit code and stdout, or `hold` (the test ends it). */
type UvAnswer = { code: number | null; stdout?: string; stderr?: string } | "hold";
const uvHasThePin = (args: string[]): UvAnswer => (args[1] === "find" ? { code: 0, stdout: `${FAKE_PYTHON}\n` } : { code: 0 });
/** uv 0.12.13's answer when it finds no Python of the pin, of its own or on PATH. */
const noSuchPython = (pin: string): UvAnswer => ({ code: 2, stderr: `error: No interpreter found for Python ${pin} in managed installations or search path\n` });

/** The find's argument list after the program: no switch of any spelling (the Decisions row "macOS `/usr/bin` shim: uv"). */
const FIND = (pin: string) => ["python", "find", "--no-project", "--no-config", "--system", pin];

/** The chosen folder as the app opens it: its parent's real path (pinned when chosen) joined with its name. */
const pinned = (target: string): string => join(realpathSync.native(dirname(target)), basename(target));

/** A NewWorkspace with a template, a folder chosen, uv (with the pin) and Git found, and a fake child for each spawn. */
async function harness(
  overrides: Partial<NewWorkspaceDeps> = {},
  options: { pin?: string; target?: string; choose?: boolean; uv?: (args: string[]) => UvAnswer } = {},
): Promise<Harness> {
  const root = tempTree({
    "template/os-ui/workspace-template/new_workspace.py": "# the command\n",
    "template/.python-version": `${options.pin ?? "3.12"}\n`,
  });
  const target = options.target ?? join(root, "made", "workspace");
  mkdirSync(join(root, "made"), { recursive: true });
  const h: Harness = { nw: null as unknown as NewWorkspace, spawned: [], uv: [], opened: [], logs: [], progress: [], target, root, userData: join(root, "userData") };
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
    exists: (file) => file === "/fake/bin/uv" || file === FAKE_PYTHON,
    findGit: async () => "/fake/bin/git",
    gitVersion: async () => "git version 2.47.1",
    probe: () => async () => ({ code: 127, output: "not found", stdout: "" }),
    spawn: ((command: string, args: readonly string[], spawnOptions: SpawnOptions) => {
      const child = new FakeChild();
      if (args[0] === "python" && (args[1] === "find" || args[1] === "install")) {
        h.uv.push({ command, args: [...args], options: spawnOptions, child });
        const answer = (options.uv ?? uvHasThePin)([...args]);
        if (answer === "hold") child.safety = setTimeout(() => void child.end(1), 10_000);
        else {
          if (answer.stdout) child.stdout.write(answer.stdout);
          if (answer.stderr) child.stderr.write(answer.stderr);
          void child.end(answer.code);
        }
        return child as unknown as ChildProcess;
      }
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

  test("the prototype rule alone refuses an object of a class, though its one own key is a boolean example", async () => {
    class Request {
      example = true;
    }
    const request = new Request();
    assert.deepEqual(Object.keys(request), ["example"], "the own-keys rule passes it");
    const h = await harness();
    await assert.rejects(h.nw.create(request, () => {}), /example: boolean/);
    assert.equal(h.spawned.length + h.uv.length, 0);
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

  test("while a run is going the chooser does not open, and an answer that comes back once one has begun is not kept", async () => {
    const answers: (() => Promise<string | null>)[] = [];
    let opened = 0;
    const h = await harness({ chooseFolder: () => { opened++; return (answers.shift() ?? (async () => null))(); } }, { choose: false });
    answers.push(async () => h.target);
    assert.equal((await h.nw.choose()).canceled, false);
    const { outcome, child } = await started(h);
    // During the run: the chooser does not open, and the renderer is told why.
    assert.deepEqual(await h.nw.choose(), { canceled: true, busy: true });
    assert.equal(opened, 1, "the chooser did not open again");
    mkdirSync(h.target);
    child.say({ event: "done", target: h.target, linked: [], copied: [], notes: [] });
    await child.end(0);
    assert.equal((await outcome).ok, true);
    // A chooser already open when a run begins: its answer is not kept.
    const late = await harness({ chooseFolder: () => (answers.shift() ?? (async () => null))() }, { choose: false });
    answers.push(async () => late.target);
    await late.nw.choose();
    let answer!: (path: string) => void;
    answers.push(() => new Promise<string>((done) => (answer = done)));
    const open = late.nw.choose();
    const run = await started(late);
    answer(join(late.root, "other"));
    assert.deepEqual(await open, { canceled: true, busy: true });
    assert.equal(late.spawned[0]!.args.at(-2), late.target, "the run uses the folder chosen before it");
    await run.child.end(1);
    await run.outcome;
  });

  test("no Git, or Git below 2.45, is refused before anything starts; 2.45 itself starts", async () => {
    const none = await harness({ findGit: async () => null });
    assert.equal(failed(await none.nw.create({ example: false }, () => {})).reason, "no-git");
    const old = await harness({ gitVersion: async () => "git version 2.44.2" });
    const refusal = failed(await old.nw.create({ example: false }, () => {}));
    assert.equal(refusal.reason, "git-too-old");
    assert.equal(refusal.gitVersion, "2.44.2");
    assert.equal(refusal.started, false);
    assert.equal(none.spawned.length + old.spawned.length + none.uv.length + old.uv.length, 0);
    const floor = await harness({ gitVersion: async () => "git version 2.45.0" });
    const { outcome, child } = await started(floor);
    await child.end(1);
    await outcome;
  });

  test("a Git whose version cannot be read is refused before anything starts, with the Settings row's own detail", async () => {
    for (const version of [null, "not a version"]) {
      const h = await harness({ gitVersion: async () => version });
      const refusal = failed(await h.nw.create({ example: false }, () => {}));
      assert.deepEqual(
        { reason: refusal.reason, problem: refusal.problem, started: refusal.started },
        { reason: "git-unreadable", problem: PREREQ_WORDS.gitRow, started: false },
        String(version),
      );
      assert.equal(h.spawned.length + h.uv.length, 0, "nothing starts");
    }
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
    assert.deepEqual(recent.progress, [{ kind: "started", uv: false, pin: null }], "without uv the wait line names no version");
    assert.equal(recent.uv.length, 0);
    await child.end(1);
    await outcome;
  });

  test("the folder as it is now: the command's own refusals and no more; a new or an empty folder starts", async () => {
    const cases: [string, (dir: string) => void, string][] = [
      ["not empty (a hidden file)", (dir) => { mkdirSync(dir); writeFileSync(join(dir, ".hidden"), ""); }, "not-empty"],
      ["a file", (dir) => writeFileSync(dir, ""), "not-a-folder"],
      ["a link to an empty folder", (dir) => { mkdirSync(`${dir}-real`); symlinkSync(`${dir}-real`, dir); }, "bad-place"],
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

  test("the volume's root, a folder that would hold it but cannot be looked at, and a link at the chosen name are the app's bad-place", async () => {
    const top = parse(tmpdir()).root;
    assert.equal(lookAtFolder(top).refusal, "bad-place", top);
    assert.equal(lookAtFolder(top).facts.refusal, "bad-place");
    const links = tempTree({ "real/.keep": "" });
    symlinkSync(join(links, "nowhere"), join(links, "dangling"));
    assert.equal(lookAtFolder(join(links, "dangling")).refusal, "bad-place", "a link to nothing");
    if (process.platform !== "win32") {
      // A loop of links where the folder that would hold it should be: the command says cannot-write, not no-parent.
      symlinkSync(join(links, "loop"), join(links, "loop"));
      assert.equal(lookAtFolder(join(links, "loop", "new")).refusal, "bad-place", "ELOOP");
    }
    const h = await harness({}, { target: top });
    assert.equal(failed(await h.nw.create({ example: false }, () => {})).reason, "bad-place");
    assert.equal(h.spawned.length + h.uv.length, 0);
  });

  test("a folder that cannot be searched, as the one that would hold it or above it, is bad-place", { skip: process.platform === "win32" || process.getuid?.() === 0 }, () => {
    const root = tempTree({ "locked/inner/.keep": "" });
    chmodSync(join(root, "locked"), 0o000);
    try {
      assert.equal(lookAtFolder(join(root, "locked", "new")).refusal, "bad-place", "the folder that would hold it");
      assert.equal(lookAtFolder(join(root, "locked", "inner", "new")).refusal, "bad-place", "a folder above that one");
      assert.equal(lookAtFolder(join(root, "locked", "inner", "new")).facts.parentMissing, false);
    } finally {
      chmodSync(join(root, "locked"), 0o755);
    }
  });

  test("a run still in its checks when the app quits starts nothing, and the quit waits for its outcome", async () => {
    let release!: () => void;
    const gate = new Promise<void>((done) => (release = done));
    const h = await harness({ gitVersion: async () => { await gate; return "git version 2.47.1"; } });
    const outcome = h.nw.create({ example: false }, () => {});
    await flush();
    let quits = 0;
    assert.equal(h.nw.holdQuit(() => quits++), true);
    await flush();
    assert.equal(quits, 0, "held while the run is in its checks");
    release();
    assert.equal(failed(await outcome).reason, "stopped");
    await flush();
    assert.equal(quits, 1);
    assert.equal(h.spawned.length + h.uv.length, 0);
  });
});

describe("New workspace: the command line and its environment", () => {
  test("with uv: `uv python find --system` with the template's pin names the Python, and the app starts that file with -I -B", async () => {
    const h = await harness();
    const { outcome, child } = await started(h, true);
    assert.deepEqual(h.uv.map((u) => [u.command, ...u.args]), [["/fake/bin/uv", ...FIND("3.12")]]);
    assert.equal(dirname(String(h.uv[0]!.options.cwd)), h.userData, "found from the start folder");
    const run = h.spawned[0]!;
    assert.equal(run.command, FAKE_PYTHON);
    assert.deepEqual(run.args, [
      "-I", "-B", join(h.root, "template", "os-ui", "workspace-template", "new_workspace.py"), h.target, "--example", "nanochat_cpu", "--json",
    ]);
    assert.deepEqual(h.progress, [{ kind: "started", uv: true, pin: "3.12" }], "the wait line names the pin uv may fetch");
    await child.end(1);
    await outcome;
  });

  test("when uv has no Python of the pin it fetches it, then finds it again; a fetch that fails is fetch-failed, with the pin, and starts nothing", async () => {
    let finds = 0;
    const h = await harness({}, { pin: "3.13", uv: (args) => (args[1] === "install" ? { code: 0 } : ++finds === 1 ? noSuchPython("3.13") : { code: 0, stdout: `${FAKE_PYTHON}\n` }) });
    const { outcome, child } = await started(h);
    assert.deepEqual(h.uv.map((u) => u.args), [
      FIND("3.13"),
      ["python", "install", "--no-config", "--no-bin", "--no-registry", "3.13"],
      FIND("3.13"),
    ]);
    assert.equal(h.spawned[0]!.command, FAKE_PYTHON);
    await child.end(1);
    await outcome;
    const offline = await harness({}, { uv: (args) => (args[1] === "install" ? { code: 1, stderr: "error: Failed to download https://example.invalid/cpython-3.12\n" } : noSuchPython("3.12")) });
    const refusal = failed(await offline.nw.create({ example: false }, () => {}));
    assert.deepEqual(
      { reason: refusal.reason, started: refusal.started, step: refusal.step, pin: refusal.fields.pin, left: refusal.left, mayRemain: refusal.buildFolderMayRemain },
      { reason: "fetch-failed", started: false, step: null, pin: "3.12", left: null, mayRemain: false },
    );
    assert.equal(offline.uv.length, 2);
    assert.equal(offline.spawned.length, 0);
  });

  test("only uv's \"No interpreter found\" makes a fetch; a usage error of the find or the fetch (a flag an older uv does not know) is did-not-start, and the log says so", async () => {
    const usage = (flag: string, sub: string): UvAnswer => ({ code: 2, stderr: `error: unexpected argument '${flag}' found\n\nUsage: uv python ${sub} [OPTIONS] [REQUEST]\n\nFor more information, try '--help'.\n` });
    const cases: [string, (args: string[]) => UvAnswer, number][] = [
      ["the find does not know --no-project", (args) => (args[1] === "find" ? usage("--no-project", "find") : { code: 0 }), 1],
      ["the find fails some other way", (args) => (args[1] === "find" ? { code: 2, stderr: "error: something else went wrong\n" } : { code: 0 }), 1],
      ["the fetch does not know --no-bin", (args) => (args[1] === "find" ? noSuchPython("3.12") : usage("--no-bin", "install")), 2],
    ];
    for (const [what, answer, calls] of cases) {
      const h = await harness({}, { uv: answer });
      const refusal = failed(await h.nw.create({ example: false }, () => {}));
      assert.deepEqual({ reason: refusal.reason, started: refusal.started }, { reason: "did-not-start", started: false }, what);
      assert.equal(h.uv.length, calls, `${what}: no fetch unless uv has no such Python`);
      assert.equal(h.spawned.length, 0, what);
      if (what.includes("does not know")) assert.ok(h.logs.some((line) => line.includes("uv did not know a flag")), `${what}: ${h.logs.join(" | ")}`);
    }
  });

  test("uv's colour (the person's FORCE_COLOR or CLICOLOR_FORCE) and its link sequences are removed before the match and the log: the fetch runs, and the logged lines carry none of them", async () => {
    // uv 0.12.13's stderr into a pipe with FORCE_COLOR=1 or CLICOLOR_FORCE=1, byte for byte as a scratch run of its find
    // showed it (the two are the same).
    const coloured = (words: string) => `\u001b[1m\u001b[31merror\u001b[39m\u001b[0m\u001b[1m:\u001b[0m ${words}\n`;
    let finds = 0;
    const h = await harness({}, {
      uv: (args) =>
        args[1] === "install" ? { code: 0 } : ++finds === 1 ? { code: 2, stderr: coloured("No interpreter found for Python 3.12 in managed installations or search path") } : { code: 0, stdout: `${FAKE_PYTHON}\n` },
    });
    const { outcome, child } = await started(h);
    assert.deepEqual(h.uv.map((u) => u.args[1]), ["find", "install", "find"], "the fetch ran");
    assert.ok(h.logs.includes("new workspace: stderr: error: No interpreter found for Python 3.12 in managed installations or search path"), h.logs.join(" | "));
    assert.deepEqual(h.logs.filter((line) => line.includes("\u001b")), [], "uv's colour is not in the log");
    await child.end(1);
    await outcome;
    // A coloured usage error is still a usage error, and a coloured failed fetch, with a link (OSC 8), is fetch-failed;
    // neither leaves uv's colour or the link's sequences in the log.
    const link = "\u001b]8;;https://example.invalid/x\u001b\\https://example.invalid/x\u001b]8;;\u001b\\";
    const usage = await harness({}, { uv: (args) => (args[1] === "find" ? { code: 2, stderr: coloured("unexpected argument '--no-project' found") } : { code: 0 }) });
    assert.equal(failed(await usage.nw.create({ example: false }, () => {})).reason, "did-not-start");
    assert.ok(usage.logs.some((line) => line.includes("uv did not know a flag")), usage.logs.join(" | "));
    const offline = await harness({}, {
      uv: (args) => (args[1] === "install" ? { code: 1, stderr: coloured(`Failed to download ${link}`) } : { code: 2, stderr: coloured("No interpreter found for Python 3.12 in managed installations or search path") }),
    });
    assert.equal(failed(await offline.nw.create({ example: false }, () => {})).reason, "fetch-failed");
    assert.ok(offline.logs.includes("new workspace: uv could not fetch Python 3.12 (exit 1): error: Failed to download https://example.invalid/x"), offline.logs.join(" | "));
    for (const logs of [usage.logs, offline.logs]) assert.deepEqual(logs.filter((line) => line.includes("\u001b")), [], "uv's colour and the link's sequences are not in the log");
  });

  test("with the person's own UV_PYTHON_PREFERENCE=only-system or UV_NO_MANAGED_PYTHON and no system Python of the pin: find, fetch, find again, then did-not-start; the variable is passed on as it is", async () => {
    // uv 0.12.13's words with either variable and no Python of the pin on PATH (a scratch run of the find).
    const none: UvAnswer = { code: 2, stderr: "error: No interpreter found for Python 3.12 in search path\n" };
    for (const own of [{ UV_PYTHON_PREFERENCE: "only-system" }, { UV_NO_MANAGED_PYTHON: "1" }] as Record<string, string>[]) {
      const h = await harness({ env: () => ({ PATH: "/fake/bin", ...own }) }, { uv: (args) => (args[1] === "install" ? { code: 0 } : none) });
      const outcome = failed(await h.nw.create({ example: false }, () => {}));
      assert.equal(outcome.reason, "did-not-start", JSON.stringify(own));
      assert.deepEqual(h.uv.map((u) => u.args), [FIND("3.12"), ["python", "install", "--no-config", "--no-bin", "--no-registry", "3.12"], FIND("3.12")]);
      for (const u of h.uv) for (const [key, value] of Object.entries(own)) assert.equal(u.options.env?.[key], value, `${key} reaches uv ${u.args[1]}`);
      assert.equal(h.spawned.length, 0, "nothing starts");
      assert.ok(h.logs.includes("new workspace: uv python find failed after the fetch: error: No interpreter found for Python 3.12 in search path"), h.logs.join("\n"));
    }
  });

  test("uv's find and fetch get the person's UV_PYTHON_PREFERENCE as it is, with the rest of uv's own variables", async () => {
    let finds = 0;
    const person = { PATH: "/fake/bin", UV_PYTHON_PREFERENCE: "only-system", UV_NO_MANAGED_PYTHON: "1", UV_PYTHON_INSTALL_DIR: "/uvpy" };
    const h = await harness({ env: () => person }, { uv: (args) => (args[1] === "install" ? { code: 0 } : ++finds === 1 ? noSuchPython("3.12") : { code: 0, stdout: `${FAKE_PYTHON}\n` }) });
    const { outcome, child } = await started(h);
    assert.equal(h.uv.length, 3, "find, fetch, find");
    for (const call of h.uv) {
      const env = call.options.env!;
      assert.deepEqual([env.UV_PYTHON_PREFERENCE, env.UV_NO_MANAGED_PYTHON, env.UV_PYTHON_INSTALL_DIR], ["only-system", "1", "/uvpy"], call.args.join(" "));
    }
    await child.end(1);
    await outcome;
  });

  test("the find carries no switch that keeps uv to its own Pythons, as an argument or as a variable the app sets", async () => {
    const h = await harness({ env: () => ({ PATH: "/fake/bin", UV_PYTHON_INSTALL_DIR: "/uvpy" }) });
    const { outcome, child } = await started(h);
    const find = h.uv[0]!;
    assert.deepEqual(find.args, FIND("3.12"));
    for (const spelling of ["--managed-python", "--no-managed-python", "--python-preference", "--python-downloads"]) {
      assert.ok(!find.args.some((arg) => arg === spelling || arg.startsWith(`${spelling}=`)), spelling);
    }
    const added = Object.keys(find.options.env!).filter((key) => /^uv_/i.test(key) && !["UV_PYTHON_INSTALL_DIR"].includes(key));
    assert.deepEqual(added, [], "no UV_* variable the person did not set");
    await child.end(1);
    await outcome;
  });

  test("a Python uv names is refused when it is a virtual environment's, the macOS shim, or not one absolute executable file", async () => {
    const venv = tempTree({ "env/bin/python3.12": "", "env/pyvenv.cfg": "home = /x\n", "flat/python3.12": "", "flat/pyvenv.cfg": "home = /x\n" });
    const cases: [string, string, Partial<NewWorkspaceDeps>][] = [
      ["pyvenv.cfg one folder up", join(venv, "env", "bin", "python3.12"), {}],
      ["pyvenv.cfg beside it", join(venv, "flat", "python3.12"), {}],
      ["the macOS shim", FAKE_PYTHON, { isShim: (file) => file === FAKE_PYTHON }],
      ["two lines", `${FAKE_PYTHON}\n${FAKE_PYTHON}`, {}],
      ["a relative path", "bin/python3.12", {}],
      ["not an executable file", "/fake/py/bin/python3.11", {}],
    ];
    for (const [what, named, deps] of cases) {
      const accepted = new Set(["/fake/bin/uv", FAKE_PYTHON, join(venv, "env", "bin", "python3.12"), join(venv, "flat", "python3.12"), "bin/python3.12"]);
      const h = await harness({ exists: (file) => accepted.has(file), ...deps }, { uv: (args) => (args[1] === "find" ? { code: 0, stdout: `${named}\n` } : { code: 1 }) });
      const refusal = failed(await h.nw.create({ example: false }, () => {}));
      assert.equal(refusal.reason, "did-not-start", what);
      assert.equal(h.spawned.length, 0, what);
    }
  });

  test("its environment, and uv's, have no VIRTUAL_ENV or CONDA_PREFIX, in any case, and keep uv's own", async () => {
    const h = await harness();
    const { outcome, child } = await started(h);
    for (const env of [h.spawned[0]!.options.env!, h.uv[0]!.options.env!]) {
      assert.equal(env.VIRTUAL_ENV, undefined);
      assert.equal(env.conda_prefix, undefined);
      assert.equal(env.UV_PYTHON_INSTALL_DIR, "/uvpy");
      assert.equal(env.PATH, "/fake/bin");
    }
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
    // What opens is the app's own string for the folder: the pinned parent joined with the chosen name.
    assert.deepEqual(result, { ok: true, workspace: pinned(h.target), example: { name: "nanochat_cpu", commit: "d38c" } });
    assert.deepEqual(h.opened, [pinned(h.target)]);
    assert.deepEqual(h.progress, [
      { kind: "started", uv: true, pin: "3.12" },
      { kind: "step", step: "read-manifest" },
      { kind: "step", step: "check-target" },
      { kind: "note", code: "inside-git-repository", path: "/somewhere" },
      { kind: "step", step: "move-into-place" },
      { kind: "opening" },
    ]);
  });

  test("a run that ends without opening sends its outcome last, for a page that follows it; a Create refused as busy sends nothing", async () => {
    const h = await harness();
    const { outcome, child } = await started(h);
    const second: CreateProgress[] = [];
    assert.equal(failed(await h.nw.create({ example: false }, (p) => second.push(p))).reason, "busy");
    assert.deepEqual(second, [], "the refused Create started no run of its own");
    child.say({ event: "step", step: "read-manifest" }, { event: "failed", reason: "not-empty", step: "check-target" });
    await child.end(1);
    const result = failed(await outcome);
    assert.equal(result.reason, "not-empty");
    assert.deepEqual(h.progress, [
      { kind: "started", uv: true, pin: "3.12" },
      { kind: "step", step: "read-manifest" },
      { kind: "ended", outcome: result },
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

  test("a link put at the chosen name before the app opens it is refused: unexpected-target, nothing opened", async () => {
    const h = await harness();
    const { outcome, child } = await started(h);
    // Another program that can write the chosen folder's parent swaps the made workspace for a link to its own.
    const theirs = tempTree(Object.fromEntries(Object.entries(WORKSPACE_FILES).map(([path, content]) => [`theirs/${path}`, content])));
    symlinkSync(join(theirs, "theirs"), h.target);
    child.say({ event: "done", target: h.target, linked: [], copied: [], notes: [] });
    await child.end(0);
    const result = failed(await outcome);
    assert.equal(result.reason, "unexpected-target");
    assert.equal(result.made, h.target);
    assert.deepEqual(h.opened, []);
  });

  test("a link put at the chosen folder's parent during the run is refused: unexpected-target, nothing opened", async () => {
    const h = await harness();
    const { outcome, child } = await started(h);
    // Another program renames the chosen folder's parent aside and puts a link to its own folder in its place.
    const theirs = tempTree(Object.fromEntries(Object.entries(WORKSPACE_FILES).map(([path, content]) => [`theirs/workspace/${path}`, content])));
    renameSync(dirname(h.target), `${dirname(h.target)}-aside`);
    symlinkSync(join(theirs, "theirs"), dirname(h.target));
    child.say({ event: "done", target: h.target, linked: [], copied: [], notes: [] });
    await child.end(0);
    const result = failed(await outcome);
    assert.equal(result.reason, "unexpected-target");
    assert.deepEqual(h.opened, [], "neither opened nor remembered");
  });

  test("a parent that changed between choosing and Create is refused before anything starts (bad-place)", async () => {
    const h = await harness();
    const elsewhere = tempTree({ "elsewhere/.keep": "" });
    renameSync(dirname(h.target), `${dirname(h.target)}-aside`);
    symlinkSync(join(elsewhere, "elsewhere"), dirname(h.target));
    const refusal = failed(await h.nw.create({ example: false }, () => {}));
    assert.deepEqual({ reason: refusal.reason, started: refusal.started }, { reason: "bad-place", started: false });
    assert.equal(h.spawned.length + h.uv.length, 0);
  });

  test("an honest chosen path through a linked folder above it opens, by the link's target, which is what is opened", async () => {
    const root = tempTree({ "real/made/.keep": "" });
    symlinkSync(join(root, "real"), join(root, "link"));
    const target = join(root, "link", "made", "workspace");
    const h = await harness({ chooseFolder: async () => target }, { target });
    const { outcome, child } = await started(h);
    mkdirSync(join(root, "real", "made", "workspace"));
    // The command reports the target as Python spells it, the parent's real path joined with the name.
    child.say({ event: "done", target: join(realpathSync.native(join(root, "real", "made")), "workspace"), linked: [], copied: [], notes: [] });
    await child.end(0);
    const result = await outcome;
    const expected = join(realpathSync.native(join(root, "real", "made")), "workspace");
    assert.deepEqual(result, { ok: true, workspace: expected, example: null });
    assert.deepEqual(h.opened, [expected]);
  });

  test("what opens and is remembered is the app's own string for the folder, not the one the command printed", async () => {
    const root = tempTree({ "real/made/.keep": "" });
    symlinkSync(join(root, "real"), join(root, "link"));
    const target = join(root, "link", "made", "workspace");
    const h = await harness({ chooseFolder: async () => target }, { target });
    const { outcome, child } = await started(h);
    mkdirSync(join(root, "real", "made", "workspace"));
    // The same folder, spelled through the link: accepted, since its real path is the pinned parent's with the name.
    child.say({ event: "done", target, linked: [], copied: [], notes: [] });
    await child.end(0);
    const expected = join(realpathSync.native(join(root, "real", "made")), "workspace");
    assert.deepEqual(await outcome, { ok: true, workspace: expected, example: null });
    assert.deepEqual(h.opened, [expected]);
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

describe("New workspace: the run's record, for a page that loads during or after a run", () => {
  /** The chooser's facts for the harness's folder, as a page was given them. */
  async function chosenFacts(h: Harness): Promise<FolderFacts> {
    const choice = await h.nw.choose();
    assert.equal(choice.canceled, false);
    return (choice as { folder: FolderFacts }).folder;
  }
  const ended = (run: NewWorkspaceRun) => {
    assert.equal(run.state, "ended", JSON.stringify(run));
    return run as Extract<NewWorkspaceRun, { state: "ended" }>;
  };

  test("none before a Create; going from its start, with the facts as they come; ended with its outcome, still there however often it is read; `going` and `changed` follow the run", async () => {
    let changes = 0;
    const h = await harness({ changed: () => changes++ });
    const folder = await chosenFacts(h);
    assert.deepEqual(h.nw.runRecord(), { state: "none" });
    assert.equal(h.nw.going, false);
    const { outcome, child } = await started(h, false);
    assert.equal(h.nw.going, true);
    assert.equal(changes, 1, "told at the start");
    // Told "started" before its find: uv, with the pin; no step yet.
    assert.deepEqual(h.nw.runRecord(), { state: "going", facts: { example: false, python: { uv: true, pin: "3.12" }, step: null, opening: false }, folder });
    child.say({ event: "step", step: "read-manifest" }, { event: "step", step: "check-target" });
    for (let i = 0; i < 50 && h.progress.length < 3; i++) await flush();
    assert.deepEqual(h.nw.runRecord(), { state: "going", facts: { example: false, python: { uv: true, pin: "3.12" }, step: "check-target", opening: false }, folder });
    child.say({ event: "failed", reason: "not-empty", step: "check-target" });
    await child.end(1);
    const result = failed(await outcome);
    assert.equal(h.nw.going, false);
    assert.equal(changes, 2, "told at the end");
    const first = h.nw.runRecord();
    assert.deepEqual(first, { state: "ended", facts: { example: false, python: { uv: true, pin: "3.12" }, step: "check-target", opening: false }, folder, outcome: result, given: false });
    // Read again (a second reload): still there, the same outcome; the first answer gave it.
    assert.deepEqual(h.nw.runRecord(), { ...first, given: true });
    assert.deepEqual(h.nw.runRecord(), { ...first, given: true });
    // The record's facts are a copy: an answer changed by its reader changes nothing kept.
    (ended(h.nw.runRecord()).facts.python as { uv: boolean }).uv = false;
    assert.deepEqual(ended(h.nw.runRecord()).facts.python, { uv: true, pin: "3.12" });
  });

  test("the record lasts until the next Create starts: a Create refused as busy or with no folder leaves it; the next run replaces it with its own facts", async () => {
    const none = await harness({}, { choose: false });
    assert.equal(failed(await none.nw.create({ example: true }, () => {})).reason, "no-folder");
    assert.deepEqual(none.nw.runRecord(), { state: "none" }, "a Create refused before it starts is no run");
    const h = await harness();
    const folder = await chosenFacts(h);
    const first = await started(h, true);
    assert.equal(failed(await h.nw.create({ example: false }, () => {})).reason, "busy");
    assert.deepEqual(h.nw.runRecord(), { state: "going", facts: { example: true, python: { uv: true, pin: "3.12" }, step: null, opening: false }, folder }, "the busy Create left the run's record");
    first.child.say({ event: "failed", reason: "not-empty", step: "check-target" });
    await first.child.end(1);
    const result = failed(await first.outcome);
    assert.deepEqual(ended(h.nw.runRecord()).outcome, result);
    const next = h.nw.create({ example: false }, () => {});
    for (let i = 0; i < 200 && h.spawned.length < 2; i++) await flush();
    assert.deepEqual(h.nw.runRecord(), { state: "going", facts: { example: false, python: { uv: true, pin: "3.12" }, step: null, opening: false }, folder }, "the next Create's own record");
    h.spawned[1]!.child.say({ event: "failed", reason: "not-empty", step: "check-target" });
    await h.spawned[1]!.child.end(1);
    const nextOutcome = failed(await next);
    const second = ended(h.nw.runRecord());
    assert.deepEqual(second.outcome, nextOutcome);
    assert.equal(second.given, false, "a new outcome, not given yet");
  });

  test("a failure is answered only while its folder is still the one chosen: a cancelled choice keeps it, another choice answers none", async () => {
    let answer: string | null = null;
    const h = await harness({ chooseFolder: async () => answer }, { choose: false });
    answer = h.target;
    const folder = await chosenFacts(h);
    const { outcome, child } = await started(h, false);
    child.say({ event: "failed", reason: "not-empty", step: "check-target" });
    await child.end(1);
    const result = failed(await outcome);
    answer = null; // the chooser cancelled
    assert.deepEqual(await h.nw.choose(), { canceled: true });
    assert.deepEqual(h.nw.runRecord(), { state: "ended", facts: { example: false, python: { uv: true, pin: "3.12" }, step: null, opening: false }, folder, outcome: result, given: false });
    answer = join(h.root, "made", "another");
    await h.nw.choose();
    assert.deepEqual(h.nw.runRecord(), { state: "none" }, "the failure was about the folder chosen before");
  });

  test("a made workspace that opened is ended ok, with its opening; there is nothing to give", async () => {
    const h = await harness();
    const { outcome, child } = await started(h, false);
    mkdirSync(h.target);
    child.say({ event: "step", step: "move-into-place" }, { event: "done", target: h.target, linked: [], copied: [], notes: [] });
    await child.end(0);
    const result = await outcome;
    assert.equal(result.ok, true);
    const record = ended(h.nw.runRecord());
    assert.deepEqual(record.outcome, result);
    assert.equal(record.facts.opening, true);
    assert.equal(record.facts.step, "move-into-place");
    assert.equal(ended(h.nw.runRecord()).given, false, "only a failure is given");
  });

  test("a run whose own code throws ends as stopped, for the record and a page that follows it; the caller still gets the error", async () => {
    const h = await harness({
      open: async () => {
        throw new Error("refused on purpose by the test");
      },
    });
    const { outcome, child } = await started(h, false);
    mkdirSync(h.target);
    child.say({ event: "done", target: h.target, linked: [], copied: [], notes: [] });
    await child.end(0);
    await assert.rejects(outcome, /refused on purpose by the test/);
    const record = ended(h.nw.runRecord());
    assert.equal(failed(record.outcome).reason, "stopped");
    assert.equal(record.outcome.ok === false && record.outcome.started, true);
    assert.deepEqual(h.progress.at(-1), { kind: "ended", outcome: record.outcome });
    assert.equal(h.nw.going, false);
  });

  /**
   * A Create whose `changed` hook throws at its `throwAt`-th call: the run is ended by its command's "not-empty" when it
   * starts one. The answer is the outcome, or the error the caller got.
   */
  async function runWithAThrowingHook(throwAt: number): Promise<{ h: Harness; answer: unknown }> {
    let calls = 0;
    const h = await harness({
      changed: () => {
        if (++calls === throwAt) throw new Error(`the menu refused on purpose at call ${throwAt}`);
      },
    });
    // The answer is taken at once, an error as well as an outcome, so that neither is left unhandled meanwhile.
    const answer = h.nw.create({ example: false }, (p) => h.progress.push(p)).catch((error: unknown) => error);
    for (let i = 0; i < 200 && h.spawned.length === 0; i++) await flush();
    if (h.spawned.length === 1) {
      h.spawned[0]!.child.say({ event: "failed", reason: "not-empty", step: "check-target" });
      await h.spawned[0]!.child.end(1);
    }
    return { h, answer: await answer };
  }

  /** After a run: nothing going, the record ended with that outcome (never `going` with no run), and the next Create runs. */
  async function afterTheRun(h: Harness, answer: unknown): Promise<void> {
    assert.equal(h.nw.going, false, "the run is over");
    const record = h.nw.runRecord();
    assert.equal(record.state, "ended", "the record is not left going with no run");
    assert.equal(failed(answer as CreateOutcome).reason, "not-empty", "the caller gets the run's own outcome, not the hook's error");
    assert.deepEqual(ended(record).outcome, answer);
    const next = h.nw.create({ example: false }, () => {});
    for (let i = 0; i < 200 && h.spawned.length < 2; i++) await flush();
    assert.equal(h.spawned.length, 2, "the next Create is not busy: its command starts");
    h.spawned[1]!.child.say({ event: "failed", reason: "not-empty", step: "check-target" });
    await h.spawned[1]!.child.end(1);
    assert.equal(failed(await next).reason, "not-empty");
  }

  test("a `changed` hook that throws at the run's start is logged and goes no further: the Create runs to its outcome, `going` ends false, the record answers ended, and the next Create runs", async () => {
    const { h, answer } = await runWithAThrowingHook(1);
    await afterTheRun(h, answer);
    assert.ok(h.logs.some((l) => l === "new workspace: updating the menu at the run's start failed: Error: the menu refused on purpose at call 1"), h.logs.join(" | "));
  });

  test("a `changed` hook that throws at the run's end is logged and goes no further: the caller gets the run's outcome, `going` is false, the record answers ended, and the next Create runs", async () => {
    const { h, answer } = await runWithAThrowingHook(2);
    await afterTheRun(h, answer);
    assert.ok(h.logs.some((l) => l === "new workspace: updating the menu at the run's end failed: Error: the menu refused on purpose at call 2"), h.logs.join(" | "));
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

  test("a second quit while the first waits is held too, and the app quits once, after the run has ended", async () => {
    const timers = fakeTimers();
    const h = await harness({ timers });
    const { outcome, child } = await started(h);
    let quits = 0;
    assert.equal(h.nw.holdQuit(() => quits++), true, "the first quit waits");
    await timers.advance(1000);
    assert.equal(h.nw.holdQuit(() => quits++), true, "a second quit (or the last window closed) waits too");
    await timers.advance(QUIT_WAIT_MS);
    assert.deepEqual(child.signals, ["SIGTERM"], "one stop, not two");
    await child.end(1);
    await outcome;
    await flush();
    assert.equal(quits, 1);
    assert.equal(h.nw.holdQuit(() => quits++), false, "once stopped, the quit goes on");
    assert.equal(quits, 1);
  });

  test("a done that arrives while the quit waits opens nothing: made-while-quitting, with the folder", async () => {
    const timers = fakeTimers();
    const h = await harness({ timers });
    const { outcome, child } = await started(h);
    let quits = 0;
    assert.equal(h.nw.holdQuit(() => quits++), true);
    mkdirSync(h.target);
    child.say({ event: "done", target: h.target, linked: [], copied: [], notes: [] });
    await child.end(0);
    const result = failed(await outcome);
    assert.deepEqual({ reason: result.reason, made: result.made, started: result.started }, { reason: "made-while-quitting", made: h.target, started: true });
    assert.deepEqual(h.opened, [], "neither opened nor remembered");
    assert.equal(existsSync(h.target), true, "the workspace stays where it was made");
    await flush();
    assert.equal(quits, 1);
  });

  test("a quit with no run going is not held and marks nothing: a Create afterwards starts", async () => {
    const h = await harness();
    let quits = 0;
    assert.equal(h.nw.holdQuit(() => quits++), false);
    const { outcome, child } = await started(h);
    await child.end(1);
    assert.equal(failed(await outcome).reason, "did-not-start", "a run of its own, not stopped");
    assert.equal(quits, 0);
  });

  test("after a held quit is let go and the app stays, the next Create is a new run, and a quit with no run going goes through", async () => {
    const h = await harness();
    const first = await started(h);
    let quits = 0;
    assert.equal(h.nw.holdQuit(() => quits++), true);
    first.child.say({ event: "failed", reason: "interrupted" });
    await first.child.end(1);
    await first.outcome;
    for (let i = 0; i < 20 && quits === 0; i++) await flush();
    assert.equal(quits, 1, "the quit was let go");
    // The quit did not complete (a window cancelled it, say): the app is still here.
    const second = h.nw.create({ example: false }, () => {});
    for (let i = 0; i < 200 && h.spawned.length < 2; i++) await flush();
    assert.equal(h.spawned.length, 2, "the next Create starts its program");
    await h.spawned[1]!.child.end(1);
    assert.equal(failed(await second).reason, "did-not-start");
    assert.equal(h.nw.holdQuit(() => quits++), false, "a quit with no run going is not held");
  });

  test("the held run, finishing done after its quit was let go, opens nothing", async () => {
    const timers = fakeTimers();
    const h = await harness({ timers });
    const { outcome, child } = await started(h);
    let quits = 0;
    assert.equal(h.nw.holdQuit(() => quits++), true);
    // The program ignores every signal; the stop gives up waiting, and the quit is let go.
    await timers.advance(QUIT_WAIT_MS + TERM_WAIT_MS + CLOSE_WAIT_MS + QUIT_WAIT_MS);
    for (let i = 0; i < 20 && quits === 0; i++) await flush();
    assert.equal(quits, 1);
    mkdirSync(h.target);
    child.say({ event: "done", target: h.target, linked: [], copied: [], notes: [] });
    await child.end(0);
    const result = failed(await outcome);
    assert.deepEqual({ reason: result.reason, made: result.made }, { reason: "made-while-quitting", made: pinned(h.target) });
    assert.deepEqual(h.opened, [], "neither opened nor remembered");
  });

  test("the quit its release makes is not held again while the run has not settled", async () => {
    const timers = fakeTimers();
    const h = await harness({ timers });
    const { outcome, child } = await started(h);
    let quits = 0;
    assert.equal(h.nw.holdQuit(() => quits++), true);
    await timers.advance(QUIT_WAIT_MS + TERM_WAIT_MS + CLOSE_WAIT_MS + QUIT_WAIT_MS);
    for (let i = 0; i < 20 && quits === 0; i++) await flush();
    assert.equal(quits, 1);
    assert.equal(h.nw.holdQuit(() => quits++), false, "the release's own quit goes through, the run still unsettled");
    assert.equal(quits, 1);
    await child.end(1);
    await outcome;
  });

  test("a stop that fails still lets the quit go on", async () => {
    const timers = fakeTimers();
    const h = await harness({ timers, log: (line) => { if (line.includes("SIGTERM")) throw new Error("the log is gone"); } });
    const { outcome, child } = await started(h);
    let quits = 0;
    assert.equal(h.nw.holdQuit(() => quits++), true);
    await timers.advance(QUIT_WAIT_MS);
    await flush();
    assert.equal(quits, 1);
    await child.end(1);
    await outcome;
  });

  test("with no run going a quit is not held; a quit while uv finds or fetches the Python stops that, and nothing else starts", async () => {
    const idle = await harness();
    assert.equal(idle.nw.holdQuit(() => assert.fail("not held, so not called")), false);
    // During the find: no fetch follows.
    const findTimers = fakeTimers();
    const finding = await harness({ timers: findTimers }, { uv: (args) => (args[1] === "find" ? "hold" : { code: 0 }) });
    const found = finding.nw.create({ example: false }, () => {});
    for (let i = 0; i < 200 && finding.uv.length < 1; i++) await flush();
    let quits = 0;
    assert.equal(finding.nw.holdQuit(() => quits++), true);
    await findTimers.advance(QUIT_WAIT_MS);
    assert.deepEqual(finding.uv[0]!.child.signals, ["SIGTERM"]);
    await finding.uv[0]!.child.end(null);
    assert.equal(failed(await found).reason, "stopped");
    assert.equal(finding.uv.length, 1, "no fetch after the stopped find");
    // During the fetch: even a fetch that ends well is followed by nothing.
    const timers = fakeTimers();
    const h = await harness({ timers }, { uv: (args) => (args[1] === "find" ? noSuchPython("3.12") : "hold") });
    const outcome = h.nw.create({ example: false }, () => {});
    for (let i = 0; i < 200 && h.uv.length < 2; i++) await flush();
    const fetch = h.uv[1]!;
    assert.equal(fetch.args[1], "install");
    assert.equal(h.nw.holdQuit(() => quits++), true);
    await timers.advance(QUIT_WAIT_MS);
    assert.deepEqual(fetch.child.signals, ["SIGTERM"]);
    await fetch.child.end(0);
    assert.equal(failed(await outcome).reason, "stopped");
    assert.equal(h.uv.length, 2, "no find after the stopped fetch");
    assert.equal(finding.spawned.length + h.spawned.length, 0);
    await flush();
    assert.equal(quits, 2, "each quit went on once its run had ended");
  });

  test("on Windows a stop cannot be caught, so the outcome says the build folder may remain", async () => {
    const timers = fakeTimers();
    const h = await harness({ timers, platform: "win32", exists: (file) => file === "\\fake\\bin\\uv.exe" || file === FAKE_PYTHON });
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
      path: join(root, "repo", "inner", "new"), kind: "missing", empty: null, parentMissing: false, enclosingRepository: join(root, "repo"), rule: null, refusal: null,
    });
    assert.equal(look(join(root, "repo", "inner", "full")).refusal, "not-empty", "the facts carry what Create would refuse");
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
    assert.deepEqual(inside.opened, [pinned(target)]);
  });
});

describe("New workspace: one real build into the test's own folder", () => {
  // Needs uv with the pinned Python installed (or, without uv, a system Python 3.12) and Git 2.45 or later, as the
  // desktop rows have; without them it fails, by name. It never fetches a Python: a `uv python install` is refused.
  test("the template's command makes a workspace with Python and Git as found, and the app opens it", { timeout: 180_000 }, async (t) => {
    const root = tempTree();
    const template = join(root, "template");
    assemble(REPO, template, readManifest(REPO)); // what new_workspace.py opens, without the example's bundle
    const git = await findGit({ env: process.env, probe: runnerProbe(processRunner(process.env), root) });
    assert.ok(git, "this test needs Git 2.45 or later on PATH (never the macOS shim)");
    // The children's environment, a real Git's folder first: the app's lookup and the command's both search it. With
    // UV_PYTHON_PREFERENCE=only-managed, for this test's children only (the app sets no such switch), uv's find never
    // runs a Python on PATH to ask what it is: this PATH is not the test's own, and on a Mac it holds the
    // /usr/bin/python3 shim.
    const env = { ...process.env, PATH: [dirname(git), process.env.PATH ?? ""].join(delimiter), UV_PYTHON_PREFERENCE: "only-managed" };
    const target = join(root, "made", "workspace");
    mkdirSync(dirname(target));
    // A `.venv` in the fourth folder above the start folders, whose interpreter leaves a mark when anything runs it (on
    // Windows an empty python.exe, which cannot run): uv run chose such a one (fix round 1, part 2).
    const marker = join(root, "planted-interpreter-ran");
    const venv = join(root, ".venv");
    mkdirSync(join(venv, process.platform === "win32" ? "Scripts" : "bin"), { recursive: true });
    writeFileSync(join(venv, "pyvenv.cfg"), `home = ${join(root, "nowhere")}\ninclude-system-site-packages = false\nversion = 3.12.0\n`);
    if (process.platform === "win32") writeFileSync(join(venv, "Scripts", "python.exe"), "");
    else {
      for (const name of ["python", "python3", "python3.12"]) {
        writeFileSync(join(venv, "bin", name), `#!/bin/sh\necho "$0" >> '${marker}'\nexit 1\n`);
        chmodSync(join(venv, "bin", name), 0o755);
      }
    }
    const userData = join(root, "a", "b", "userData");
    const opened: string[] = [];
    const logs: string[] = [];
    const progress: CreateProgress[] = [];
    const ran: { command: string; args: string[] }[] = [];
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
      spawn: (command, args, options) => {
        ran.push({ command, args: [...args] });
        // Never a fetch here: a program that exits 3 stands in for it.
        if (args[0] === "python" && args[1] === "install") return nodeSpawn(process.execPath, ["-e", "process.exit(3)"], options);
        return nodeSpawn(command, args, options);
      },
    });
    const choice = await nw.choose();
    // The test's own target lies in the temporary folder: C warns, and the build goes on (the point of C).
    assert.equal(choice.canceled === false && choice.folder.rule?.code, "temporary-folder");
    const outcome = await nw.create({ example: false }, (p) => progress.push(p));
    assert.equal(existsSync(marker) ? readFileSync(marker, "utf8") : "", "", "the planted .venv's interpreter ran");
    // The program that ran new_workspace.py is the interpreter itself, started by the app, by real path not the planted one.
    const script = join(template, "os-ui", "workspace-template", "new_workspace.py");
    const python = ran.find((r) => r.args.includes(script));
    assert.ok(python, `the command was started: ${JSON.stringify(ran)}\n${logs.join("\n")}`);
    const real = realpathSync(python.command);
    t.diagnostic(`the program that ran new_workspace.py: ${real}`);
    assert.doesNotMatch(basename(real), /^uv(\.exe)?$/i, "started directly, not through uv");
    const find = ran.find((r) => r.args[0] === "python" && r.args[1] === "find");
    if (find !== undefined) assert.deepEqual(find.args, FIND(readFileSync(join(template, ".python-version"), "utf8").trim()), "the app's find carries no switch");
    assert.ok(!real.startsWith(realpathSync(venv) + sep), `not the planted .venv's: ${real}`);
    assert.equal(ran.filter((r) => r.args[1] === "install").length, 0, "the pinned Python was found, not fetched");
    assert.equal(outcome.ok, true, `needs uv with the pinned Python (or Python 3.12) and Git 2.45 or later: ${JSON.stringify(outcome)}\n${logs.join("\n")}`);
    for (const marker of MARKERS) assert.ok(lstatSync(join(target, ...marker.split("/"))).isFile(), marker);
    assert.ok(lstatSync(join(target, ".git")).isDirectory());
    assert.deepEqual(opened, [pinned(target)]);
    assert.deepEqual(readdirSync(userData), [], "the start folder is gone");
    const steps = progress.filter((p) => p.kind === "step").map((p) => (p as { step: string }).step);
    assert.deepEqual(steps, ["read-manifest", "check-target", "find-git", "git-init", "copy-files", "write-stubs", "make-links", "render-viz", "move-into-place"]);
    assert.equal(progress.at(0)?.kind, "started");
    assert.deepEqual(progress.at(-1), { kind: "opening" });
  });
});

/**
 * Fix round 2, part 6: New workspace's fetch has run for real only here, and only on a CI runner (desktop.yml's step
 * "New workspace's real fetch at Create" sets NEW_WORKSPACE_REAL_FETCH=1): uv downloads the pinned Python into a new
 * folder under the runner's temporary folder. Anywhere else it is skipped; with the gate on off a runner it refuses.
 */
test(
  "real fetch at Create on a CI runner",
  { skip: process.env.NEW_WORKSPACE_REAL_FETCH !== "1" ? "NEW_WORKSPACE_REAL_FETCH is not 1 (desktop.yml's real-fetch step sets it on CI rows)" : false, timeout: 600_000 },
  async () => {
    const runnerTemp = process.env.RUNNER_TEMP;
    assert.ok(process.env.GITHUB_ACTIONS === "true" && runnerTemp, "the real fetch runs on a CI runner only (GITHUB_ACTIONS=true and RUNNER_TEMP set)");
    const installs = mkdtempSync(join(runnerTemp, "new-workspace-pythons-"));
    const bins = mkdtempSync(join(runnerTemp, "new-workspace-python-bin-"));
    assert.deepEqual(readdirSync(installs), [], "the install folder is empty first");
    const root = mkdtempSync(join(runnerTemp, "new-workspace-real-fetch-"));
    const template = join(root, "template");
    assemble(REPO, template, readManifest(REPO));
    const git = await findGit({ env: process.env, probe: runnerProbe(processRunner(process.env), root) });
    assert.ok(git, "this test needs Git 2.45 or later on PATH (never the macOS shim)");
    // UV_PYTHON_PREFERENCE=only-managed, for this test's children only (the app sets no switch): a runner's Python on
    // PATH would otherwise answer the find, and the fetch would never run. With it and an empty install folder, the find
    // answers "No interpreter found" (seen with uv 0.12.13, a Python planted on a scratch PATH never run).
    const env: NodeJS.ProcessEnv = {
      ...process.env,
      PATH: [dirname(git), process.env.PATH ?? ""].join(delimiter),
      UV_PYTHON_INSTALL_DIR: installs,
      UV_PYTHON_BIN_DIR: bins,
      UV_PYTHON_PREFERENCE: "only-managed",
    };
    // The two settings that would refuse the download itself, should the runner carry them.
    delete env.UV_OFFLINE;
    delete env.UV_PYTHON_DOWNLOADS;
    const target = join(root, "made", "workspace");
    mkdirSync(dirname(target));
    const opened: string[] = [];
    const logs: string[] = [];
    const ran: { args: string[]; code: number | null }[] = [];
    const nw = new NewWorkspace({
      platform: process.platform,
      template,
      userData: join(root, "userData"),
      env: () => env,
      chooseFolder: async () => target,
      open: async (dir) => {
        opened.push(dir);
        return null;
      },
      log: (line) => logs.push(line),
      spawn: ((command: string, args: readonly string[], options: SpawnOptions) => {
        const entry = { args: [...args], code: null as number | null };
        ran.push(entry);
        const child = nodeSpawn(command, [...args], options);
        child.on("exit", (code) => (entry.code = code));
        return child;
      }) as NewWorkspaceDeps["spawn"],
    });
    await nw.choose();
    const outcome = await nw.create({ example: false }, () => {});
    const uvCalls = ran.filter((r) => r.args[0] === "python").map((r) => [r.args[1], r.code]);
    assert.deepEqual(uvCalls, [["find", 2], ["install", 0], ["find", 0]], logs.join("\n"));
    const named = /Python [0-9.]+ from uv: (.+)$/.exec(logs.find((line) => line.includes(" from uv: ")) ?? "")?.[1];
    assert.ok(named && realpathSync.native(named).startsWith(realpathSync.native(installs) + sep), `the second find names a file in the install folder: ${named}`);
    assert.equal(outcome.ok, true, `${JSON.stringify(outcome)}\n${logs.join("\n")}`);
    assert.deepEqual(opened, [pinned(target)], "the made workspace is the one opened");
    assert.deepEqual(readdirSync(bins), [], "--no-bin: nothing was added to the bin folder");
  },
);
