// scripts/workspace-template.ts, the assembler: the manifest's path rules hold before anything is copied.
import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, describe, test } from "node:test";
import { BuildError, REPO, TEMPLATE, assemble, fromEmptyFolder, pathProblem, uvPython } from "../scripts/workspace-template.ts";
import { relative } from "node:path";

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

const manifest = (copies: string[]) => ({ copies: { files: copies }, stubs: { files: {} }, example: { name: "x", bundle: `${TEMPLATE}/x.bundle`, copies: [], stubs: {} } });

describe("the assembler's path rules", () => {
  test("a path that leaves the source is refused before anything is copied", () => {
    const box = source(["a.txt", "../m-outside.txt"]);
    const dest = join(dirname(box), "out", "workspace-template");
    assert.throws(() => assemble(box, dest, manifest(["a.txt", "../m-outside.txt"])), (error: unknown) => error instanceof BuildError && /"\.\.\/m-outside\.txt" is not a path the manifest may name \(dotdot\)/.test(error.message));
    assert.equal(existsSync(dest), false, "something was copied before the refusal");
    assert.deepEqual(readdirSync(dirname(box)).sort(), ["m-outside.txt", "source"]);
  });

  test("uv is started with no download and no uv configuration read, from a new empty folder outside the checkout, removed after (U8)", () => {
    const argv = uvPython("3.12");
    for (const flag of ["--no-python-downloads", "--no-config", "--no-project"]) assert.ok(argv.includes(flag), flag);
    const seen = fromEmptyFolder((cwd) => {
      assert.deepEqual(readdirSync(cwd), []);
      assert.ok(relative(REPO, cwd).startsWith(".."), cwd);
      return cwd;
    });
    assert.equal(existsSync(seen), false);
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
