import assert from "node:assert/strict";
import { describe, test } from "node:test";
import { endLine, lineText, shortHash, startLine, turnStart } from "./turnGit.ts";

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

/** The commit an agent makes during a turn. */
const N = "9f1e2b0c7b04f8e92d6a5c3b1e07f49d82c6a15a";
const end = (from: unknown, to: unknown) => {
  const line = endLine(from, to);
  return line === null ? null : lineText(line);
};

describe("endLine", () => {
  test("the design's forms", () => {
    assert.equal(end(state(H, 0, 0), state(H, 3, 0)), "ended on c4d4a85 · 3 changed, not committed");
    assert.equal(end(state(H, 3, 1), state(H, 7, 1)), "ended on c4d4a85 · 7 changed, 1 new, not committed");
    assert.equal(end(state(H, 0, 0), state(N, 0, 0)), "ended on 9f1e2b0 (new commit)");
  });

  test("a turn with no commit, no repository, or no Git repeats its start words", () => {
    for (const git of [state(null, 0, 0), state(null, 4, 2), { reason: "no-repository" }, { reason: "git-not-found" }]) {
      assert.equal(end(git, git), start(git), JSON.stringify(git));
    }
    assert.equal(end(state(null, 0, 0), state(null, 5, 1)), "no commit yet");
  });

  test("the combinations the design does not give (choices)", () => {
    // The same commit, nothing left.
    assert.equal(end(state(H, 0, 0), state(H, 0, 0)), "ended on c4d4a85 · clean");
    assert.equal(end(state(H, 2, 0), state(H, 0, 0)), "ended on c4d4a85 · clean");
    // Only untracked files left.
    assert.equal(end(state(H, 0, 0), state(H, 0, 2)), "ended on c4d4a85 · 2 new, not committed");
    // A new commit and files left uncommitted.
    assert.equal(end(state(H, 0, 0), state(N, 2, 0)), "ended on 9f1e2b0 (new commit) · 2 changed, not committed");
    assert.equal(end(state(H, 0, 0), state(N, 2, 1)), "ended on 9f1e2b0 (new commit) · 2 changed, 1 new, not committed");
    // The first commit of a repository that had none.
    assert.equal(end(state(null, 3, 0), state(N, 0, 0)), "ended on 9f1e2b0 (new commit)");
    // A start with a commit, an end in another state: the end's own words where the design has them.
    assert.equal(end(state(H, 0, 0), { reason: "no-repository" }), "not a Git repository");
    assert.equal(end(state(H, 0, 0), { reason: "git-not-found" }), "Git not found");
    assert.equal(end(state(H, 0, 0), state(null, 0, 0)), "no commit yet");
  });

  test("no new commit where the start's head is not known", () => {
    for (const from of [undefined, { reason: "no-repository" }, { reason: "timed-out" }, { head: "zzz" }]) {
      assert.equal(end(from, state(N, 0, 0)), "ended on 9f1e2b0 · clean", JSON.stringify(from));
      assert.equal(end(from, state(N, 1, 0)), "ended on 9f1e2b0 · 1 changed, not committed", JSON.stringify(from));
    }
  });

  test("the hash is the end's, and its counts", () => {
    assert.deepEqual(endLine(state(H, 0, 0), state(N, 0, 0)), { before: "ended on ", hash: N, after: " (new commit)" });
    assert.deepEqual(endLine(state(H, 0, 0), { ...state(H, 300, 0), changed: ["only.txt"] }), { before: "ended on ", hash: H, after: " · 300 changed, not committed" });
  });
});

/** The reasons os-harness/README.md lists that the design gives no words for (an open question). */
const UNWORDED = ["git-too-old", "git-file-or-link", "refused", "timed-out", "failed"];

describe("nothing to show", () => {
  test("a record without the field: a trace from before the harness recorded Git", () => {
    assert.equal(startLine(undefined), null);
    assert.equal(endLine(undefined, undefined), null);
    assert.equal(endLine(state(H, 0, 0), undefined), null, "an end without the field, after a start with one");
  });

  test("each reason the design gives no words for, at the start and at the end", () => {
    for (const reason of UNWORDED) {
      assert.equal(startLine({ reason }), null, reason);
      assert.equal(endLine({ reason }, { reason }), null, reason);
      assert.equal(endLine(state(H, 0, 0), { reason }), null, `${reason} after a start with a commit`);
    }
    assert.equal(startLine({ reason: "a-reason-not-in-the-set" }), null);
  });

  test("a reason that names an object's own machinery is no reason with words", () => {
    for (const reason of ["constructor", "__proto__", "toString", "hasOwnProperty", "valueOf"]) {
      assert.equal(startLine({ reason }), null, reason);
      assert.equal(endLine(state(H, 0, 0), { reason }), null, reason);
    }
    assert.equal(startLine(JSON.parse('{"reason": "__proto__"}')), null, "as JSON.parse reads it from a trace");
  });

  test("a shape the harness does not write", () => {
    const bad: unknown[] = [
      null,
      "no-repository",
      42,
      [],
      {},
      { reason: 7 },
      { reason: null },
      { head: "c4d4a85" },
      { ...state(H, 0, 0), head: "C4D4A85B2E90D5E3C61F84A7D09B3E2C5F716A48" },
      { ...state(H, 0, 0), head: "<img src=x onerror=alert(1)>" },
      { ...state(H, 0, 0), counts: undefined },
      { ...state(H, 0, 0), counts: { changed: 1 } },
      { ...state(H, 0, 0), counts: { changed: -1, untracked: 0 } },
      { ...state(H, 0, 0), counts: { changed: 1.5, untracked: 0 } },
      { ...state(H, 0, 0), counts: { changed: "3", untracked: 0 } },
      { ...state(H, 0, 0), counts: { changed: Number.POSITIVE_INFINITY, untracked: 0 } },
    ];
    for (const git of bad) {
      assert.equal(startLine(git), null, JSON.stringify(git));
      assert.equal(endLine(state(H, 0, 0), git), null, JSON.stringify(git));
    }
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
