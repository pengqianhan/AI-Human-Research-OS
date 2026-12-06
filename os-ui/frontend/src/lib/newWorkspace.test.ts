import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";
import type { CreateFailure } from "./desktop.ts";
import { APP_CODES, BUILD_ROUTE, failureLines, OTHER_ROUTES, progressLine, ruleLines, SILENT, WORDS } from "./newWorkspace.ts";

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

  test("the app's own codes: words for each, but none for the three no page shows", () => {
    for (const [code] of APP_CODES) {
      const lines = failureLines(failure(code, { problem: code === "not-opened" ? "/x is not a Research OS folder: missing AGENTS.md." : null }));
      if (SILENT.has(code)) assert.deepEqual(lines, [], code);
      else assert.ok(lines.length > 0 && lines.every((line) => line.trim() !== "" && !line.includes("<")), code);
    }
    assert.deepEqual([...SILENT].sort(), ["busy", "made-while-quitting", "no-folder"]);
  });

  test("a workspace made but not opened names the folder where it was made", () => {
    assert.deepEqual(failureLines(failure("unconfirmed", { made: "~/Research/new" })), [
      "A workspace was made at ~/Research/new, but the program that made it ended with an error, so SuperResearch OS did not open it. Look at the folder before you open it.",
    ]);
    assert.deepEqual(failureLines(failure("unexpected-target", { made: "~/Research/new" })), [
      "A workspace was made at ~/Research/new, which is not the folder you chose, so SuperResearch OS did not open it.",
    ]);
  });

  test("a run that ended or was stopped after it began asks for a look; one that never began did not start", () => {
    const look = "Making the workspace stopped before it finished. Look at the folder you chose before you try again.";
    assert.deepEqual(failureLines(failure("did-not-start", { step: "copy-files" })), [look]);
    assert.deepEqual(failureLines(failure("stopped", { step: "git-init" })), [look]);
    assert.deepEqual(failureLines(failure("did-not-start", { step: null, started: false })), [WORDS.noEvent]);
  });

  test("a run the app stopped before its program began did not start; it is not asked to be looked at", () => {
    assert.deepEqual(failureLines(failure("stopped", { step: null, started: false })), [
      "The program that makes the workspace did not start. Nothing was written to the folder.",
    ]);
  });

  test("a fetch that failed names the pin and the connection; no folder was left", () => {
    assert.deepEqual(failureLines(failure("fetch-failed", { started: false, fields: { pin: "3.12" } })), [
      "uv could not fetch Python 3.12. Check your internet connection, then try again.",
    ]);
  });

  test("a Git that will not say its version shows the Settings row's own detail, which the outcome carries", () => {
    const detail = "needed for projects, runs, and new workspaces: version 2.45 or later";
    assert.deepEqual(failureLines(failure("git-unreadable", { started: false, problem: detail })), [detail]);
  });

  test("a build folder that may remain, unnamed, is said last; a named one is said by its name alone", () => {
    const remain = "A folder whose name starts with .new-workspace- may be left beside the one you chose; you can delete it.";
    assert.deepEqual(failureLines(failure("stopped", { step: "copy-files", buildFolderMayRemain: true })), [WORDS.endedEarly, remain]);
    assert.deepEqual(failureLines(failure("interrupted", { buildFolderMayRemain: true, left: "/p/.new-workspace-0a1b" })), [
      WORDS.interrupted,
      "A folder named .new-workspace-0a1b was left beside the one you chose; you can delete it.",
    ]);
  });

  test("a place the app's own look refuses has the app's sentence, not the command's", () => {
    assert.deepEqual(failureLines(failure("bad-place", { started: false })), ["A new workspace cannot be made in this place. Choose another folder."]);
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
  const withUv = { uv: true, pin: "3.12" };
  const wait = WORDS.wait.replace("<v>", "3.12");
  const order: string[] = [wait, WORDS.makingExample, WORDS.copyingFiles, WORDS.readingWorkspace];
  const sequence = (steps: string[], example: boolean) => [
    progressLine(null, example, false, withUv),
    ...steps.map((step) => progressLine(step, example)),
    progressLine(null, example, true),
  ];

  test("the wait: with uv, the pin it may fetch; without uv, only that Python is starting", () => {
    assert.equal(progressLine(null, false, false, { uv: true, pin: "3.13" }), "Starting Python… The first time, this can take a minute while uv fetches Python 3.13.");
    assert.equal(progressLine(null, false, false, { uv: false, pin: null }), "Starting Python…");
    assert.equal(progressLine(null, true), "Starting Python…");
  });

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
    assert.deepEqual([...new Set(sequence(steps, false))], [wait, WORDS.copyingFiles, WORDS.readingWorkspace]);
  });
});
