import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { describe, test } from "node:test";
import { processRunner, SHIM, withoutProgramChoosers } from "../../frontend/server/process.ts";
import { choosePython, isRecentPython, isStoreAlias, isXcodeStub, managedPythonSwitch, pinnedVersion, runnerProbe, which } from "../src/main/python.ts";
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
    const choice = await choosePython({ repoRoot: repo, env: {}, path: "/opt/bin:/usr/bin", platform: "linux", exists: has("/opt/bin/uv", "/usr/bin/python3"), probe });
    assert.equal(choice.kind, "uv");
    assert.deepEqual(choice.prefix, ["/opt/bin/uv", "run", "--no-project", "--python", "3.12", "--", "python"]);
    assert.equal(probe.calls.length, 0);
  });

  test("uv without a pin uses its default interpreter", async () => {
    const choice = await choosePython({ repoRoot: repo, env: {}, path: "/b", platform: "linux", exists: has("/b/uv"), probe: answers({}), version: null });
    assert.deepEqual(choice.prefix, ["/b/uv", "run", "--no-project", "--", "python"]);
  });

  test("without uv: the first Python that runs and is ≥ 3.11", async () => {
    const probe = answers({
      "/usr/bin/python3 --version": { code: 0, output: "Python 3.9.6\n" },
      "/usr/local/bin/python --version": { code: 0, output: "Python 3.12.1\n" },
    });
    const choice = await choosePython({
      repoRoot: repo,
      env: {},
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
      env: {},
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
    const choice = await choosePython({ repoRoot: repo, env: {}, path: "/usr/bin", platform: "darwin", exists: has("/usr/bin/python3"), probe, isShim: () => false });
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
    const choice = await choosePython({ repoRoot: repo, env: {}, path: "/usr/bin:/opt/homebrew/bin", platform: "darwin", exists: has("/usr/bin/python3", "/opt/homebrew/bin/python"), probe, isShim: shim });
    assert.deepEqual(choice.prefix, ["/opt/homebrew/bin/python"], "the next candidate, python, is taken");
    assert.ok(!probe.calls.some((c) => c[0] === "/usr/bin/python3"), "the shim was probed");
    const none = await choosePython({ repoRoot: repo, env: {}, path: "/usr/bin", platform: "darwin", exists: has("/usr/bin/python3"), probe: answers({}), isShim: shim });
    assert.equal(none.kind, "none");
    assert.equal(none.detail, "uv not found and no Python 3.11+ on PATH");
    // Linux, the same files: /usr/bin/python3 is probed and taken, as before.
    const linux = await choosePython({ repoRoot: repo, env: {}, path: "/usr/bin:/opt/homebrew/bin", platform: "linux", exists: has("/usr/bin/python3", "/opt/homebrew/bin/python"), probe });
    assert.deepEqual(linux.prefix, ["/usr/bin/python3"]);
  });

  test("nothing usable names what was tried", async () => {
    const probe = answers({ "/usr/bin/python3 --version": { code: 0, output: "Python 3.8.10" } });
    const choice = await choosePython({ repoRoot: repo, env: {}, path: "/usr/bin", platform: "linux", exists: has("/usr/bin/python3"), probe });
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

describe("uv kept to the Pythons it installed (rule R)", () => {
  const repo = tempTree({ ".python-version": "3.12\n" });
  const UV = ["/opt/bin/uv", "run", "--no-project"];
  const pick = async (platform: NodeJS.Platform, env: NodeJS.ProcessEnv, version: string | null) =>
    choosePython({ repoRoot: repo, env, path: platform === "win32" ? "C:\\uv" : "/opt/bin", platform, exists: has("/opt/bin/uv", "C:\\uv\\uv.exe"), probe: answers({}), version });

  test("macOS: --managed-python, or --python-preference only-managed where UV_PYTHON_PREFERENCE is present, pinned or not", async () => {
    const managed = ["--managed-python"];
    const only = ["--python-preference", "only-managed"];
    for (const [env, sw] of [
      [{}, managed],
      [{ UV_MANAGED_PYTHON: "1", UV_NO_MANAGED_PYTHON: "1" }, managed],
      [{ UV_PYTHON_PREFERENCE: "only-system" }, only],
      [{ UV_PYTHON_PREFERENCE: "system" }, only],
      [{ UV_PYTHON_PREFERENCE: "" }, only],
    ] as [NodeJS.ProcessEnv, string[]][]) {
      const pinned = await pick("darwin", env, "3.12");
      assert.deepEqual(pinned.prefix, [...UV, ...sw, "--python", "3.12", "--", "python"], JSON.stringify(env));
      assert.equal(pinned.detail, "uv with Python 3.12 (.python-version)");
      const bare = await pick("darwin", env, null);
      assert.deepEqual(bare.prefix, [...UV, ...sw, "--", "python"], JSON.stringify(env));
      assert.equal(bare.detail, "uv with its default Python");
      assert.deepEqual(managedPythonSwitch("darwin", env), sw);
    }
  });

  test("Linux and Windows: the prefix byte for byte as before, whatever the environment", async () => {
    for (const env of [{}, { UV_PYTHON_PREFERENCE: "system" }]) {
      assert.deepEqual((await pick("linux", env, "3.12")).prefix, [...UV, "--python", "3.12", "--", "python"]);
      assert.deepEqual((await pick("linux", env, null)).prefix, [...UV, "--", "python"]);
      assert.deepEqual((await pick("win32", env, "3.12")).prefix, ["C:\\uv\\uv.exe", "run", "--no-project", "--python", "3.12", "--", "python"]);
      assert.deepEqual((await pick("win32", env, null)).prefix, ["C:\\uv\\uv.exe", "run", "--no-project", "--", "python"]);
    }
  });

  test("the switch chosen for an environment matches what reaches a uv child that processRunner starts with it", { skip: process.platform === "win32" ? "a POSIX stand-in for uv" : false }, async () => {
    // A stand-in uv that prints its arguments and whether UV_PYTHON_PREFERENCE reached it. This shows the runner
    // changes nothing the switch is keyed on; that index.ts passes childEnv to both is the e2e's check (a launch
    // with UV_PYTHON_PREFERENCE set, where the wrong switch makes uv refuse its arguments).
    const dir = tempTree();
    const uv = join(dir, "uv");
    writeFileSync(uv, '#!/bin/sh\nprintf "%s\\n" "$*"\nif [ "${UV_PYTHON_PREFERENCE+set}" = set ]; then echo present; else echo absent; fi\n');
    chmodSync(uv, 0o755);
    for (const extra of [{}, { UV_PYTHON_PREFERENCE: "" }, { UV_PYTHON_PREFERENCE: "system" }]) {
      const env: NodeJS.ProcessEnv = { PATH: "/bin", HOME: dir, ...extra };
      const choice = await choosePython({ repoRoot: repo, env, path: dir, platform: "darwin", probe: answers({}), isShim: () => false });
      const done = await processRunner(env)([...choice.prefix!, "one.py"], { cwd: dir });
      const [args, presence] = done.stdout.trim().split("\n");
      assert.equal(args!.includes("--python-preference only-managed"), presence === "present", `${JSON.stringify(extra)}: ${args} / ${presence}`);
      assert.equal(args!.includes("--managed-python"), presence === "absent");
    }
  });

  test("on this Mac, uv with the client's prefix never runs /usr/bin/python3 (a poisoned scratch cache; control: the prefix without the switch)", { skip: macUvSkip() }, async (t) => {
    const root = tempTree();
    const cache = join(root, "xcrun_db");
    const marker = join(root, "marker");
    const planted = join(root, "planted.sh");
    writeFileSync(planted, `#!/bin/sh\necho "$*" >> "${marker}"\nexit 1\n`);
    chmodSync(planted, 0o755);
    for (const d of ["home", "uv-cache", "no-managed"]) mkdirSync(join(root, d));
    writeFileSync(join(root, "one.py"), "import sys\n");
    // The shim itself runs only with xcrun_db naming the scratch cache: once to build it, once as the control.
    const shimEnv = { PATH: "/usr/bin:/bin", HOME: join(root, "home"), xcrun_db: cache };
    spawnSync("/usr/bin/python3", ["--version"], { env: shimEnv });
    if (!existsSync(cache) || !poisonEveryEntry(cache, planted)) return t.skip("the shim made no cache in the format this test rewrites");
    spawnSync("/usr/bin/python3", ["--version"], { env: shimEnv });
    if (!existsSync(marker)) return t.skip("the control did not run the program a poisoned xcrun cache names");
    rmSync(marker);
    const uv = which("uv", process.env.PATH ?? "")!;
    // No uv-managed Python (an empty install folder), no download (UV_OFFLINE), /usr/bin first: uv's search
    // reaches /usr/bin/python3 unless the switch keeps it to the Pythons it installed.
    const base = { PATH: "/usr/bin:/bin:/usr/sbin:/sbin", HOME: join(root, "home"), xcrun_db: cache, UV_OFFLINE: "1",
      UV_CACHE_DIR: join(root, "uv-cache"), UV_PYTHON_INSTALL_DIR: join(root, "no-managed") };
    for (const extra of [{}, { UV_PYTHON_PREFERENCE: "only-system" }]) {
      const env = { ...base, ...extra };
      const choice = await choosePython({ repoRoot: repo, env, path: dirname(uv), platform: "darwin", probe: answers({}) });
      const prefix = choice.prefix!;
      const sw = managedPythonSwitch("darwin", env);
      const control = prefix.filter((_, i) => i < 3 || i >= 3 + sw.length);
      spawnSync(control[0]!, [...control.slice(1), "one.py"], { cwd: root, env, encoding: "utf8" });
      if (!existsSync(marker)) return t.skip(`${JSON.stringify(extra)}: the control (no switch) did not reach /usr/bin/python3 with this uv`);
      rmSync(marker);
      const run = spawnSync(prefix[0]!, [...prefix.slice(1), "one.py"], { cwd: root, env, encoding: "utf8" });
      assert.equal(existsSync(marker), false, `${JSON.stringify(extra)}: uv ran /usr/bin/python3 with ${prefix.join(" ")}`);
      assert.doesNotMatch(run.stderr, /cannot be used with|unexpected argument/, "uv refused its arguments");
    }
  });
});

/** Skips off macOS, where /usr/bin/python3 is not the shim, and where no uv is on PATH. */
function macUvSkip(): string | false {
  if (process.platform !== "darwin") return "only macOS has the /usr/bin/python3 shim";
  if (!existsSync(SHIM) || !existsSync("/usr/bin/python3")) return "no /usr/bin shim on this Mac";
  return which("uv", process.env.PATH ?? "") === null ? "no uv on PATH" : false;
}

/** Rewrites every entry of a scratch xcrun cache to name `program` (codeView.test.ts poisonXcrunCache, for every tool). */
function poisonEveryEntry(path: string, program: string): boolean {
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
  let keys: Buffer[];
  try {
    keys = Array.from({ length: (data.length - 16 - size) / 16 }, (_, i) => at(Number(data.readBigUInt64LE(16 + 16 * i))));
  } catch {
    return false;
  }
  if (keys.length === 0) return false;
  const value = Buffer.from(program);
  const blobs: Buffer[] = [];
  const pairs = Buffer.alloc(16 * keys.length);
  let offset = 0;
  keys.forEach((key, i) => {
    pairs.writeBigUInt64LE(BigInt(offset), 16 * i);
    pairs.writeBigUInt64LE(BigInt(offset + key.length + 1), 16 * i + 8);
    blobs.push(key, Buffer.from([0]), value, Buffer.from([0]));
    offset += key.length + 1 + value.length + 1;
  });
  const header = Buffer.alloc(16);
  header.write("XR1L", 0, "latin1");
  header.writeUInt32LE(version, 4);
  header.writeBigUInt64LE(BigInt(offset), 8);
  writeFileSync(path, Buffer.concat([header, pairs, ...blobs]));
  return true;
}
