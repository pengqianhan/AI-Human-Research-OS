import assert from "node:assert/strict";
import { existsSync, mkdirSync, readdirSync, writeFileSync } from "node:fs";
import { basename, dirname, join } from "node:path";
import { describe, test } from "node:test";
import { processRunner } from "../../frontend/server/process.ts";
import type { DoctorCheck } from "../../frontend/src/lib/desktop.ts";
import { WORDS } from "../../frontend/src/lib/prerequisites.ts";
import { findGit } from "../src/main/codeView.ts";
import { IDENTITY_FOLDER_PREFIX, IDENTITY_OUTPUT_CAP, parseHarnessCheck, parseVersion, runDoctor } from "../src/main/doctor.ts";
import type { Exec } from "../src/main/doctor.ts";
import { runnerProbe } from "../src/main/python.ts";
import type { PythonChoice } from "../src/main/python.ts";
import { tempTree } from "./helpers.ts";

/** The app's own folder for the reads: a real one, since the read makes its folder inside it (real path). */
const USER_DATA = tempTree();
/** What the read leaves in the app's folder: nothing of its own. */
const leftovers = () => readdirSync(USER_DATA).filter((name) => name.startsWith(IDENTITY_FOLDER_PREFIX));

const UV_PYTHON: PythonChoice = { kind: "uv", prefix: ["/bin/uv", "run", "--", "python"], detail: "uv with Python 3.12" };
const SYSTEM_PYTHON: PythonChoice = { kind: "python", prefix: ["/usr/local/bin/python3"], detail: "/usr/local/bin/python3 (uv not found)" };
const NAME = "/usr/bin/git --no-pager config --get user.name";
const EMAIL = "/usr/bin/git --no-pager config --get user.email";

function exec(table: Record<string, { code: number; stdout?: string; stderr?: string; truncated?: boolean } | Error>): Exec & { calls: string[] } {
  const calls: string[] = [];
  const fn = (async (command: readonly string[]) => {
    const key = command.join(" ");
    calls.push(key);
    const answer = table[key];
    if (answer instanceof Error) throw answer;
    return { code: answer?.code ?? 127, stdout: answer?.stdout ?? "", stderr: answer?.stderr ?? "", ...(answer?.truncated ? { truncated: true } : {}) };
  }) as unknown as Exec & { calls: string[] };
  fn.calls = calls;
  return fn;
}

const HEALTHY = {
  "/bin/uv --version": { code: 0, stdout: "uv 0.11.32 (x86_64-unknown-linux-gnu)\n" },
  "/bin/uv run -- python --version": { code: 0, stdout: "Python 3.12.7\n" },
  "/usr/bin/git --version": { code: 0, stdout: "git version 2.47.1\n" },
  [NAME]: { code: 0, stdout: "Your Name\n" },
  [EMAIL]: { code: 0, stdout: "you@example.com\n" },
  "/bin/uv run -- python os-harness/harness.py check": {
    code: 1,
    stdout: "claude: 2.1.283 (Claude Code) | claude.ai, max\ncodex: `codex` was not found on PATH; install it or set OS_HARNESS_CODEX.\n",
  },
};

const byId = (checks: DoctorCheck[]) => Object.fromEntries(checks.map((c) => [c.id, c])) as Record<string, DoctorCheck>;

describe("doctor parsing", () => {
  test("versions", () => {
    assert.equal(parseVersion("uv 0.11.32 (x86_64)"), "0.11.32");
    assert.equal(parseVersion("Python 3.12"), "3.12");
    assert.equal(parseVersion("no digits"), null);
  });

  test("harness check lines", () => {
    const parsed = parseHarnessCheck(
      [
        "claude: 2.1.283 (Claude Code) | claude.ai, max",
        "codex: codex-cli 0.157.1 | Not logged in",
        "noise line",
      ].join("\r\n"),
    );
    assert.deepEqual(parsed.claude, { state: "ok", version: "2.1.283", detail: "logged in: claude.ai, max" });
    assert.deepEqual(parsed.codex, { state: "warn", version: "0.157.1", detail: "installed, not logged in" });
    const missing = parseHarnessCheck("claude: `claude` was not found on PATH; install it or set OS_HARNESS_CLAUDE.");
    assert.equal(missing.claude?.state, "missing");
    assert.equal(parseHarnessCheck("codex: could not start codex: [WinError 5]").codex?.state, "error");
    assert.equal(parseHarnessCheck("claude: 1.0 | not logged in").claude?.state, "warn");
  });
});

describe("runDoctor", () => {
  const base = {
    workspace: "/w",
    workspaceProblem: null,
    python: UV_PYTHON,
    uvPath: "/bin/uv",
    gitPath: "/usr/bin/git",
    template: true,
    identityCwd: USER_DATA,
    now: () => new Date("2026-10-10T00:00:00Z"),
  };

  test("a healthy machine with one logged-in agent is ready", async () => {
    const report = await runDoctor({ ...base, exec: exec(HEALTHY) });
    const checks = byId(report.checks);
    assert.equal(report.ready, true);
    assert.equal(report.at, "2026-10-10T00:00:00.000Z");
    assert.deepEqual(report.checks.map((c) => c.id), ["workspace", "uv", "python", "git", "ident", "claude", "codex"]);
    assert.equal(checks.python!.version, "3.12.7");
    assert.equal(checks.claude!.state, "ok");
    assert.equal(checks.codex!.state, "missing");
    assert.ok(checks.codex!.help!.startsWith("https://"));
    assert.deepEqual(report.newWorkspace, { ready: true, blocker: null, gitVersion: "2.47.1" });
  });

  test("git --version runs with the Code view's Git environment, the other probes with the children's", async () => {
    const seen: Record<string, NodeJS.ProcessEnv | undefined> = {};
    const inherited = { PATH: "/bin", HOME: "/h", DYLD_INSERT_LIBRARIES: "/x.dylib", DEVELOPER_DIR: "/x", xcrun_db: "/x", GIT_DIR: "/g" };
    const answers = exec(HEALTHY);
    const recording: Exec = (command, options) => {
      seen[command.join(" ")] = options.env ? options.env(inherited) : undefined;
      return answers(command, options);
    };
    await runDoctor({ ...base, exec: recording });
    const git = seen["/usr/bin/git --version"];
    assert.ok(git !== undefined, "git --version ran with the inherited environment");
    assert.deepEqual(Object.keys(git).filter((k) => !k.startsWith("GIT_")).sort(), ["HOME", "PATH"]);
    assert.equal(git.GIT_DIR, undefined);
    assert.equal(seen["/bin/uv --version"], undefined, "uv's probe is unchanged");
    assert.equal(seen["/bin/uv run -- python --version"], undefined, "the Python probe is unchanged");
  });

  test("the harness check runs in the workspace with the chosen Python", async () => {
    const e = exec(HEALTHY);
    await runDoctor({ ...base, exec: e });
    assert.ok(e.calls.includes("/bin/uv run -- python os-harness/harness.py check"));
  });

  test("before a workspace is open: no Folder row, and the agents are neutral, checked once one is", async () => {
    const e = exec(HEALTHY);
    const report = await runDoctor({ ...base, workspace: null, workspaceProblem: "/x is not a Research OS folder", exec: e });
    const checks = byId(report.checks);
    assert.deepEqual(report.checks.map((c) => c.id), ["uv", "python", "git", "ident", "claude", "codex"]);
    for (const id of ["claude", "codex"]) {
      assert.equal(checks[id]!.state, "later", id);
      assert.ok(checks[id]!.help, `${id} keeps its install link`);
    }
    assert.ok(!e.calls.some((call) => call.includes("harness.py")), "no agent is asked");
  });

  test("before a workspace is open, uv answers for the template's pinned Python, and nothing runs it", async () => {
    const e = exec(HEALTHY);
    const report = await runDoctor({ ...base, workspace: null, python: { kind: "uv", prefix: ["/bin/uv", "run", "--no-project", "--python", "3.12", "--", "python"], detail: "uv with Python 3.12 (.python-version)" }, exec: e });
    const python = byId(report.checks).python!;
    assert.equal(python.state, "ok");
    assert.equal(python.version, null);
    assert.equal(python.detail, "uv with Python 3.12 (.python-version)");
    assert.ok(!e.calls.some((call) => call.includes(" run ")), `no uv run: ${e.calls.join(" | ")}`);
  });

  test("an old Python is an error even though it runs", async () => {
    const report = await runDoctor({ ...base, exec: exec({ ...HEALTHY, "/bin/uv run -- python --version": { code: 0, stdout: "Python 3.10.4" } }) });
    const python = report.checks.find((c) => c.id === "python")!;
    assert.equal(python.state, "error");
    assert.equal(report.ready, false);
  });

  test("no uv, no Python, no git", async () => {
    const report = await runDoctor({
      ...base,
      python: { kind: "none", prefix: null, detail: "uv not found and no Python 3.11+ on PATH" },
      uvPath: null,
      gitPath: null,
      exec: exec({}),
    });
    const states = Object.fromEntries(report.checks.map((c) => [c.id, c.state]));
    assert.deepEqual(states, { workspace: "ok", uv: "warn", python: "missing", git: "missing", ident: "needsgit", claude: "error", codex: "error" });
    assert.equal(byId(report.checks).python!.help, "https://docs.astral.sh/uv/getting-started/installation/", "the Python row links to uv's installation page");
    assert.equal(report.ready, false);
  });

  test("a probe that cannot start is a failed check, not a failed report", async () => {
    const report = await runDoctor({ ...base, exec: exec({ ...HEALTHY, "/bin/uv --version": new Error("spawn /bin/uv EACCES") }) });
    const uv = report.checks.find((c) => c.id === "uv")!;
    assert.equal(uv.state, "error");
    assert.match(uv.detail, /EACCES/);
  });

  test("harness check output that names no agent is reported as is", async () => {
    const report = await runDoctor({ ...base, exec: exec({ ...HEALTHY, "/bin/uv run -- python os-harness/harness.py check": { code: 2, stderr: "SyntaxError: bad" } }) });
    assert.match(report.checks.find((c) => c.id === "claude")!.detail, /SyntaxError/);
  });
});

describe("runDoctor: Git, required from 2.45", () => {
  const base = { workspace: "/w", workspaceProblem: null, python: UV_PYTHON, uvPath: "/bin/uv", gitPath: "/usr/bin/git", template: true, identityCwd: USER_DATA };

  test("Git is required: without it the row is missing, says what Git is needed for, and nothing is ready", async () => {
    const before = await runDoctor({ ...base, workspace: null, gitPath: null, exec: exec(HEALTHY) });
    const git = byId(before.checks).git!;
    assert.deepEqual({ state: git.state, required: git.required, detail: git.detail }, { state: "missing", required: true, detail: WORDS.gitRow });
    assert.equal(before.ready, false, "before a workspace is open");
    assert.equal((await runDoctor({ ...base, gitPath: null, exec: exec(HEALTHY) })).ready, false, "with one open");
    const found = byId((await runDoctor({ ...base, exec: exec(HEALTHY) })).checks).git!;
    assert.deepEqual({ state: found.state, required: found.required, detail: found.detail, path: found.path }, { state: "ok", required: true, detail: WORDS.gitRow, path: "/usr/bin/git" });
  });

  test("Git below 2.45 is an error with its version, and not ready; 2.45 itself is ok", async () => {
    const old = await runDoctor({ ...base, exec: exec({ ...HEALTHY, "/usr/bin/git --version": { code: 0, stdout: "git version 2.44.2\n" } }) });
    const git = byId(old.checks).git!;
    assert.deepEqual({ state: git.state, version: git.version }, { state: "error", version: "2.44.2" });
    assert.equal(old.ready, false);
    const floor = await runDoctor({ ...base, exec: exec({ ...HEALTHY, "/usr/bin/git --version": { code: 0, stdout: "git version 2.45.0\n" } }) });
    assert.equal(byId(floor.checks).git!.state, "ok");
    assert.equal(floor.ready, true);
  });
});

describe("runDoctor: the Git name and email, read and never written", () => {
  const base = { workspace: "/w", workspaceProblem: null, python: UV_PYTHON, uvPath: "/bin/uv", gitPath: "/usr/bin/git", template: true, identityCwd: USER_DATA };
  const ident = async (answers: Record<string, { code: number; stdout?: string; stderr?: string }>, more: Partial<Parameters<typeof runDoctor>[0]> = {}) => {
    const e = exec({ ...HEALTHY, ...answers });
    const report = await runDoctor({ ...base, ...more, exec: e });
    return { row: byId(report.checks).ident!, calls: e.calls };
  };

  test("both set: ok, with the name and the email", async () => {
    const { row } = await ident({});
    assert.deepEqual({ state: row.state, required: row.required, label: row.label, detail: row.detail }, { state: "ok", required: false, label: WORDS.identLabel, detail: "Your Name\nyou@example.com" });
  });

  test("one of the two missing: not set", async () => {
    assert.equal((await ident({ [EMAIL]: { code: 1 } })).row.state, "notset");
    assert.equal((await ident({ [NAME]: { code: 1 } })).row.state, "notset");
    assert.equal((await ident({ [NAME]: { code: 0, stdout: "  \n" } })).row.state, "notset", "a blank name is no name");
  });

  test("neither set: not set", async () => {
    const { row } = await ident({ [NAME]: { code: 1 }, [EMAIL]: { code: 1 } });
    assert.deepEqual({ state: row.state, detail: row.detail }, { state: "notset", detail: "" });
  });

  test("without Git: needs Git, and nothing runs", async () => {
    const { row, calls } = await ident({}, { gitPath: null });
    assert.deepEqual({ state: row.state, detail: row.detail }, { state: "needsgit", detail: WORDS.identNeedsGit });
    assert.ok(!calls.some((call) => call.includes(" config ")));
  });

  test("a value past the read's cap is cut there and its start shown; the cap is on stdout and stderr", async () => {
    const options: { maxOutputBytes?: number; maxErrorBytes?: number }[] = [];
    const answers = exec({ ...HEALTHY, [NAME]: { code: -1, stdout: "N".repeat(IDENTITY_OUTPUT_CAP), truncated: true } });
    const recording: Exec = (command, runOptions) => {
      if (command.includes("config")) options.push({ maxOutputBytes: runOptions.maxOutputBytes, maxErrorBytes: runOptions.maxErrorBytes });
      return answers(command, runOptions);
    };
    const row = byId((await runDoctor({ ...base, exec: recording })).checks).ident!;
    assert.equal(row.state, "ok");
    assert.equal(row.detail, `${"N".repeat(200)}\nyou@example.com`);
    assert.deepEqual(options, [
      { maxOutputBytes: IDENTITY_OUTPUT_CAP, maxErrorBytes: IDENTITY_OUTPUT_CAP },
      { maxOutputBytes: IDENTITY_OUTPUT_CAP, maxErrorBytes: IDENTITY_OUTPUT_CAP },
    ]);
  });

  test("a read that fails, or times out, is an error with Git's own words, and leaves no folder of its own", async () => {
    const { row } = await ident({ [NAME]: { code: 128, stderr: "fatal: bad config line 3 in file ~/.gitconfig\n" } });
    assert.equal(row.state, "error");
    assert.match(row.detail, /bad config line/);
    assert.deepEqual(leftovers(), []);
    const timedOut = await ident({ [EMAIL]: { code: -1, stderr: "\n[timed out after 10 s]" } });
    assert.equal(timedOut.row.state, "error");
    assert.deepEqual(leftovers(), []);
  });

  test("controls in a value are removed before it leaves the main process; a value of controls alone is not set", async () => {
    // One value per class: C0 controls; DEL and C1 controls; the bidirectional controls.
    const c0 = await ident({ [NAME]: { code: 0, stdout: "A\u0000l\u0001i\u001bc\u001fe\n" }, [EMAIL]: { code: 0, stdout: "a\u0007@example.invalid\n" } });
    assert.equal(c0.row.detail, "Alice\na@example.invalid");
    const c1 = await ident({ [NAME]: { code: 0, stdout: "B\u007fo\u0080b\u0085b\u009fy\n" } });
    assert.equal(c1.row.detail, "Bobby\nyou@example.com");
    const bidi = await ident({ [NAME]: { code: 0, stdout: "\u202eE\u061cv\u200ea\u200fl\u202a\u202b\u202c\u202d\u2066\u2067\u2068\u2069\n" } });
    assert.equal(bidi.row.detail, "Eval\nyou@example.com");
    const only = await ident({ [NAME]: { code: 0, stdout: "\u202e\u0007\u0085\n" } });
    assert.equal(only.row.state, "notset", "nothing but controls is no name");
  });

  test("the command: --no-pager, no scope, in a new empty folder inside the app's own folder, removed after, with no GIT_* of the person's, no system configuration, trace2 off, and the app's folder as Git's ceiling", async () => {
    const seen: { command: string; cwd: string | undefined; env: NodeJS.ProcessEnv | undefined; there: string[] }[] = [];
    const inherited = { PATH: "/bin", HOME: "/h", XDG_CONFIG_HOME: "/h/.config", GIT_CONFIG_GLOBAL: "/elsewhere", GIT_CONFIG_PARAMETERS: "'core.pager=x'", GIT_EXEC_PATH: "/x", DYLD_INSERT_LIBRARIES: "/x.dylib" };
    const answers = exec(HEALTHY);
    const recording: Exec = (command, options) => {
      if (command.includes("config")) {
        seen.push({ command: command.join(" "), cwd: options.cwd, env: options.env ? options.env(inherited) : undefined, there: options.cwd ? readdirSync(options.cwd) : ["?"] });
      }
      return answers(command, options);
    };
    await runDoctor({ ...base, exec: recording });
    assert.deepEqual(seen.map((s) => s.command).sort(), [EMAIL, NAME]);
    for (const { cwd, env, there } of seen) {
      assert.equal(dirname(cwd!), USER_DATA, "a folder directly inside the app's own folder");
      assert.ok(basename(cwd!).startsWith(IDENTITY_FOLDER_PREFIX));
      assert.deepEqual(there, [], "an empty folder");
      assert.deepEqual(env, {
        PATH: "/bin",
        HOME: "/h",
        XDG_CONFIG_HOME: "/h/.config",
        GIT_CONFIG_NOSYSTEM: "1",
        GIT_TRACE2: "0",
        GIT_TRACE2_EVENT: "0",
        GIT_TRACE2_PERF: "0",
        GIT_CEILING_DIRECTORIES: USER_DATA,
      });
    }
    assert.equal(seen[0]!.cwd, seen[1]!.cwd, "one folder for the two reads");
    assert.deepEqual(leftovers(), [], "removed after the read");
  });

  test("a real Git does not read a repository planted in the app's own folder", { timeout: 60_000 }, async () => {
    const root = tempTree();
    const home = join(root, "home");
    const appData = join(root, "userData");
    mkdirSync(home);
    writeFileSync(join(home, ".gitconfig"), "[user]\n\tname = Test Name\n\temail = test@example.invalid\n");
    // A repository in the app's folder itself (as files: no Git command writes it), with a name and email of its own.
    for (const dir of ["objects", "refs/heads"]) mkdirSync(join(appData, ".git", dir), { recursive: true });
    writeFileSync(join(appData, ".git", "HEAD"), "ref: refs/heads/main\n");
    writeFileSync(join(appData, ".git", "config"), "[core]\n\trepositoryformatversion = 0\n\tbare = false\n[user]\n\tname = Planted Name\n\temail = planted@example.invalid\n");
    const env: NodeJS.ProcessEnv = { ...process.env, HOME: home, USERPROFILE: home, XDG_CONFIG_HOME: join(home, ".config") };
    const git = await findGit({ env, probe: runnerProbe(processRunner(env), root) });
    assert.ok(git, "this test needs Git on PATH (never the macOS shim)");
    const real = processRunner(env);
    const fakes = exec(HEALTHY);
    const report = await runDoctor({ ...base, gitPath: git, identityCwd: appData, exec: (command, options) => (command[0] === git ? real(command, options) : fakes(command, options)) });
    const row = byId(report.checks).ident!;
    assert.deepEqual({ state: row.state, detail: row.detail }, { state: "ok", detail: "Test Name\ntest@example.invalid" }, "the person's own, not the planted repository's");
    assert.deepEqual(readdirSync(appData).filter((name) => name.startsWith(IDENTITY_FOLDER_PREFIX)), [], "the read's folder is gone");
  });

  test("a real Git reads them from a throwaway home; a hostile configuration there runs nothing and writes no trace", { timeout: 60_000 }, async () => {
    const root = tempTree();
    const marks = join(root, "marks");
    const home = join(root, "home");
    const appData = join(root, "userData");
    for (const dir of [marks, home, appData, join(root, "hooks")]) mkdirSync(dir, { recursive: true });
    // Git reads a backslash in its configuration as an escape: every path written there uses forward slashes.
    const slash = (path: string) => path.split("\\").join("/");
    const touch = (name: string) => `touch ${slash(join(marks, name))}`;
    writeFileSync(
      join(home, ".gitconfig"),
      [
        "[user]",
        "\tname = Test Name",
        "[core]",
        `\tpager = ${touch("pager")}`,
        `\tfsmonitor = ${touch("fsmonitor")}`,
        `\thooksPath = ${slash(join(root, "hooks"))}`,
        `\tsshCommand = ${touch("ssh")}`,
        `\teditor = ${touch("editor")}`,
        "[alias]",
        `\tconfig = !${touch("alias")}`,
        "[pager]",
        `\tconfig = ${touch("pager-config")}`,
        "[credential]",
        `\thelper = !${touch("credential")}`,
        "[trace2]",
        `\teventTarget = ${slash(join(marks, "trace2-event"))}`,
        `\tnormalTarget = ${slash(join(marks, "trace2-normal"))}`,
        `\tperfTarget = ${slash(join(marks, "trace2-perf"))}`,
        "[include]",
        `\tpath = ${slash(join(root, "included.gitconfig"))}`,
        "",
      ].join("\n"),
    );
    writeFileSync(join(root, "included.gitconfig"), "[user]\n\temail = test@example.invalid\n");
    // The children's environment with this test's home: never the real global configuration.
    const env: NodeJS.ProcessEnv = { ...process.env, HOME: home, USERPROFILE: home, XDG_CONFIG_HOME: join(home, ".config") };
    const git = await findGit({ env, probe: runnerProbe(processRunner(env), root) });
    assert.ok(git, "this test needs Git on PATH (never the macOS shim)");
    const real = processRunner(env);
    const fakes = exec(HEALTHY);
    const report = await runDoctor({
      ...base,
      gitPath: git,
      identityCwd: appData,
      exec: (command, options) => (command[0] === git ? real(command, options) : fakes(command, options)),
    });
    const row = byId(report.checks).ident!;
    assert.deepEqual({ state: row.state, detail: row.detail }, { state: "ok", detail: "Test Name\ntest@example.invalid" }, "the include is followed, as a commit would follow it");
    assert.deepEqual(readdirSync(marks), [], "nothing the configuration names ran or was written");
    assert.equal(existsSync(join(appData, ".git")), false);
  });
});

describe("runDoctor: ready to make a new workspace", () => {
  const base = { workspace: null, workspaceProblem: null, python: UV_PYTHON, uvPath: "/bin/uv", gitPath: "/usr/bin/git", template: true, identityCwd: USER_DATA };

  test("uv, Git 2.45 or later, and the template: ready, with nothing run against the pin", async () => {
    const report = await runDoctor({ ...base, exec: exec(HEALTHY) });
    assert.deepEqual(report.newWorkspace, { ready: true, blocker: null, gitVersion: "2.47.1" });
    assert.equal(report.ready, true, "before a workspace is open: uv or Python, and Git");
  });

  test("no uv and a system Python 3.11: ready to open a workspace, not to make one (old-python)", async () => {
    const report = await runDoctor({ ...base, python: SYSTEM_PYTHON, uvPath: null, exec: exec({ ...HEALTHY, "/usr/local/bin/python3 --version": { code: 0, stdout: "Python 3.11.9\n" } }) });
    assert.equal(report.ready, true);
    assert.deepEqual(report.newWorkspace, { ready: false, blocker: "old-python", gitVersion: "2.47.1" });
    const recent = await runDoctor({ ...base, python: SYSTEM_PYTHON, uvPath: null, exec: exec({ ...HEALTHY, "/usr/local/bin/python3 --version": { code: 0, stdout: "Python 3.12.1\n" } }) });
    assert.equal(recent.newWorkspace.ready, true);
  });

  test("the app's template missing: ready to open a workspace, not to make one (no-template)", async () => {
    const report = await runDoctor({ ...base, template: false, exec: exec(HEALTHY) });
    assert.equal(report.ready, true);
    assert.deepEqual(report.newWorkspace, { ready: false, blocker: "no-template", gitVersion: "2.47.1" });
  });

  test("Git below 2.45 blocks both, and New workspace names the version; no Git blocks both", async () => {
    const old = await runDoctor({ ...base, exec: exec({ ...HEALTHY, "/usr/bin/git --version": { code: 0, stdout: "git version 2.39.5\n" } }) });
    assert.equal(old.ready, false);
    assert.deepEqual(old.newWorkspace, { ready: false, blocker: "git-too-old", gitVersion: "2.39.5" });
    const none = await runDoctor({ ...base, gitPath: null, exec: exec(HEALTHY) });
    assert.equal(none.ready, false);
    assert.equal(none.newWorkspace.blocker, "no-git");
  });

  test("a Git that will not say its version: its row is an error, and New workspace is not offered (git-unreadable)", async () => {
    for (const answer of [{ code: 0, stdout: "no version here\n" }, { code: 1, stderr: "fatal: broken\n" }]) {
      const report = await runDoctor({ ...base, exec: exec({ ...HEALTHY, "/usr/bin/git --version": answer }) });
      assert.equal(byId(report.checks).git!.state, "error");
      assert.equal(report.ready, false);
      assert.deepEqual(report.newWorkspace, { ready: false, blocker: "git-unreadable", gitVersion: null });
    }
  });

  test("no uv and no Python blocks both (no-python), and that comes first", async () => {
    const report = await runDoctor({ ...base, python: { kind: "none", prefix: null, detail: "uv not found and no Python 3.11+ on PATH" }, uvPath: null, gitPath: null, template: false, exec: exec({}) });
    assert.equal(report.ready, false);
    assert.equal(report.newWorkspace.blocker, "no-python");
  });

  test("with a workspace open, ready also needs the folder and one logged-in agent", async () => {
    const open = { ...base, workspace: "/w" };
    assert.equal((await runDoctor({ ...open, exec: exec(HEALTHY) })).ready, true);
    const noAgent = await runDoctor({ ...open, exec: exec({ ...HEALTHY, "/bin/uv run -- python os-harness/harness.py check": { code: 1, stdout: "claude: `claude` was not found on PATH\ncodex: `codex` was not found on PATH\n" } }) });
    assert.equal(noAgent.ready, false);
  });
});
