import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";
import type { CreateFailure } from "./desktop.ts";
import { APP_CODES, BUILD_ROUTE, failureLines, NEEDS_WORDS, OTHER_ROUTES, progressLine, ruleLines, WORDS } from "./newWorkspace.ts";

/** The command's README, whose tables are the source of its codes and steps. */
const README = readFileSync(new URL("../../../workspace-template/README.md", import.meta.url), "utf8");

/** Every code in the README's reason table ("| Reason | When | Fields |"). */
function readmeReasons(): string[] {
  const table = README.split("| Reason | When | Fields |", 2)[1]!.split("\n\n", 1)[0]!;
  return [...table.matchAll(/^\| `([a-z-]+)` \|/gm)].map((m) => m[1]!);
}

/** The README's step lists: [without the example, with it]. */
function readmeSteps(): [string[], string[]] {
  const row = README.split("\n").find((line) => line.startsWith("| `step` |"))!;
  const [plain, rest] = row.split("one of", 2)[1]!.split("With `--example`:", 2) as [string, string];
  const example = rest.split("The bundle-building command:", 1)[0]!;
  const names = (text: string) => [...text.matchAll(/`([a-z-]+)`/g)].map((m) => m[1]!);
  return [names(plain), names(example)];
}

const failure = (reason: string, more: Partial<CreateFailure> = {}): CreateFailure => ({
  ok: false,
  reason,
  step: null,
  started: true,
  fields: {},
  left: null,
  buildFolderMayRemain: false,
  gitVersion: null,
  platform: "linux",
  made: null,
  problem: null,
  ...more,
});

describe("New workspace: every reason code has its words", () => {
  test("the README's reason table is exactly the build route's codes and the other two commands' codes", () => {
    const readme = readmeReasons();
    assert.ok(readme.length >= 20, `read ${readme.length} codes from the README`);
    const classed = [...BUILD_ROUTE.keys(), ...OTHER_ROUTES];
    assert.equal(new Set(classed).size, classed.length, "no code is in both");
    assert.deepEqual([...new Set(readme)].sort(), classed.sort(), "a new or removed code in the README is classed here first");
  });

  test("each build-route code gives at least one sentence", () => {
    for (const code of BUILD_ROUTE.keys()) {
      const lines = failureLines(failure(code, { fields: { os_reason: "Permission denied", errno: "EACCES" } }));
      assert.ok(lines.length > 0 && lines.every((line) => line.trim() !== ""), code);
    }
  });

  test("cannot-write at git-init, where Python writes the empty repository, names the OS's reason", () => {
    const lines = failureLines(failure("cannot-write", { step: "git-init", fields: { os_reason: "Read-only file system", errno: "EROFS" } }));
    assert.deepEqual(lines, ["SuperResearch OS cannot write to this folder: Read-only file system."]);
  });

  test("a repository that did not come out clean names FAT and exFAT drives on macOS only", () => {
    for (const code of ["git-not-clean", "example-not-clean"]) {
      assert.deepEqual(failureLines(failure(code, { platform: "darwin" })), [WORDS.changed, WORDS.changedMac]);
      assert.deepEqual(failureLines(failure(code, { platform: "win32" })), [WORDS.changed]);
    }
  });

  test("Git too old: the version when the app's own check found it, else the plain sentence", () => {
    assert.deepEqual(failureLines(failure("git-too-old", { started: false, gitVersion: "2.39.5" })), [
      "Git 2.39.5 is too old: SuperResearch OS needs Git 2.45 or later. Install a newer Git, then Check again.",
    ]);
    assert.deepEqual(failureLines(failure("git-too-old", { fields: { floor: "2.45" } })), [WORDS.unknown]);
  });

  test("a build folder left behind is named last, by its name alone", () => {
    const lines = failureLines(failure("interrupted", { left: "/home/someone/Research/.new-workspace-3f9c2a1b7d04e6f5" }));
    assert.deepEqual(lines, [WORDS.interrupted, "A folder named .new-workspace-3f9c2a1b7d04e6f5 was left beside the one you chose; you can delete it."]);
  });

  test("a code the app does not know gives the plain sentence", () => {
    assert.deepEqual(failureLines(failure("a-later-code")), [WORDS.unknown]);
  });

  test("the app's own codes: words where one is true, none where none is yet", () => {
    for (const [code] of APP_CODES) {
      const lines = failureLines(failure(code, { problem: code === "not-opened" ? "/x is not a Research OS folder: missing AGENTS.md." : null }));
      if (NEEDS_WORDS.has(code) || code === "busy" || code === "no-folder") assert.deepEqual(lines, [], code);
      else assert.ok(lines.length > 0, code);
    }
    for (const code of NEEDS_WORDS) assert.ok(APP_CODES.has(code), code);
  });
});

describe("New workspace: the warning for the folder's place (F, C)", () => {
  test("inside a workspace names it; in a temporary folder says so; a folder in neither place, nothing", () => {
    assert.deepEqual(ruleLines({ code: "inside-workspace", path: "~/Research/old-workspace", blocks: false }), [
      "This folder is inside the workspace at ~/Research/old-workspace, where its agents can write. A folder only you use is safer.",
    ]);
    assert.deepEqual(ruleLines({ code: "temporary-folder", path: "/tmp", blocks: false }), [
      "This folder is in a temporary folder, where other programs can write. A folder only you use is safer.",
    ]);
    assert.deepEqual(ruleLines(null), []);
  });
});

describe("New workspace: the progress lines in the command's order", () => {
  const order: string[] = [WORDS.wait, WORDS.makingExample, WORDS.copyingFiles, WORDS.readingWorkspace];
  const sequence = (steps: string[], example: boolean) => [
    progressLine(null, example),
    ...steps.map((step) => progressLine(step, example)),
    progressLine(null, example, true),
  ];

  test("with the example: the wait, the example's repository, the files, then the reading; never back", () => {
    const [, steps] = readmeSteps();
    assert.equal(steps[0], "read-manifest");
    const lines = sequence(steps, true);
    const ranks = lines.map((line) => order.indexOf(line));
    assert.ok(ranks.every((rank) => rank >= 0));
    assert.deepEqual(ranks, [...ranks].sort((a, b) => a - b), lines.join(" | "));
    assert.deepEqual([...new Set(lines)], order);
  });

  test("without the example: the wait, the files, then the reading", () => {
    const [steps] = readmeSteps();
    assert.deepEqual([...new Set(sequence(steps, false))], [WORDS.wait, WORDS.copyingFiles, WORDS.readingWorkspace]);
  });
});
