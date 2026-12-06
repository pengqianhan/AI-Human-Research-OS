import assert from "node:assert/strict";
import { describe, test } from "node:test";
import type { CheckState, DoctorCheck } from "./desktop.ts";
import { atLeast, isReady, newWorkspaceBlocker, STATE_WORD, WORDS } from "./prerequisites.ts";
import type { NewWorkspaceFacts } from "./prerequisites.ts";

const row = (id: DoctorCheck["id"], state: CheckState): DoctorCheck => ({ id, label: id, state, required: true, version: null, detail: "", help: null });
const rows = (states: Partial<Record<DoctorCheck["id"], CheckState>>) => Object.entries(states).map(([id, state]) => row(id as DoctorCheck["id"], state!));

describe("prerequisites: the header's ready", () => {
  test("before a workspace is open: uv or Python, and Git", () => {
    assert.equal(isReady(rows({ uv: "ok", python: "ok", git: "ok", ident: "notset", claude: "later", codex: "later" }), false), true);
    assert.equal(isReady(rows({ uv: "warn", python: "ok", git: "ok" }), false), true, "a system Python");
    assert.equal(isReady(rows({ uv: "ok", python: "error", git: "ok" }), false), true, "uv alone");
    assert.equal(isReady(rows({ uv: "ok", python: "ok", git: "missing" }), false), false, "Git is required");
    assert.equal(isReady(rows({ uv: "ok", python: "ok", git: "error" }), false), false, "an old Git");
    assert.equal(isReady(rows({ uv: "warn", python: "missing", git: "ok" }), false), false);
  });

  test("with a workspace open: the folder, Python, Git, and one agent", () => {
    const all = { workspace: "ok", uv: "ok", python: "ok", git: "ok", claude: "ok", codex: "missing" } as const;
    assert.equal(isReady(rows(all), true), true);
    assert.equal(isReady(rows({ ...all, claude: "warn" }), true), false, "no logged-in agent");
    assert.equal(isReady(rows({ ...all, git: "error" }), true), false, "Git");
    assert.equal(isReady(rows({ ...all, workspace: "missing" }), true), false, "the folder");
    assert.equal(isReady(rows({ ...all, python: "missing" }), true), false, "Python");
  });
});

describe("prerequisites: ready to make a new workspace", () => {
  const ready: NewWorkspaceFacts = { uv: true, pythonVersion: null, git: true, gitVersion: "2.47.1", template: true };

  test("each blocker alone, and none", () => {
    assert.equal(newWorkspaceBlocker(ready), null);
    assert.equal(newWorkspaceBlocker({ ...ready, uv: false, pythonVersion: null }), "no-python");
    assert.equal(newWorkspaceBlocker({ ...ready, git: false, gitVersion: null }), "no-git");
    assert.equal(newWorkspaceBlocker({ ...ready, gitVersion: "2.44.9" }), "git-too-old");
    assert.equal(newWorkspaceBlocker({ ...ready, uv: false, pythonVersion: "3.11.9" }), "old-python");
    assert.equal(newWorkspaceBlocker({ ...ready, template: false }), "no-template");
    assert.equal(newWorkspaceBlocker({ ...ready, uv: false, pythonVersion: "3.12.0" }), null, "a system Python 3.12");
    assert.equal(newWorkspaceBlocker({ ...ready, gitVersion: null }), "git-unreadable", "a Git that will not say its version: its row is an error");
  });

  test("in the mockup's order: no Python, no Git, a Git that will not say its version, an old Git, an old Python, then the template", () => {
    const worst: NewWorkspaceFacts = { uv: false, pythonVersion: null, git: false, gitVersion: null, template: false };
    assert.equal(newWorkspaceBlocker(worst), "no-python");
    assert.equal(newWorkspaceBlocker({ ...worst, pythonVersion: "3.11.0" }), "no-git");
    assert.equal(newWorkspaceBlocker({ ...worst, pythonVersion: "3.11.0", git: true }), "git-unreadable");
    assert.equal(newWorkspaceBlocker({ ...worst, pythonVersion: "3.11.0", git: true, gitVersion: "2.39.5" }), "git-too-old");
    assert.equal(newWorkspaceBlocker({ ...worst, pythonVersion: "3.11.0", git: true, gitVersion: "2.45.0" }), "old-python");
  });

  test("versions against a floor", () => {
    assert.equal(atLeast("2.45.0", [2, 45]), true);
    assert.equal(atLeast("2.44.9", [2, 45]), false);
    assert.equal(atLeast("3.0", [2, 45]), true);
    assert.equal(atLeast(null, [2, 45]), false);
  });
});

describe("prerequisites: the words", () => {
  test("the chip's word for the three step 3 states, and the two lines that set a name and email", () => {
    assert.equal(STATE_WORD.later, "Checked once a workspace is open.");
    assert.equal(STATE_WORD.notset, "not set");
    assert.equal(STATE_WORD.needsgit, "needs Git");
    assert.deepEqual(WORDS.identCommands, ['git config --global user.name "Your Name"', 'git config --global user.email "you@example.com"']);
  });
});
