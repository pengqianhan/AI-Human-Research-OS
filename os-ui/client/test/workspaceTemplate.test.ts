// scripts/workspace-template.ts, the assembler: the manifest's path rules hold before anything is copied.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, posix, win32 } from "node:path";
import { after, describe, test } from "node:test";
import { BuildError, REPO, TEMPLATE, assemble, fromEmptyFolder, liesInside, pathProblem, pinnedPython, runCommand, templateSources, tools, uvEnvironment, uvPython } from "../scripts/workspace-template.ts";

const roots: string[] = [];
after(() => {
  for (const root of roots) rmSync(root, { recursive: true, force: true });
});

function folder(): string {
  const root = mkdtempSync(join(tmpdir(), "assemble-"));
  roots.push(root);
  return root;
}

function write(root: string, rel: string, data: string): void {
  mkdirSync(dirname(join(root, ...rel.split("/"))), { recursive: true });
  writeFileSync(join(root, ...rel.split("/")), data);
}

/** A source with the template's script and manifest, `copies` named in it and each written. */
function source(copies: string[]): string {
  const root = folder();
  const box = join(root, "source");
  write(box, `${TEMPLATE}/new_workspace.py`, "print('x')\n");
  for (const rel of copies) if (!rel.startsWith("../") && !rel.startsWith("/")) write(box, rel, "copy\n");
  write(root, "m-outside.txt", "outside the source\n");
  return box;
}

const manifest = (copies: string[]) => ({ copies: { files: copies }, stubs: { files: {} }, example: { name: "x", bundle: `${TEMPLATE}/x.bundle`, copies: {}, stubs: {} } });

describe("the assembler's path rules", () => {
  test("an example's copy is assembled from its source in the template folder, not from its place in a workspace (PR 9)", () => {
    const m = { ...manifest(["a.txt"]), example: { name: "x", bundle: `${TEMPLATE}/x.bundle`, copies: { "ideas/x-idea.md": "examples/x-idea.md" }, stubs: { "ideas/index.md": "stubs/example/ideas/index.md" } } };
    const sources = templateSources(m);
    assert.ok(sources.includes(`${TEMPLATE}/examples/x-idea.md`), sources.join(", "));
    assert.ok(!sources.includes("ideas/x-idea.md"), sources.join(", "));
    const box = source(["a.txt", `${TEMPLATE}/manifest.json`, `${TEMPLATE}/examples/x-idea.md`, `${TEMPLATE}/stubs/example/ideas/index.md`]);
    const dest = join(dirname(box), "out", "workspace-template");
    assert.deepEqual(assemble(box, dest, m), sources);
    assert.equal(existsSync(join(dest, ...`${TEMPLATE}/examples/x-idea.md`.split("/"))), true);
    assert.equal(existsSync(join(dest, "ideas")), false);
  });

  test("a path that leaves the source is refused before anything is copied", () => {
    const box = source(["a.txt", "../m-outside.txt"]);
    const dest = join(dirname(box), "out", "workspace-template");
    assert.throws(() => assemble(box, dest, manifest(["a.txt", "../m-outside.txt"])), (error: unknown) => error instanceof BuildError && /"\.\.\/m-outside\.txt" is not a path the manifest may name \(dotdot\)/.test(error.message));
    assert.equal(existsSync(dest), false, "something was copied before the refusal");
    assert.deepEqual(readdirSync(dirname(box)).sort(), ["m-outside.txt", "source"]);
  });

  test("uv is started with no download, no uv configuration read, -I and -B, from a new empty folder outside the checkout, removed after (U8, W6)", () => {
    const argv = uvPython("3.12");
    for (const flag of ["--no-python-downloads", "--no-config", "--no-project"]) assert.ok(argv.includes(flag), flag);
    assert.deepEqual(argv.slice(argv.indexOf("--")), ["--", "python", "-I", "-B"]);
    const seen = fromEmptyFolder((cwd) => {
      assert.deepEqual(readdirSync(cwd), []);
      // Outside by the code's own rule: on Windows the temporary folder may sit on another drive (C:) than the checkout (D:).
      assert.equal(liesInside(realpathSync.native(REPO), realpathSync.native(cwd)), false, cwd);
      return cwd;
    });
    assert.equal(existsSync(seen), false);
  });

  test("inside or outside is decided on real paths: a temporary folder spelled through a link into the checkout is refused", (t) => {
    const checkout = folder();
    mkdirSync(join(checkout, "tmp"));
    const spelled = join(folder(), "tmp-link");
    try {
      symlinkSync(join(checkout, "tmp"), spelled);
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== "EPERM") throw error;
      return void t.skip("this system makes no links");
    }
    const before = { TMPDIR: process.env.TMPDIR, TMP: process.env.TMP, TEMP: process.env.TEMP };
    for (const key of Object.keys(before)) process.env[key] = spelled;
    try {
      assert.equal(tmpdir(), spelled);
      assert.throws(() => fromEmptyFolder(() => 0, checkout), (error: unknown) => error instanceof BuildError && /is inside the checkout/.test(error.message));
    } finally {
      for (const [key, value] of Object.entries(before)) {
        if (value === undefined) delete process.env[key];
        else process.env[key] = value;
      }
    }
  });

  test("the inside rule: another drive is outside, a name that begins with '..' inside is inside", () => {
    assert.equal(liesInside("D:\\a\\repo", "C:\\Users\\RUNNER~1\\AppData\\Local\\Temp\\uv-start-x", win32), false);
    assert.equal(liesInside("D:\\a\\repo", "D:\\a\\repo\\tmp\\uv-start-x", win32), true);
    assert.equal(liesInside("/r/repo", "/r/repo/..x/uv-start-y", posix), true);
    assert.equal(liesInside("/r/repo", "/r/repo-x/uv-start-y", posix), false);
  });

  test("uv is started without VIRTUAL_ENV and CONDA_PREFIX, in any case, and with every other variable, UV_CACHE_DIR among them", () => {
    const env = uvEnvironment({ VIRTUAL_ENV: "/v", CONDA_PREFIX: "/c", Virtual_Env: "/v2", conda_prefix: "/c2", UV_CACHE_DIR: "/cache", UV_PYTHON_INSTALL_DIR: "/py", PATH: "/bin" });
    assert.deepEqual(env, { UV_CACHE_DIR: "/cache", UV_PYTHON_INSTALL_DIR: "/py", PATH: "/bin" });
  });

  test("neither VIRTUAL_ENV nor CONDA_PREFIX naming a Python of the pin chooses the one the build's commands or its tools probe run (3)", () => {
    const pin = pinnedPython(REPO);
    const python = uvPython(pin);
    const venv = join(folder(), "named-venv");
    const made = fromEmptyFolder((cwd) => spawnSync(python[0]!, ["venv", "--no-config", "--python", pin, "--no-python-downloads", venv], { cwd, env: uvEnvironment(), encoding: "utf8" }));
    assert.equal(made.status, 0, made.stderr);
    const script = join(folder(), "prefix.py");
    writeFileSync(script, "import json, sys\nprint(json.dumps({'event': 'prefix', 'prefix': sys.prefix}))\n");
    const before = { VIRTUAL_ENV: process.env.VIRTUAL_ENV, CONDA_PREFIX: process.env.CONDA_PREFIX };
    try {
      for (const key of Object.keys(before)) {
        for (const other of Object.keys(before)) delete process.env[other];
        process.env[key] = venv;
        const run = runCommand(python, script, []);
        assert.equal(run.code, 0, run.failure);
        const prefix = String(run.events[0]?.prefix);
        assert.ok(!prefix.includes("named-venv"), `${key}: the command ran in ${prefix}`);
        const line = tools(python).find((entry) => entry.startsWith("python "));
        assert.ok(line !== undefined && !line.includes("named-venv"), `${key}: the tools probe ran ${line}`);
      }
    } finally {
      for (const [key, value] of Object.entries(before)) {
        if (value === undefined) delete process.env[key];
        else process.env[key] = value;
      }
    }
  });

  test("the rules are new_workspace.py's path_problem, in its order", () => {
    const cases: [string, string | null][] = [
      ["a/b.txt", null],
      ["", "not-a-path"],
      ["a\\b", "not-a-path"],
      ["/etc/passwd", "absolute"],
      ["C:/x", "absolute"],
      ["a/../b", "dotdot"],
      ["a//b", "not-a-path"],
      ["./a", "not-a-path"],
      ["a/caf\u00e9.md", "not-a-name"],
      ["a/b.", "not-a-name"],
      ["a/CON.txt", "not-a-name"],
      ["a/.git/config", "git-path"],
      ["a/.GIT", "git-path"],
    ];
    for (const [rel, want] of cases) assert.equal(pathProblem(rel), want, rel);
  });
});
