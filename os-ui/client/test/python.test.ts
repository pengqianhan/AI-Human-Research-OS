import assert from "node:assert/strict";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, test } from "node:test";
import { processRunner, withoutProgramChoosers } from "../../frontend/server/process.ts";
import { choosePython, isRecentPython, isStoreAlias, isXcodeStub, pinnedVersion, runnerProbe, which } from "../src/main/python.ts";
import type { Probe } from "../src/main/python.ts";
import { tempTree } from "./helpers.ts";

const has = (...files: string[]) => (file: string) => files.includes(file);
const answers = (table: Record<string, { code: number; output: string }>): Probe & { calls: string[][] } => {
  const calls: string[][] = [];
  const probe = (async (command: string[]) => {
    calls.push(command);
    const answer = table[command.join(" ")] ?? { code: 127, output: "not found" };
    return { ...answer, stdout: answer.output };
  }) as Probe & { calls: string[][] };
  probe.calls = calls;
  return probe;
};

describe("which", () => {
  test("POSIX: first match on PATH", () => {
    assert.equal(which("uv", "/a:/b:/c", "linux", has("/b/uv", "/c/uv")), "/b/uv");
    assert.equal(which("uv", "/a::/b", "darwin", has()), null);
  });

  test("Windows: only .com/.exe, which spawn() can run, in PATH order", () => {
    const exists = has("C:\\tools\\uv.exe", "C:\\npm\\claude.cmd", "C:\\shims\\uv.bat");
    assert.equal(which("uv", "C:\\none;C:\\tools", "win32", exists), "C:\\tools\\uv.exe");
    assert.equal(which("uv", "C:\\shims;C:\\tools", "win32", exists), "C:\\tools\\uv.exe", "a .bat shim earlier on PATH is skipped");
    assert.equal(which("claude", "C:\\npm", "win32", exists), null, "a .cmd shim is not runnable without a shell");
    assert.equal(which("uv.exe", "C:\\tools", "win32", exists), "C:\\tools\\uv.exe");
  });

  test("macOS: the shim is never the answer; where it is the first match there is no such program", () => {
    const shim = (file: string) => file === "/usr/bin/python3" || file === "/usr/bin/git" || file === "/opt/link/python3";
    const exists = has("/usr/bin/python3", "/usr/bin/git", "/opt/link/python3", "/opt/homebrew/bin/python3");
    assert.equal(which("python3", "/usr/bin:/opt/homebrew/bin", "darwin", exists, undefined, shim), null);
    assert.equal(which("python3", "/opt/link:/opt/homebrew/bin", "darwin", exists, undefined, shim), null, "a link to the shim is the shim");
    assert.equal(which("git", "/usr/bin", "darwin", exists, undefined, shim), null);
    assert.equal(which("python3", "/opt/homebrew/bin:/usr/bin", "darwin", exists, undefined, shim), "/opt/homebrew/bin/python3");
    // Linux and Windows have no shim: the same PATH answers as before.
    assert.equal(which("python3", "/usr/bin:/opt/homebrew/bin", "linux", exists), "/usr/bin/python3");
  });
});

describe("python choice", () => {
  const repo = tempTree({ ".python-version": "3.12\n" });

  test("pinned version", () => {
    assert.equal(pinnedVersion(repo), "3.12");
    assert.equal(pinnedVersion(tempTree()), null);
  });

  test("uv with the pinned interpreter wins, without probing", async () => {
    const probe = answers({});
    const choice = await choosePython({ repoRoot: repo, path: "/opt/bin:/usr/bin", platform: "linux", exists: has("/opt/bin/uv", "/usr/bin/python3"), probe });
    assert.equal(choice.kind, "uv");
    assert.deepEqual(choice.prefix, ["/opt/bin/uv", "run", "--no-project", "--python", "3.12", "--", "python"]);
    assert.equal(probe.calls.length, 0);
  });

  test("uv without a pin uses its default interpreter", async () => {
    const choice = await choosePython({ repoRoot: repo, path: "/b", platform: "linux", exists: has("/b/uv"), probe: answers({}), version: null });
    assert.deepEqual(choice.prefix, ["/b/uv", "run", "--no-project", "--", "python"]);
  });

  test("without uv: the first Python that runs and is ≥ 3.11", async () => {
    const probe = answers({
      "/usr/bin/python3 --version": { code: 0, output: "Python 3.9.6\n" },
      "/usr/local/bin/python --version": { code: 0, output: "Python 3.12.1\n" },
    });
    const choice = await choosePython({
      repoRoot: repo,
      path: "/usr/bin:/usr/local/bin",
      platform: "linux",
      exists: has("/usr/bin/python3", "/usr/local/bin/python"),
      probe,
    });
    assert.equal(choice.kind, "python");
    assert.deepEqual(choice.prefix, ["/usr/local/bin/python"]);
  });

  test("Windows: py -3 first, Store aliases skipped", async () => {
    const probe = answers({ "C:\\py\\py.exe -3 --version": { code: 0, output: "Python 3.13.0" } });
    const store = "C:\\Users\\u\\AppData\\Local\\Microsoft\\WindowsApps";
    const choice = await choosePython({
      repoRoot: repo,
      path: `${store};C:\\py`,
      platform: "win32",
      exists: has(`${store}\\python.exe`, "C:\\py\\py.exe"),
      probe,
    });
    assert.deepEqual(choice.prefix, ["C:\\py\\py.exe", "-3"]);
    assert.ok(!probe.calls.some((c) => c[0]!.includes("WindowsApps")));
  });

  test("macOS without Command Line Tools: /usr/bin/python3 is never run", async () => {
    // The stub check, now a second layer: it would ask xcode-select for a /usr/bin program that were not the shim.
    const probe = answers({ "/usr/bin/xcode-select -p": { code: 2, output: "error: unable to get active developer directory" } });
    const choice = await choosePython({ repoRoot: repo, path: "/usr/bin", platform: "darwin", exists: has("/usr/bin/python3"), probe, isShim: () => false });
    assert.equal(choice.kind, "none");
    assert.deepEqual(probe.calls, [["/usr/bin/xcode-select", "-p"]]);
  });

  test("macOS: the /usr/bin/python3 shim is never probed, and nothing is put in its place", async () => {
    const shim = (file: string) => file === "/usr/bin/python3";
    // The Command Line Tools are there (xcode-select answers), so the stub check would not skip the shim.
    const probe = answers({
      "/usr/bin/xcode-select -p": { code: 0, output: "/Library/Developer/CommandLineTools\n" },
      "/usr/bin/python3 --version": { code: 0, output: "Python 3.12.1" },
      "/opt/homebrew/bin/python --version": { code: 0, output: "Python 3.13.1" },
    });
    const choice = await choosePython({ repoRoot: repo, path: "/usr/bin:/opt/homebrew/bin", platform: "darwin", exists: has("/usr/bin/python3", "/opt/homebrew/bin/python"), probe, isShim: shim });
    assert.deepEqual(choice.prefix, ["/opt/homebrew/bin/python"], "the next candidate, python, is taken");
    assert.ok(!probe.calls.some((c) => c[0] === "/usr/bin/python3"), "the shim was probed");
    const none = await choosePython({ repoRoot: repo, path: "/usr/bin", platform: "darwin", exists: has("/usr/bin/python3"), probe: answers({}), isShim: shim });
    assert.equal(none.kind, "none");
    assert.equal(none.detail, "uv not found and no Python 3.11+ on PATH");
    // Linux, the same files: /usr/bin/python3 is probed and taken, as before.
    const linux = await choosePython({ repoRoot: repo, path: "/usr/bin:/opt/homebrew/bin", platform: "linux", exists: has("/usr/bin/python3", "/opt/homebrew/bin/python"), probe });
    assert.deepEqual(linux.prefix, ["/usr/bin/python3"]);
  });

  test("nothing usable names what was tried", async () => {
    const probe = answers({ "/usr/bin/python3 --version": { code: 0, output: "Python 3.8.10" } });
    const choice = await choosePython({ repoRoot: repo, path: "/usr/bin", platform: "linux", exists: has("/usr/bin/python3"), probe });
    assert.equal(choice.kind, "none");
    assert.equal(choice.prefix, null);
    assert.match(choice.detail, /3\.8\.10/);
  });

  test("helpers", async () => {
    assert.equal(isRecentPython("Python 3.11.0"), true);
    assert.equal(isRecentPython("Python 3.10.12"), false);
    assert.equal(isRecentPython("Python 4.0"), true);
    assert.equal(isRecentPython("Python was not found"), false);
    assert.equal(isStoreAlias("C:\\Users\\u\\AppData\\Local\\Microsoft\\WindowsApps\\python.exe"), true);
    assert.equal(isStoreAlias("C:\\Python312\\python.exe"), false);
    assert.equal(await isXcodeStub("/opt/homebrew/bin/git", "darwin", answers({})), false);
    assert.equal(await isXcodeStub("/usr/bin/git", "linux", answers({})), false);
    assert.equal(await isXcodeStub("/usr/bin/git", "darwin", answers({ "/usr/bin/xcode-select -p": { code: 0, output: "/Library/Developer/CommandLineTools" } })), false);
  });
});

describe("the client's probe", () => {
  test("stdout apart from stderr; options.env edits the runner's environment (DEVELOPER_DIR dropped); a failure is answered, never thrown", async () => {
    // This Node by full path, printing what findGit reads: the variable xcode-select would print instead of its link.
    const script = "process.stdout.write(String(process.env.DEVELOPER_DIR)); process.stderr.write('!')";
    const probe = runnerProbe(processRunner({ ...process.env, DEVELOPER_DIR: "/chosen" }), tmpdir());
    assert.deepEqual(await probe([process.execPath, "-e", script]), { code: 0, output: "/chosen!", stdout: "/chosen" });
    assert.deepEqual(await probe([process.execPath, "-e", script], { env: withoutProgramChoosers }), { code: 0, output: "undefined!", stdout: "undefined" });
    const missing = await probe([join(tmpdir(), "os-ui-no-such-program")]);
    assert.equal(missing.code, -1);
    assert.equal(missing.stdout, "");
  });
});
