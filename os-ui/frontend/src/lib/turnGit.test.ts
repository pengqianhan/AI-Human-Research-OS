import assert from "node:assert/strict";
import { describe, test } from "node:test";
import { lineText, shortHash, startLine, turnStart } from "./turnGit.ts";

/** Sample hashes, as in the design: c4d4a85 is the commit a turn starts on. */
const H = "c4d4a85b2e90d5e3c61f84a7d09b3e2c5f716a48";
const SHA256 = "c4d4a85" + "0".repeat(57);

/** A `git` value as os-harness/README.md gives it. */
function state(head: string | null, changed: number, untracked: number, over: Record<string, unknown> = {}) {
  const paths = (n: number, stem: string) => Array.from({ length: Math.min(n, 100) }, (_, i) => `${stem}${i}.txt`);
  return { head, branch: "main", changed: paths(changed, "c"), untracked: paths(untracked, "u"), counts: { changed, untracked }, truncated: changed > 100 || untracked > 100, ...over };
}
const start = (git: unknown) => {
  const line = startLine(git);
  return line === null ? null : lineText(line);
};

describe("startLine", () => {
  test("the design's forms", () => {
    assert.equal(start(state(H, 0, 0)), "on c4d4a85 · clean");
    assert.equal(start(state(H, 3, 1)), "on c4d4a85 · 3 changed, 1 new");
    assert.equal(start(state(null, 0, 0)), "no commit yet");
    assert.equal(start({ reason: "no-repository" }), "not a Git repository");
    assert.equal(start({ reason: "git-not-found" }), "Git not found");
  });

  test("either count alone", () => {
    assert.equal(start(state(H, 3, 0)), "on c4d4a85 · 3 changed");
    assert.equal(start(state(H, 0, 1)), "on c4d4a85 · 1 new");
  });

  test("the hash is its own part, the full one kept for the copy", () => {
    assert.deepEqual(startLine(state(H, 0, 0)), { before: "on ", hash: H, after: " · clean" });
    assert.equal(shortHash(H), "c4d4a85");
    assert.deepEqual(startLine(state(SHA256, 0, 0)), { before: "on ", hash: SHA256, after: " · clean" });
    assert.deepEqual(startLine({ reason: "no-repository" }), { before: "not a Git repository", after: "" });
  });

  test("no commit yet whatever the index holds, and on whatever branch", () => {
    assert.equal(start(state(null, 12, 3)), "no commit yet");
    assert.equal(start(state(H, 0, 0, { branch: null })), "on c4d4a85 · clean");
  });

  test("the counts are counts', not the lists' lengths", () => {
    assert.equal(start({ ...state(H, 0, 0), changed: ["a.txt", "b.txt"], untracked: ["n/"] }), "on c4d4a85 · clean");
    assert.equal(start({ ...state(H, 7, 2), changed: [], untracked: [] }), "on c4d4a85 · 7 changed, 2 new");
  });

  test("a truncated list: the true numbers, with thousands marked", () => {
    const big = state(H, 250, 1234);
    assert.equal((big.changed as string[]).length, 100);
    assert.equal(big.truncated, true);
    assert.equal(start(big), "on c4d4a85 · 250 changed, 1,234 new");
  });
});

describe("turnStart", () => {
  const events = [
    { type: "prompt", turn: 1, git: { reason: "no-repository" } },
    { type: "started", turn: 1 },
    { type: "done", turn: 1, git: { reason: "no-repository" } },
    { type: "prompt", turn: 2, git: state(H, 0, 0) },
    { type: "started", turn: 2 },
    { type: "text", turn: 2 },
    { type: "done", turn: 2, git: state(H, 1, 0) },
  ];

  test("each record's turn's prompt", () => {
    assert.deepEqual(turnStart(events, 1), { reason: "no-repository" });
    assert.deepEqual(turnStart(events, 2), { reason: "no-repository" });
    assert.deepEqual(turnStart(events, 4), state(H, 0, 0));
    assert.deepEqual(turnStart(events, 6), state(H, 0, 0));
    assert.deepEqual(turnStart(events, 3), state(H, 0, 0), "the prompt record itself");
  });

  test("no prompt before it, or a prompt without the field", () => {
    assert.equal(turnStart([{ type: "started" }], 0), undefined);
    assert.equal(turnStart([{ type: "prompt" }, { type: "started" }], 1), undefined);
    assert.equal(turnStart([], 0), undefined);
  });
});
